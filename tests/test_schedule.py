from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext.history import SnapshotHistoryRecord
from jarvis_ext.monitor import (
    MonitorError,
    MonitorState,
    MonitorStateStore,
    ScheduleParameters,
    SchedulingPolicy,
    default_monitor_state_path,
    market_session,
)

_UTC = timezone.utc
_NOW = datetime(2026, 12, 2, 12, 0, tzinfo=_UTC)


def _record(
    events: list[dict[str, object]] | None = None,
    *,
    blackout: bool = False,
) -> SnapshotHistoryRecord:
    payload = {
        "event_risk": {
            "events": events or [],
        }
    }
    return SnapshotHistoryRecord(
        id=1,
        recorded_at="2026-12-02T12:00:00+00:00",
        generated_at="2026-12-02T12:00:00+00:00",
        rules_version="gold_snapshot_v5",
        symbol="XAU/USD",
        interval="1day",
        bias="wait",
        confidence="medium",
        regime="ranging",
        close=2500.0,
        change_pct=0.1,
        event_risk_level="low",
        event_blackout=blackout,
        missing_count=0,
        warning_count=0,
        surprise_events=0,
        reaction_events=0,
        payload_sha256="x" * 64,
        payload_json=json.dumps(payload),
    )


def _event(
    when: datetime,
    *,
    currency: str = "USD",
    impact: str = "high",
    confirmed: bool = True,
) -> dict[str, object]:
    return {
        "currency": currency,
        "impact": impact,
        "time_confirmed": confirmed,
        "scheduled_at": when.isoformat(),
    }


def test_schedule_parameters_defaults_and_validation() -> None:
    params = ScheduleParameters()
    assert params.base_interval_minutes == 30
    assert params.hot_interval_minutes == 15
    assert params.max_credits_per_day == 700
    assert params.credits_per_run == 4
    assert params.to_dict()["session_aware"] is True

    with pytest.raises(ValueError, match="hot_interval_minutes"):
        ScheduleParameters(
            base_interval_minutes=30,
            hot_interval_minutes=40,
        )
    with pytest.raises(ValueError, match="base_interval_minutes"):
        ScheduleParameters(base_interval_minutes=0)
    with pytest.raises(ValueError, match="enabled"):
        ScheduleParameters(enabled=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="credits_per_run"):
        ScheduleParameters(max_credits_per_day=700, credits_per_run=800)


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (datetime(2026, 12, 2, 12, 0, tzinfo=_UTC), "open"),
        (datetime(2026, 12, 2, 22, 0, tzinfo=_UTC), "closed"),
        (datetime(2026, 12, 2, 23, 0, tzinfo=_UTC), "open"),
        (datetime(2026, 12, 4, 21, 0, tzinfo=_UTC), "open"),
        (datetime(2026, 12, 4, 22, 0, tzinfo=_UTC), "closed"),
        (datetime(2026, 12, 5, 12, 0, tzinfo=_UTC), "closed"),
        (datetime(2026, 12, 6, 12, 0, tzinfo=_UTC), "closed"),
        (datetime(2026, 12, 6, 23, 0, tzinfo=_UTC), "open"),
    ],
)
def test_market_session(moment: datetime, expected: str) -> None:
    assert market_session(moment) == expected


def test_policy_disabled_always_due() -> None:
    policy = SchedulingPolicy(ScheduleParameters(enabled=False))
    decision = policy.evaluate(
        now=datetime(2026, 12, 5, 12, 0, tzinfo=_UTC),
        state=MonitorState(),
        latest=None,
    )
    assert decision.due is True
    assert decision.reason == "schedule_disabled"


def test_policy_first_run_due() -> None:
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=MonitorState(),
        latest=None,
    )
    assert decision.due is True
    assert decision.reason == "first_run"
    assert decision.session == "open"
    assert decision.credits_today == 0
    assert decision.credits_remaining == 700


def test_policy_base_interval() -> None:
    policy = SchedulingPolicy()
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=5))
    decision = policy.evaluate(now=_NOW, state=state, latest=None)
    assert decision.due is False
    assert decision.reason == "interval"
    assert decision.next_due_at == _NOW + timedelta(minutes=25)

    state = MonitorState(last_success_at=_NOW - timedelta(minutes=30))
    decision = policy.evaluate(now=_NOW, state=state, latest=None)
    assert decision.due is True
    assert decision.reason == "interval"
    assert decision.next_due_at is None


def test_policy_market_closed_overrides_due() -> None:
    saturday = datetime(2026, 12, 5, 12, 0, tzinfo=_UTC)
    state = MonitorState(last_success_at=saturday - timedelta(hours=10))
    decision = SchedulingPolicy().evaluate(
        now=saturday,
        state=state,
        latest=None,
    )
    assert decision.due is False
    assert decision.reason == "market_closed"
    assert decision.session == "closed"


def test_policy_session_aware_off() -> None:
    saturday = datetime(2026, 12, 5, 12, 0, tzinfo=_UTC)
    state = MonitorState(last_success_at=saturday - timedelta(minutes=30))
    decision = SchedulingPolicy(
        ScheduleParameters(session_aware=False)
    ).evaluate(now=saturday, state=state, latest=None)
    assert decision.due is True
    assert decision.reason == "interval"
    assert decision.session == "open"


def test_policy_error_backoff() -> None:
    state = MonitorState(
        last_success_at=_NOW - timedelta(hours=1),
        last_error_at=_NOW - timedelta(minutes=5),
        last_error="boom",
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
    )
    assert decision.due is False
    assert decision.reason == "error_backoff"
    assert decision.next_due_at == _NOW + timedelta(minutes=10)

    state = MonitorState(
        last_success_at=_NOW - timedelta(hours=1),
        last_error_at=_NOW - timedelta(minutes=20),
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
    )
    assert decision.due is True
    assert decision.reason == "interval"


def test_policy_ignores_old_error_after_success() -> None:
    state = MonitorState(
        last_success_at=_NOW - timedelta(minutes=10),
        last_error_at=_NOW - timedelta(minutes=20),
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
    )
    assert decision.due is False
    assert decision.reason == "interval"


def test_policy_stale_after_hours() -> None:
    state = MonitorState(last_success_at=_NOW - timedelta(hours=7))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
    )
    assert decision.due is True
    assert decision.reason == "stale"


def test_policy_budget_and_overrides() -> None:
    params = ScheduleParameters(max_credits_per_day=700, credits_per_run=4)
    policy = SchedulingPolicy(params)
    state = MonitorState(
        day=_NOW.date().isoformat(),
        credits_today=700,
        last_success_at=_NOW - timedelta(hours=1),
    )
    decision = policy.evaluate(now=_NOW, state=state, latest=None)
    assert decision.due is False
    assert decision.reason == "budget"
    assert decision.credits_remaining == 0

    decision = policy.evaluate(
        now=_NOW,
        state=state,
        latest=None,
        ignore_budget=True,
    )
    assert decision.due is True
    assert decision.reason == "interval"

    decision = policy.evaluate(
        now=_NOW,
        state=state,
        latest=None,
        force=True,
    )
    assert decision.due is False
    assert decision.reason == "budget"

    decision = policy.evaluate(
        now=_NOW,
        state=state,
        latest=None,
        force=True,
        ignore_budget=True,
    )
    assert decision.due is True
    assert decision.reason == "forced"


def test_policy_budget_boundary() -> None:
    params = ScheduleParameters(max_credits_per_day=700, credits_per_run=4)
    policy = SchedulingPolicy(params)
    at_limit = MonitorState(
        day=_NOW.date().isoformat(),
        credits_today=696,
        last_success_at=_NOW - timedelta(hours=1),
    )
    assert policy.evaluate(
        now=_NOW, state=at_limit, latest=None
    ).due is True

    over_limit = MonitorState(
        day=_NOW.date().isoformat(),
        credits_today=697,
        last_success_at=_NOW - timedelta(hours=1),
    )
    decision = policy.evaluate(
        now=_NOW,
        state=over_limit,
        latest=None,
    )
    assert decision.due is False
    assert decision.reason == "budget"


def test_policy_force() -> None:
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=5))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
        force=True,
    )
    assert decision.due is True
    assert decision.reason == "forced"


def test_policy_first_run_precedes_budget() -> None:
    state = MonitorState(
        day=_NOW.date().isoformat(),
        credits_today=700,
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
    )
    assert decision.due is True
    assert decision.reason == "first_run"


def test_policy_hot_precedes_budget() -> None:
    record = _record([_event(_NOW + timedelta(minutes=60))])
    state = MonitorState(
        day=_NOW.date().isoformat(),
        credits_today=700,
        last_success_at=_NOW - timedelta(minutes=20),
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is True
    assert decision.reason == "hot_event"


def test_policy_closed_precedes_budget() -> None:
    saturday = datetime(2026, 12, 5, 12, 0, tzinfo=_UTC)
    state = MonitorState(
        day=saturday.date().isoformat(),
        credits_today=700,
        last_success_at=saturday - timedelta(hours=10),
    )
    decision = SchedulingPolicy().evaluate(
        now=saturday,
        state=state,
        latest=None,
    )
    assert decision.due is False
    assert decision.reason == "market_closed"


def test_policy_hot_precedes_error_backoff() -> None:
    record = _record([_event(_NOW + timedelta(minutes=60))])
    state = MonitorState(
        last_success_at=_NOW - timedelta(hours=1),
        last_error_at=_NOW - timedelta(minutes=5),
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is True
    assert decision.reason == "hot_event"


def test_policy_force_respects_error_backoff() -> None:
    state = MonitorState(
        last_success_at=_NOW - timedelta(hours=1),
        last_error_at=_NOW - timedelta(minutes=5),
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=None,
        force=True,
    )
    assert decision.due is False
    assert decision.reason == "error_backoff"


def test_market_session_fallback_handles_dst(monkeypatch) -> None:
    monkeypatch.setattr("jarvis_ext.monitor.schedule.ZoneInfo", None)
    assert market_session(datetime(2026, 7, 1, 12, 0, tzinfo=_UTC)) == "open"
    assert market_session(datetime(2026, 7, 1, 21, 0, tzinfo=_UTC)) == "closed"
    assert market_session(datetime(2026, 12, 2, 12, 0, tzinfo=_UTC)) == "open"
    assert market_session(datetime(2026, 12, 2, 22, 0, tzinfo=_UTC)) == "closed"


def test_policy_hot_event_window() -> None:
    record = _record([_event(_NOW + timedelta(minutes=60))])
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=20))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is True
    assert decision.reason == "hot_event"
    assert decision.interval_minutes == 15
    assert decision.next_event_at == _NOW + timedelta(minutes=60)

    state = MonitorState(last_success_at=_NOW - timedelta(minutes=10))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is False
    assert decision.reason == "interval"
    assert decision.interval_minutes == 15
    assert decision.next_due_at == _NOW + timedelta(minutes=5)


def test_policy_hot_event_after_release() -> None:
    record = _record([_event(_NOW - timedelta(minutes=60))])
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=20))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is True
    assert decision.reason == "hot_event"


def test_policy_event_outside_window_uses_base_interval() -> None:
    record = _record([_event(_NOW - timedelta(minutes=180))])
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=20))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is False
    assert decision.reason == "interval"
    assert decision.interval_minutes == 30
    assert decision.next_event_at is None


def test_policy_ignores_unconfirmed_or_non_usd_events() -> None:
    record = _record(
        [
            _event(_NOW + timedelta(minutes=30), confirmed=False),
            _event(_NOW + timedelta(minutes=30), currency="EUR"),
            _event(_NOW + timedelta(minutes=30), impact="medium"),
        ]
    )
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=20))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is False
    assert decision.reason == "interval"
    assert decision.interval_minutes == 30


def test_policy_blackout_without_event_details_uses_base_interval() -> None:
    record = _record([], blackout=True)
    state = MonitorState(last_success_at=_NOW - timedelta(minutes=20))
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=state,
        latest=record,
    )
    assert decision.due is False
    assert decision.reason == "interval"
    assert decision.interval_minutes == 30


def test_policy_handles_invalid_payload() -> None:
    record = SnapshotHistoryRecord(
        id=1,
        recorded_at="2026-12-02T12:00:00+00:00",
        generated_at="2026-12-02T12:00:00+00:00",
        rules_version="gold_snapshot_v5",
        symbol="XAU/USD",
        interval="1day",
        bias="wait",
        confidence="medium",
        regime="ranging",
        close=2500.0,
        change_pct=None,
        event_risk_level=None,
        event_blackout=False,
        missing_count=0,
        warning_count=0,
        surprise_events=0,
        reaction_events=0,
        payload_sha256="x" * 64,
        payload_json="not-json",
    )
    decision = SchedulingPolicy().evaluate(
        now=_NOW,
        state=MonitorState(last_success_at=_NOW - timedelta(minutes=20)),
        latest=record,
    )
    assert decision.due is False
    assert decision.reason == "interval"


def test_monitor_state_round_trip(tmp_path: Path) -> None:
    store = MonitorStateStore(tmp_path / "monitor_state.sqlite3")
    state = store.record_success(_NOW, "first_run", 4)
    assert state.runs_today == 1
    assert state.credits_today == 4
    assert state.last_success_at == _NOW
    assert store.load() == state

    later = _NOW + timedelta(minutes=5)
    state = store.record_skip(later, "market_closed")
    assert state.runs_today == 1
    assert state.last_skip_at == later
    assert state.last_success_at == _NOW

    errored = _NOW + timedelta(minutes=10)
    state = store.record_error(errored, "error", "boom")
    assert state.last_error_at == errored
    assert state.last_error == "boom"
    assert state.runs_today == 1

    next_day = _NOW + timedelta(days=1)
    state = store.record_success(next_day, "first_run", 4)
    assert state.day == next_day.date().isoformat()
    assert state.runs_today == 1
    assert state.credits_today == 4


def test_monitor_state_path_rejects_repository(monkeypatch) -> None:
    monkeypatch.setenv(
        "JARVIS_MONITOR_STATE_DB",
        str(Path.cwd() / "monitor_state.sqlite3"),
    )
    with pytest.raises(MonitorError, match="inside the repository"):
        default_monitor_state_path()
