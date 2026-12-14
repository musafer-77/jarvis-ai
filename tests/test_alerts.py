from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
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
        "rules_version": "gold_snapshot_v6",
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


def test_policy_can_alert_on_first_run_without_blackout() -> None:
    current = _record(event_blackout=False)
    alert = AlertPolicy(
        AlertParameters(notify_on_first_run=True)
    ).evaluate(None, current, (), created=True)

    assert alert is not None
    assert alert.severity == "high"
    assert alert.priority == "high"
    assert "Baseline snapshot" in alert.body


def test_policy_cooldown_boundary() -> None:
    policy = AlertPolicy(AlertParameters(high_cooldown_minutes=360))

    assert policy.is_cooling_down(NOW - timedelta(hours=5), NOW) is True
    assert policy.is_cooling_down(NOW - timedelta(hours=6), NOW) is False
    assert policy.is_cooling_down(None, NOW) is False
    assert (
        policy.is_cooling_down(
            NOW - timedelta(minutes=59),
            NOW,
            "critical",
        )
        is True
    )
    assert (
        policy.is_cooling_down(
            NOW - timedelta(minutes=60),
            NOW,
            "critical",
        )
        is False
    )
    assert (
        policy.is_cooling_down(
            NOW - timedelta(minutes=719),
            NOW,
            "normal",
        )
        is True
    )
    assert (
        policy.is_cooling_down(
            NOW - timedelta(minutes=1440),
            NOW,
            "info",
        )
        is False
    )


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


def test_service_sends_system_alert_with_priority_routing(tmp_path) -> None:
    log = _Sink("log")
    telegram = _Sink("telegram")
    service = AlertService(
        AlertPolicy(),
        AlertStateStore(tmp_path / "state.sqlite3"),
        (log, telegram),
        now=lambda: NOW,
    )
    alert = Alert(
        fingerprint="system:health",
        severity="high",
        title="System alert",
        body="Operational only.",
        record_id=None,
        generated_at=NOW.isoformat(),
    )

    outage = service.send_system_alert(alert)
    repeat = service.send_system_alert(alert)
    recovery = service.send_system_alert(
        replace(alert, fingerprint="system:recovered", priority="info"),
        allow_escalation=False,
    )

    assert outage.alert is not None
    assert len(log.sent) == 2
    assert len(telegram.sent) == 1
    assert repeat.suppressed == "cooldown"
    assert recovery.alert is not None
    assert recovery.alert.priority == "info"
    assert log.sent[-1].priority == "info"
    assert len(telegram.sent) == 1


def test_policy_maps_change_severity_to_priority() -> None:
    policy = AlertPolicy(AlertParameters(min_severity="low"))

    previous = _record(id=1)
    low_current = _record(id=2, warning_count=2)
    low_alert = policy.evaluate(
        previous,
        low_current,
        detect_changes(previous, low_current),
        created=True,
    )
    assert low_alert is not None
    assert low_alert.priority == "info"

    medium_current = _record(id=3, confidence="high")
    medium_alert = policy.evaluate(
        previous,
        medium_current,
        detect_changes(previous, medium_current),
        created=True,
    )
    assert medium_alert is not None
    assert medium_alert.priority == "normal"

    high_current = _record(id=4, bias="buy_bias")
    high_alert = policy.evaluate(
        previous,
        high_current,
        detect_changes(previous, high_current),
        created=True,
    )
    assert high_alert is not None
    assert high_alert.priority == "high"


def test_policy_maps_high_change_with_imminent_event_to_critical() -> None:
    previous = _record(id=1)
    current = _record(
        id=2,
        bias="buy_bias",
        event_blackout=True,
        event_risk_level="imminent",
    )

    alert = AlertPolicy().evaluate(
        previous,
        current,
        detect_changes(previous, current),
        created=True,
    )

    assert alert is not None
    assert alert.severity == "high"
    assert alert.priority == "critical"
    assert "CRITICAL" in alert.title


def test_alert_priority_round_trip_and_legacy_payload() -> None:
    alert = _alert()
    assert alert.priority == "high"
    payload = alert.to_dict()
    assert payload["priority"] == "high"
    assert Alert.from_dict(payload).priority == "high"

    payload.pop("priority")
    assert Alert.from_dict(payload).priority == "high"
    payload["severity"] = "medium"
    assert Alert.from_dict(payload).priority == "normal"


def test_service_routes_by_priority(tmp_path) -> None:
    log = _Sink("log")
    telegram = _Sink("telegram")
    service = AlertService(
        AlertPolicy(AlertParameters(min_severity="low")),
        AlertStateStore(tmp_path / "state.sqlite3"),
        (log, telegram),
        now=lambda: NOW,
    )
    previous = _record(id=1)

    info_current = _record(id=2, warning_count=2)
    info = service.process(
        previous,
        info_current,
        detect_changes(previous, info_current),
        created=True,
    )
    assert info.alert is not None
    assert info.alert.priority == "info"
    assert len(log.sent) == 1
    assert len(telegram.sent) == 0

    high_current = _record(id=3, bias="buy_bias")
    high = service.process(
        previous,
        high_current,
        detect_changes(previous, high_current),
        created=True,
    )
    assert high.alert is not None
    assert high.alert.priority == "high"
    assert len(log.sent) == 2
    assert len(telegram.sent) == 1


def test_service_escalates_persistent_condition(tmp_path) -> None:
    now = [NOW]
    log = _Sink("log")
    telegram = _Sink("telegram")
    state = AlertStateStore(tmp_path / "state.sqlite3")
    service = AlertService(
        AlertPolicy(
            AlertParameters(
                high_cooldown_minutes=360,
                critical_cooldown_minutes=60,
                escalate_after_suppressions=3,
                escalation_floor_minutes=120,
            )
        ),
        state,
        (log, telegram),
        now=lambda: now[0],
    )
    previous = _record(id=1)
    current = _record(id=2, bias="buy_bias")
    changes = detect_changes(previous, current)

    first = service.process(previous, current, changes, created=True)
    assert first.alert is not None
    assert first.alert.priority == "high"

    now[0] = NOW + timedelta(minutes=1)
    second = service.process(previous, current, changes, created=True)
    assert second.suppressed == "cooldown"
    assert second.suppressed_priority == "high"

    now[0] = NOW + timedelta(minutes=2)
    third = service.process(previous, current, changes, created=True)
    assert third.suppressed == "cooldown"

    now[0] = NOW + timedelta(minutes=121)
    escalated = service.process(previous, current, changes, created=True)
    assert escalated.alert is not None
    assert escalated.alert.priority == "critical"
    assert log.sent[-1].priority == "critical"
    assert telegram.sent[-1].priority == "critical"
    condition = state.condition(escalated.alert.fingerprint)
    assert condition is not None
    assert condition.last_priority == "critical"
    assert condition.suppressed_count == 0
    assert condition.last_escalated_at == now[0]

    now[0] = NOW + timedelta(minutes=122)
    capped = service.process(previous, current, changes, created=True)
    assert capped.suppressed == "cooldown"
    assert capped.suppressed_priority == "high"

    now[0] = NOW + timedelta(minutes=362)
    resumed = service.process(previous, current, changes, created=True)
    assert resumed.alert is not None
    assert resumed.alert.priority == "high"


def test_service_escalation_floor_blocks_early_escalation(tmp_path) -> None:
    now = [NOW]
    log = _Sink("log")
    state = AlertStateStore(tmp_path / "state.sqlite3")
    service = AlertService(
        AlertPolicy(
            AlertParameters(
                high_cooldown_minutes=360,
                escalate_after_suppressions=3,
                escalation_floor_minutes=120,
            )
        ),
        state,
        (log,),
        now=lambda: now[0],
    )
    previous = _record(id=1)
    current = _record(id=2, bias="buy_bias")
    changes = detect_changes(previous, current)
    service.process(previous, current, changes, created=True)

    for minutes in (1, 2, 119):
        now[0] = NOW + timedelta(minutes=minutes)
        report = service.process(previous, current, changes, created=True)
        assert report.suppressed == "cooldown"
        assert report.alert is None

    now[0] = NOW + timedelta(minutes=121)
    escalated = service.process(previous, current, changes, created=True)
    assert escalated.alert is not None
    assert escalated.alert.priority == "critical"


def test_service_escalation_floor_uses_latest_send(tmp_path) -> None:
    now = [NOW]
    log = _Sink("log")
    state = AlertStateStore(tmp_path / "state.sqlite3")
    service = AlertService(
        AlertPolicy(
            AlertParameters(
                high_cooldown_minutes=1000,
                escalate_after_suppressions=3,
                escalation_floor_minutes=120,
            )
        ),
        state,
        (log,),
        now=lambda: now[0],
    )
    previous = _record(id=1)
    current = _record(id=2, bias="buy_bias")
    changes = detect_changes(previous, current)
    service.process(previous, current, changes, created=True)

    now[0] = NOW + timedelta(minutes=1)
    service.process(previous, current, changes, created=True)
    now[0] = NOW + timedelta(minutes=2)
    service.process(previous, current, changes, created=True)

    log.fail = True
    now[0] = NOW + timedelta(minutes=121)
    failed = service.process(previous, current, changes, created=True)
    assert failed.alert is not None
    assert failed.alert.priority == "critical"
    assert all(not item.ok for item in failed.deliveries)

    log.fail = False
    now[0] = NOW + timedelta(minutes=122)
    retried = service.process(previous, current, changes, created=True)
    assert any(item.ok for item in retried.retried)

    for minutes in (123, 124, 240, 241):
        now[0] = NOW + timedelta(minutes=minutes)
        report = service.process(previous, current, changes, created=True)
        assert report.suppressed == "cooldown"
        assert report.suppressed_priority == "high"

    now[0] = NOW + timedelta(minutes=242)
    escalated = service.process(previous, current, changes, created=True)
    assert escalated.alert is not None
    assert escalated.alert.priority == "critical"


def test_state_condition_tracks_suppression_and_escalation(tmp_path) -> None:
    store = AlertStateStore(tmp_path / "state.sqlite3")
    alert = _alert()

    store.record_suppression(alert, "high", NOW, 1)
    condition = store.condition(alert.fingerprint)
    assert condition is not None
    assert condition.last_priority == "high"
    assert condition.suppressed_count == 1
    assert condition.last_sent_at is None

    store.record_sent(alert, "high", NOW)
    condition = store.condition(alert.fingerprint)
    assert condition is not None
    assert condition.last_sent_at == NOW
    assert condition.suppressed_count == 0

    store.record_escalated(alert, "critical", NOW)
    condition = store.condition(alert.fingerprint)
    assert condition is not None
    assert condition.last_priority == "critical"
    assert condition.last_escalated_at == NOW


def test_state_migrates_v1_schema_to_v2(tmp_path) -> None:
    path = tmp_path / "state.sqlite3"
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE alert_deliveries (
                fingerprint TEXT NOT NULL,
                sink TEXT NOT NULL,
                record_id INTEGER,
                severity TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_attempt_at TEXT NOT NULL,
                sent_at TEXT,
                error TEXT,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (fingerprint, sink)
            )
            """
        )
        conn.execute(
            """
            INSERT INTO alert_deliveries (
                fingerprint, sink, record_id, severity, first_seen_at,
                last_attempt_at, sent_at, error, payload_json
            ) VALUES (
                'legacy', 'log', 1, 'high', ?, ?, ?, NULL, '{}'
            )
            """,
            (
                NOW.isoformat(),
                NOW.isoformat(),
                NOW.isoformat(),
            ),
        )
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
    finally:
        conn.close()

    store = AlertStateStore(path)
    assert store.condition("missing") is None
    assert store.condition_count() == 0

    store.record_suppression(_alert(), "high", NOW, 1)
    conn = sqlite3.connect(path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        table = conn.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type = 'table' AND name = 'alert_conditions'"
        ).fetchone()
        legacy = conn.execute(
            "SELECT priority, sent_at FROM alert_deliveries "
            "WHERE fingerprint = 'legacy'"
        ).fetchone()
    finally:
        conn.close()
    assert version == 2
    assert table is not None
    assert legacy is not None
    assert legacy[0] == "high"
    assert legacy[1] == NOW.isoformat()


def test_state_failed_higher_priority_does_not_mark_sent(tmp_path) -> None:
    store = AlertStateStore(tmp_path / "state.sqlite3")
    high = _alert()
    store.mark_sent(high, "log", NOW)

    critical = replace(high, priority="critical")
    store.mark_failed(
        critical,
        "log",
        NOW + timedelta(minutes=1),
        "delivery failed",
    )

    assert store.is_sent(high.fingerprint, "log", "high") is True
    assert store.is_sent(high.fingerprint, "log", "critical") is False
    assert store.last_sent_at(high.fingerprint, "critical") is None


def test_service_migrates_v1_before_delivery(tmp_path) -> None:
    path = tmp_path / "state.sqlite3"
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE alert_deliveries (
                fingerprint TEXT NOT NULL,
                sink TEXT NOT NULL,
                record_id INTEGER,
                severity TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_attempt_at TEXT NOT NULL,
                sent_at TEXT,
                error TEXT,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (fingerprint, sink)
            )
            """
        )
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
    finally:
        conn.close()

    sink = _Sink("log")
    service = AlertService(
        AlertPolicy(),
        AlertStateStore(path),
        (sink,),
        now=lambda: NOW,
    )
    previous = _record(id=1)
    current = _record(id=2, bias="buy_bias")

    report = service.process(
        previous,
        current,
        detect_changes(previous, current),
        created=True,
    )

    assert report.alert is not None
    assert report.alert.priority == "high"
    assert len(sink.sent) == 1
    conn = sqlite3.connect(path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    assert version == 2
