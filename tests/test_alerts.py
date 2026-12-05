from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from jarvis_ext.alerts import (
    Alert,
    AlertError,
    AlertParameters,
    AlertPolicy,
    AlertService,
    AlertStateStore,
    LogAlertSink,
    TelegramAlertSink,
    build_sinks,
    telegram_configured,
)
from jarvis_ext.history import (
    SnapshotHistoryRecord,
    detect_changes,
)


NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def _record(**overrides: object) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": 2,
        "recorded_at": "2026-12-04T11:55:00+00:00",
        "generated_at": "2026-12-04T11:55:00+00:00",
        "rules_version": "gold_snapshot_v5",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "wait",
        "confidence": "medium",
        "regime": "ranging",
        "close": 2500.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 1,
        "reaction_events": 1,
        "payload_sha256": "hash",
        "payload_json": "{}",
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


def _alert(record: SnapshotHistoryRecord | None = None) -> Alert:
    current = record or _record()
    return Alert(
        fingerprint="fingerprint",
        severity="high",
        title="Gold Snapshot HIGH alert: BUY BIAS",
        body="body",
        record_id=current.id,
        generated_at=current.generated_at,
    )


class _Sink:
    def __init__(self, name: str, *, fail: bool = False) -> None:
        self.name = name
        self.fail = fail
        self.sent: list[Alert] = []

    def send(self, alert: Alert) -> None:
        if self.fail:
            raise AlertError("sink unavailable")
        self.sent.append(alert)


class _FakeTelegramChannel:
    def __init__(self, *, ok: bool = True) -> None:
        self.ok = ok
        self.calls: list[tuple[str, str]] = []

    def send(self, channel: str, content: str) -> bool:
        self.calls.append((channel, content))
        return self.ok


def test_policy_alerts_on_high_severity_change() -> None:
    previous = _record(id=1)
    current = _record(bias="buy_bias", confidence="high")
    changes = detect_changes(previous, current)

    alert = AlertPolicy().evaluate(
        previous,
        current,
        changes,
        created=True,
    )

    assert alert is not None
    assert alert.severity == "high"
    assert alert.record_id == 2
    assert "Bias changed" in alert.body


def test_policy_suppresses_medium_only_change() -> None:
    previous = _record()
    current = _record(confidence="high")
    changes = detect_changes(previous, current)

    alert = AlertPolicy().evaluate(
        previous,
        current,
        changes,
        created=True,
    )

    assert alert is None


def test_policy_suppresses_duplicate_and_first_run() -> None:
    current = _record()
    assert (
        AlertPolicy().evaluate(None, current, (), created=False)
        is None
    )
    assert (
        AlertPolicy().evaluate(None, current, (), created=True)
        is None
    )


def test_policy_can_alert_on_first_run_blackout() -> None:
    current = _record(event_blackout=True)
    alert = AlertPolicy(
        AlertParameters(notify_on_first_run=True)
    ).evaluate(None, current, (), created=True)

    assert alert is not None
    assert alert.severity == "high"
    assert "Baseline snapshot" in alert.body


def test_policy_cooldown_boundary() -> None:
    policy = AlertPolicy(AlertParameters(cooldown_minutes=360))

    assert policy.is_cooling_down(NOW - timedelta(hours=5), NOW) is True
    assert policy.is_cooling_down(NOW - timedelta(hours=6), NOW) is False
    assert policy.is_cooling_down(None, NOW) is False


def test_state_tracks_pending_and_sent(tmp_path) -> None:
    store = AlertStateStore(tmp_path / "state.sqlite3")
    alert = _alert()

    store.mark_failed(alert, "log", NOW, "disk full")
    assert store.pending_count() == 1
    pending = store.pending()
    assert pending[0].sink == "log"
    assert pending[0].error == "disk full"
    assert store.is_sent(alert.fingerprint, "log") is False

    store.mark_sent(alert, "log", NOW)
    assert store.pending_count() == 0
    assert store.is_sent(alert.fingerprint, "log") is True
    assert store.last_sent_at(alert.fingerprint) == NOW


def test_state_read_missing_database_does_not_create(tmp_path) -> None:
    path = tmp_path / "state.sqlite3"
    store = AlertStateStore(path)

    assert store.pending_count() == 0
    assert store.pending() == ()
    assert store.last_sent_at("missing") is None
    assert path.exists() is False


def test_log_sink_writes_jsonl(tmp_path) -> None:
    path = tmp_path / "alerts.log"
    alert = _alert()

    LogAlertSink(path).send(alert)

    payload = json.loads(path.read_text(encoding="utf-8").strip())
    assert payload["sink"] == "log"
    assert payload["alert"]["fingerprint"] == "fingerprint"
    assert "body" in payload["alert"]


def test_telegram_sink_uses_channel() -> None:
    channel = _FakeTelegramChannel()
    sink = TelegramAlertSink("token", "123", channel=channel)

    sink.send(_alert())

    assert channel.calls == [
        (
            "123",
            "Gold Snapshot HIGH alert: BUY BIAS\n\nbody",
        )
    ]


def test_telegram_sink_reports_failure() -> None:
    sink = TelegramAlertSink(
        "token",
        "123",
        channel=_FakeTelegramChannel(ok=False),
    )

    with pytest.raises(AlertError):
        sink.send(_alert())


def test_build_sinks_skips_unconfigured_telegram() -> None:
    assert telegram_configured({}) is False
    assert (
        telegram_configured(
            {
                "TELEGRAM_BOT_TOKEN": "token",
                "TELEGRAM_CHAT_ID": "123",
            }
        )
        is True
    )

    sinks = build_sinks(telegram_enabled=True, env={})
    assert [sink.name for sink in sinks] == ["log"]


def test_service_delivers_and_suppresses_repeat(tmp_path) -> None:
    sink = _Sink("log")
    service = AlertService(
        AlertPolicy(),
        AlertStateStore(tmp_path / "state.sqlite3"),
        (sink,),
        now=lambda: NOW,
    )
    previous = _record(id=1)
    current = _record(bias="buy_bias", confidence="high")
    changes = detect_changes(previous, current)

    first = service.process(previous, current, changes, created=True)
    second = service.process(previous, current, changes, created=True)

    assert first.alert is not None
    assert len(first.deliveries) == 1
    assert first.deliveries[0].ok is True
    assert len(sink.sent) == 1
    assert second.alert is None
    assert second.suppressed == "cooldown"


def test_service_retries_pending_delivery(tmp_path) -> None:
    path = tmp_path / "state.sqlite3"
    state = AlertStateStore(path)
    failing = _Sink("log", fail=True)
    service = AlertService(
        AlertPolicy(),
        state,
        (failing,),
        now=lambda: NOW,
    )
    previous = _record(id=1)
    current = _record(bias="buy_bias", confidence="high")
    changes = detect_changes(previous, current)

    first = service.process(previous, current, changes, created=True)
    assert first.deliveries[0].ok is False
    assert state.pending_count() == 1

    working = _Sink("log")
    retrying = AlertService(
        AlertPolicy(),
        state,
        (working,),
        now=lambda: NOW,
    )
    second = retrying.process(previous, current, changes, created=False)

    assert len(second.retried) == 1
    assert second.retried[0].ok is True
    assert len(working.sent) == 1
    assert state.pending_count() == 0
