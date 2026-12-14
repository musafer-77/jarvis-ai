from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext.monitor import (
    HealthParameters,
    MonitorState,
    MonitorStateStore,
    build_health_alert,
    build_recovery_alert,
    evaluate_monitor_health,
)

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def _health(**overrides: object):
    values: dict[str, object] = {
        "now": NOW,
        "state": MonitorState(),
        "session": "open",
        "params": HealthParameters(),
    }
    values.update(overrides)
    return evaluate_monitor_health(**values)  # type: ignore[arg-type]


def test_health_unknown_before_first_success() -> None:
    health = _health()

    assert health.status == "unknown"
    assert health.age_hours is None
    assert health.alertable is False


def test_health_ok_after_recent_success() -> None:
    health = _health(
        state=MonitorState(last_success_at=NOW - timedelta(minutes=20))
    )

    assert health.status == "ok"
    assert health.age_hours == pytest.approx(1 / 3)
    assert health.to_dict()["age_hours"] == 0.33
    assert health.breach_since is None


def test_health_stale_after_threshold_and_breach_is_stable() -> None:
    state = MonitorState(
        last_success_at=NOW - timedelta(hours=7),
        health_breach_since=NOW - timedelta(hours=1),
    )
    health = _health(state=state)

    assert health.status == "stale"
    assert health.breach_since == NOW - timedelta(hours=1)
    assert health.alertable is True

    first = _health(state=state)
    later = _health(
        now=NOW + timedelta(minutes=15),
        state=state,
    )
    assert first.breach_since == later.breach_since


def test_health_erroring_at_threshold() -> None:
    state = MonitorState(
        last_success_at=NOW - timedelta(minutes=10),
        consecutive_errors=3,
        last_error_at=NOW,
    )
    health = _health(state=state)

    assert health.status == "erroring"
    assert health.reason == "3 consecutive fetch errors"
    assert health.breach_since == NOW


def test_health_closed_wins_over_stale_and_errors() -> None:
    state = MonitorState(
        last_success_at=NOW - timedelta(days=2),
        consecutive_errors=10,
        health_breach_since=NOW - timedelta(hours=3),
    )
    health = _health(state=state, session="closed")

    assert health.status == "closed"
    assert health.alertable is False
    assert health.breach_since == NOW - timedelta(hours=3)


def test_health_disabled_never_alerts() -> None:
    health = _health(
        state=MonitorState(
            last_success_at=NOW - timedelta(hours=10),
            consecutive_errors=5,
        ),
        params=HealthParameters(enabled=False),
    )

    assert health.status == "disabled"
    assert health.alertable is False


def test_health_alert_fingerprint_is_per_episode() -> None:
    state = MonitorState(
        last_success_at=NOW - timedelta(hours=7),
        health_breach_since=NOW - timedelta(hours=1),
    )
    health = _health(state=state)
    first = build_health_alert(health, now=NOW)
    later = build_health_alert(health, now=NOW + timedelta(minutes=15))
    next_episode = build_health_alert(
        _health(
            now=NOW + timedelta(days=1),
            state=MonitorState(
                last_success_at=NOW,
                health_breach_since=NOW + timedelta(days=1),
            ),
        ),
        now=NOW + timedelta(days=1),
    )

    assert first is not None
    assert later is not None
    assert next_episode is not None
    assert first.fingerprint == later.fingerprint
    assert first.fingerprint != next_episode.fingerprint
    assert first.record_id is None


def test_health_alert_redacts_and_truncates_error() -> None:
    state = MonitorState(
        last_success_at=NOW - timedelta(hours=7),
        consecutive_errors=3,
        last_error_at=NOW,
        last_error=(
            "HTTP error apikey=super-secret&x=1 "
            + "line\n" * 100
        ),
    )
    health = _health(state=state)
    alert = build_health_alert(health, now=NOW)

    assert alert is not None
    assert "super-secret" not in alert.body
    assert "apikey=***" in alert.body
    assert "\nline" not in alert.body
    assert len(alert.body) < 1_000


def test_recovery_alert_only_after_declared_breach() -> None:
    healthy = _health(
        state=MonitorState(
            last_success_at=NOW,
            health_breach_since=None,
        )
    )
    recovery = build_recovery_alert(
        healthy,
        now=NOW,
        breach_since=NOW - timedelta(hours=2),
    )

    assert recovery is not None
    assert recovery.priority == "info"
    assert recovery.fingerprint.endswith("20261214T100000Z")
    assert "Outage duration: 2.0h" in recovery.body


def test_state_migrates_v1_and_tracks_error_streak(tmp_path: Path) -> None:
    path = tmp_path / "monitor_state.sqlite3"
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE monitor_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            day TEXT,
            last_attempt_at TEXT,
            last_success_at TEXT,
            last_error_at TEXT,
            last_skip_at TEXT,
            last_reason TEXT,
            last_error TEXT,
            runs_today INTEGER NOT NULL DEFAULT 0,
            credits_today INTEGER NOT NULL DEFAULT 0
        );
        INSERT INTO monitor_state (
            id, day, last_success_at, last_reason
        ) VALUES (
            1, '2026-12-14', '2026-12-14T05:00:00+00:00', 'interval'
        );
        PRAGMA user_version = 1;
        """
    )
    conn.commit()
    conn.close()

    store = MonitorStateStore(path)
    old = store.load()
    assert old.consecutive_errors == 0
    assert old.health_breach_since is None

    breach = NOW - timedelta(minutes=5)
    store.record_error(NOW, "error", "boom", health_breach_since=breach)
    store.record_error(
        NOW + timedelta(minutes=1),
        "error",
        "boom",
        health_breach_since=breach,
    )
    state = store.load()

    assert state.consecutive_errors == 2
    assert state.health_breach_since == breach
    conn = sqlite3.connect(str(path))
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    assert version == 2

    skipped = store.record_skip(
        NOW + timedelta(minutes=2),
        "budget",
        health_breach_since=breach,
    )
    assert skipped.consecutive_errors == 2
    assert skipped.health_breach_since == breach

    recovered = store.record_success(
        NOW + timedelta(minutes=3),
        "interval",
        4,
    )
    assert recovered.consecutive_errors == 0
    assert recovered.health_breach_since is None

def test_recovery_alert_allows_closed_session_after_breach() -> None:
    closed = _health(
        state=MonitorState(last_success_at=NOW, consecutive_errors=0),
        session="closed",
    )
    recovery = build_recovery_alert(
        closed,
        now=NOW,
        breach_since=NOW - timedelta(hours=3),
    )

    assert recovery is not None
    assert "Status: closed" in recovery.body
    assert "Outage duration: 3.0h" in recovery.body


def test_health_redacts_error_in_all_health_renderings(tmp_path: Path) -> None:
    secret = "Bearer abc.def.ghi password=hunter2 api-key=key-123"
    store = MonitorStateStore(tmp_path / "monitor_state.sqlite3")
    store.record_success(NOW - timedelta(hours=7), "seed", 0)
    for _ in range(3):
        store.record_error(
            NOW,
            "error",
            secret,
            health_breach_since=NOW,
        )
    state = store.load()
    health = _health(state=state, session="open")
    alert = build_health_alert(health, now=NOW)

    assert "hunter2" not in (state.last_error or "")
    assert "abc.def.ghi" not in (state.last_error or "")
    assert "key-123" not in (state.last_error or "")
    assert "hunter2" not in str(state.to_dict()["last_error"])
    assert "hunter2" not in (health.last_error or "")
    assert "hunter2" not in str(health.to_dict()["last_error"])
    assert alert is not None
    assert "hunter2" not in alert.body
    assert "abc.def.ghi" not in alert.body
    assert "key-123" not in alert.body
