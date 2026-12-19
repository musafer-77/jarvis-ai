from __future__ import annotations

import datetime as datetime_module
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.alerts import (
    Alert,
    AlertError,
    AlertParameters,
    AlertPolicy,
    AlertService,
    AlertStateStore,
)
from jarvis_ext.alerts.paths import default_alert_state_path
from jarvis_ext.data.price import PriceError
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import (
    MonitorConfig,
    MonitorError,
    MonitorParameters,
    MonitorRunner,
    MonitorStateStore,
    ScheduleParameters,
    SchedulingPolicy,
    load_monitor_config,
)


@dataclass(frozen=True)
class _Technical:
    regime: str = "trending_up"
    close: float = 2500.0
    change_pct: float | None = 0.5


@dataclass(frozen=True)
class _EventRisk:
    level: str = "low"
    blackout: bool = False


@dataclass(frozen=True)
class _Quality:
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Snapshot:
    symbol: str = "XAU/USD"
    interval: str = "1day"
    generated_at: str = "2026-12-04T12:00:00+00:00"
    rules_version: str = "gold_snapshot_v5"
    bias: str = "wait"
    confidence: str = "medium"
    technical: _Technical = _Technical()
    event_risk: _EventRisk = _EventRisk()
    missing: tuple[str, ...] = ()
    quality: _Quality = _Quality()
    surprise_context: object | None = None


class _SnapshotBuilder:
    def __init__(self, snapshot: _Snapshot) -> None:
        self.snapshot = snapshot
        self.calls: list[dict[str, object]] = []

    def __call__(self, **kwargs: object) -> _Snapshot:
        self.calls.append(kwargs)
        return self.snapshot


def _freeze_monitor_cli_clock(monkeypatch) -> None:
    moment = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return moment.replace(tzinfo=None)
            return moment.astimezone(tz)

    monkeypatch.setattr(datetime_module, "datetime", _FixedDatetime)
    monkeypatch.setattr("jarvis_ext.monitor.runner.datetime", _FixedDatetime)


class _TimeoutSnapshotBuilder:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def __call__(self, **kwargs: object) -> _Snapshot:
        self.calls.append(kwargs)
        raise PriceError("price provider timed out")


class _Sink:
    name = "log"

    def __init__(self) -> None:
        self.sent: list[Alert] = []

    def send(self, alert: Alert) -> None:
        self.sent.append(alert)


def _runner(
    tmp_path: Path,
    snapshot: _Snapshot,
) -> tuple[MonitorRunner, _SnapshotBuilder, _Sink, SnapshotStore]:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    sink = _Sink()
    service = AlertService(
        AlertPolicy(AlertParameters(min_severity="high")),
        AlertStateStore(tmp_path / "state.sqlite3"),
        (sink,),
        now=lambda: datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
    )
    builder = _SnapshotBuilder(snapshot)
    runner = MonitorRunner(
        MonitorConfig(monitor=MonitorParameters()),
        snapshot_builder=builder,
        history_store=store,
        alert_service=service,
        state_store=MonitorStateStore(tmp_path / "monitor_state.sqlite3"),
        policy=SchedulingPolicy(ScheduleParameters(enabled=False)),
        now=lambda: datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
    )
    return runner, builder, sink, store


def test_monitor_config_defaults_and_sections(tmp_path) -> None:
    missing = load_monitor_config(tmp_path / "missing.toml")
    assert missing.monitor.symbol == "XAU/USD"
    assert missing.alerts.min_severity == "high"
    assert missing.alerts.log_min_priority == "info"
    assert missing.alerts.telegram_min_priority == "high"
    assert missing.alerts.high_cooldown_minutes == 360
    assert missing.alerts.escalate_after_suppressions == 3
    assert missing.alerts.telegram_enabled is False
    assert missing.schedule.enabled is True
    assert missing.schedule.base_interval_minutes == 30
    assert missing.health.enabled is True
    assert missing.health.stale_after_hours == 6
    assert missing.health.after_consecutive_errors == 3
    assert missing.health.recovery_notice is True

    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[monitor]\n"
        "symbol = \"XAU/USD\"\n"
        "interval = \"1day\"\n"
        "outputsize = 300\n"
        "[schedule]\n"
        "base_interval_minutes = 45\n"
        "hot_interval_minutes = 15\n"
        "[alerts]\n"
        "telegram_enabled = true\n"
        "min_severity = \"medium\"\n"
        "notify_on_first_run = true\n"
        "log_min_priority = \"normal\"\n"
        "telegram_min_priority = \"critical\"\n"
        "high_cooldown_minutes = 60\n"
        "escalate_after_suppressions = 5\n"
        "[health]\n"
        "enabled = false\n"
        "stale_after_hours = 4\n"
        "after_consecutive_errors = 2\n"
        "recovery_notice = false\n",
        encoding="utf-8",
    )
    config = load_monitor_config(path)
    assert config.monitor.outputsize == 300
    assert config.alerts.min_severity == "medium"
    assert config.alerts.notify_on_first_run is True
    assert config.alerts.log_min_priority == "normal"
    assert config.alerts.telegram_min_priority == "critical"
    assert config.alerts.high_cooldown_minutes == 60
    assert config.alerts.escalate_after_suppressions == 5
    assert config.schedule.base_interval_minutes == 45
    assert config.schedule.hot_interval_minutes == 15
    assert config.alerts.telegram_enabled is True
    assert config.health.enabled is False
    assert config.health.stale_after_hours == 4
    assert config.health.after_consecutive_errors == 2
    assert config.health.recovery_notice is False


def test_monitor_config_rejects_unknown_key(tmp_path) -> None:
    path = tmp_path / "jarvis.toml"
    path.write_text("[monitor]\nsurprise = true\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unknown \\[monitor\\] key"):
        load_monitor_config(path)


def test_monitor_config_rejects_unknown_schedule_key(tmp_path) -> None:
    path = tmp_path / "jarvis.toml"
    path.write_text("[schedule]\nheartbeat = 5\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unknown \\[schedule\\] key"):
        load_monitor_config(path)


def test_monitor_config_rejects_unknown_health_key(tmp_path) -> None:
    path = tmp_path / "jarvis.toml"
    path.write_text("[health]\nwebhook = true\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unknown \\[health\\] key"):
        load_monitor_config(path)


def test_monitor_runner_saves_and_alerts(tmp_path) -> None:
    snapshot = _Snapshot(bias="buy_bias", confidence="high")
    runner, builder, sink, store = _runner(tmp_path, snapshot)
    previous = _Snapshot(generated_at="2026-12-03T12:00:00+00:00")
    runner._snapshot_builder = _SnapshotBuilder(previous)
    first = runner.run()
    assert first.created is True
    assert len(sink.sent) == 0

    runner._snapshot_builder = builder
    second = runner.run()

    assert second.created is True
    assert second.saved is not None
    assert second.saved.id == 2
    assert len(second.changes) == 2
    assert len(sink.sent) == 1
    assert store.count() == 2


def test_monitor_runner_duplicate_does_not_alert(tmp_path) -> None:
    snapshot = _Snapshot(bias="buy_bias", confidence="high")
    runner, builder, sink, store = _runner(tmp_path, snapshot)

    first = runner.run()
    second = runner.run()

    assert first.created is True
    assert second.created is False
    assert len(sink.sent) == 0
    assert store.count() == 1
    assert builder.calls


def test_monitor_runner_dry_run_writes_nothing(tmp_path) -> None:
    runner, _, sink, store = _runner(tmp_path, _Snapshot())

    result = runner.run(dry_run=True)

    assert result.saved is None
    assert result.created is False
    assert store.count() == 0
    assert not (tmp_path / "history.sqlite3").exists()
    assert not (tmp_path / "monitor_state.sqlite3").exists()
    assert len(sink.sent) == 0


def test_monitor_runner_skips_when_market_closed(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    state_store = MonitorStateStore(tmp_path / "monitor_state.sqlite3")
    now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    state_store.record_success(now - timedelta(hours=1), "seed", 4)
    builder = _SnapshotBuilder(_Snapshot())
    runner = MonitorRunner(
        MonitorConfig(monitor=MonitorParameters()),
        snapshot_builder=builder,
        history_store=store,
        state_store=state_store,
        now=lambda: now,
    )

    result = runner.run()

    assert result.skipped is True
    assert result.snapshot is None
    assert result.decision is not None
    assert result.decision.reason == "market_closed"
    assert not builder.calls
    assert state_store.load().last_skip_at == now


def test_monitor_runner_records_timeout_and_backs_off(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    state_store = MonitorStateStore(tmp_path / "monitor_state.sqlite3")
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    state_store.record_success(now, "seed", 0)
    builder = _TimeoutSnapshotBuilder()
    runner = MonitorRunner(
        MonitorConfig(monitor=MonitorParameters()),
        snapshot_builder=builder,
        history_store=store,
        state_store=state_store,
        now=lambda: now,
    )

    with pytest.raises(PriceError, match="timed out"):
        runner.run(force=True)

    state = state_store.load()
    assert state.last_error == "PriceError: price provider timed out"
    assert state.last_attempt_at == now
    assert state.credits_today == 0
    assert builder.calls
    assert store.count() == 0

    check = runner.run(check=True)
    assert check.skipped is True
    assert check.decision is not None
    assert check.decision.reason == "error_backoff"


def test_monitor_runner_alerts_after_consecutive_errors(tmp_path) -> None:
    runner, _, sink, _ = _runner(tmp_path, _Snapshot())
    runner._snapshot_builder = _TimeoutSnapshotBuilder()

    for _ in range(3):
        with pytest.raises(PriceError, match="timed out"):
            runner.run()

    assert len(sink.sent) == 1
    assert sink.sent[0].title.startswith("JARVIS monitor erroring")
    assert "PriceError: price provider timed out" in sink.sent[0].body
    state = runner._state_store.load()  # type: ignore[union-attr]
    assert state.consecutive_errors == 3
    assert state.health_breach_since is not None

    check = runner.run(check=True)
    assert check.health is not None
    assert check.health.status == "erroring"
    assert len(sink.sent) == 1

    with pytest.raises(PriceError, match="timed out"):
        runner.run()
    assert len(sink.sent) == 1

    runner._snapshot_builder = _SnapshotBuilder(_Snapshot())
    recovered = runner.run()

    assert recovered.health is not None
    assert recovered.health.status == "ok"
    assert recovered.health_alert is not None
    assert recovered.health_alert.alert is not None
    assert recovered.health_alert.alert.title == "JARVIS monitor recovered"
    assert recovered.health_alert.alert.priority == "info"
    assert len(sink.sent) == 2
    state = runner._state_store.load()  # type: ignore[union-attr]
    assert state.consecutive_errors == 0
    assert state.health_breach_since is None


def test_monitor_runner_preserves_fetch_error_when_state_write_fails(
    monkeypatch, tmp_path
) -> None:
    runner, _, _, _ = _runner(tmp_path, _Snapshot())
    runner._snapshot_builder = _TimeoutSnapshotBuilder()

    def _fail(*args: object, **kwargs: object) -> None:
        raise MonitorError("monitor state is unavailable")

    monkeypatch.setattr(runner._state_store, "record_error", _fail)

    with pytest.raises(PriceError, match="timed out"):
        runner.run()


def test_monitor_runner_alerts_stale_when_budget_blocks_fetch(
    tmp_path,
) -> None:
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    store = SnapshotStore(tmp_path / "history.sqlite3")
    state_store = MonitorStateStore(tmp_path / "monitor_state.sqlite3")
    state_store.record_success(now - timedelta(hours=7), "seed", 700)
    sink = _Sink()
    service = AlertService(
        AlertPolicy(AlertParameters(min_severity="high")),
        AlertStateStore(tmp_path / "state.sqlite3"),
        (sink,),
        now=lambda: now,
    )
    builder = _SnapshotBuilder(_Snapshot())
    runner = MonitorRunner(
        MonitorConfig(monitor=MonitorParameters()),
        snapshot_builder=builder,
        history_store=store,
        alert_service=service,
        state_store=state_store,
        now=lambda: now,
    )

    result = runner.run()

    assert result.skipped is True
    assert result.decision is not None
    assert result.decision.reason == "budget"
    assert not builder.calls
    assert result.health is not None
    assert result.health.status == "stale"
    assert result.health_alert is not None
    assert result.health_alert.alert is not None
    assert sink.sent[0].title.startswith("JARVIS monitor stale")
    assert state_store.load().health_breach_since == now


def test_monitor_cli_json(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setenv(
        "JARVIS_SNAPSHOT_DB", str(tmp_path / "history.sqlite3")
    )
    monkeypatch.setenv(
        "JARVIS_ALERT_STATE_DB", str(tmp_path / "state.sqlite3")
    )
    monkeypatch.setenv(
        "JARVIS_ALERT_LOG", str(tmp_path / "alerts.log")
    )
    monkeypatch.setenv(
        "JARVIS_MONITOR_STATE_DB",
        str(tmp_path / "monitor_state.sqlite3"),
    )
    monkeypatch.setattr(
        "jarvis_ext.monitor.runner.build_snapshot",
        _SnapshotBuilder(_Snapshot(bias="buy_bias", confidence="high")),
    )
    _freeze_monitor_cli_clock(monkeypatch)

    code = main(["monitor", "run", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] is True
    assert payload["saved"]["id"] == 1
    assert payload["snapshot"]["bias"] == "buy_bias"
    assert payload["health"]["status"] == "ok"
    assert payload["health_alert"] is None


def test_monitor_cli_dry_run_writes_nothing(monkeypatch, capsys, tmp_path) -> None:
    history = tmp_path / "history.sqlite3"
    state = tmp_path / "state.sqlite3"
    log = tmp_path / "alerts.log"
    monitor_state = tmp_path / "monitor_state.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(history))
    monkeypatch.setenv("JARVIS_ALERT_STATE_DB", str(state))
    monkeypatch.setenv("JARVIS_ALERT_LOG", str(log))
    monkeypatch.setenv("JARVIS_MONITOR_STATE_DB", str(monitor_state))
    monkeypatch.setattr(
        "jarvis_ext.monitor.runner.build_snapshot",
        _SnapshotBuilder(_Snapshot()),
    )

    code = main(["monitor", "run", "--dry-run", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] is False
    assert payload["saved"] is None
    assert not history.exists()
    assert not state.exists()
    assert not log.exists()
    assert not monitor_state.exists()


def test_monitor_cli_check_does_not_fetch(monkeypatch, capsys, tmp_path) -> None:
    history = tmp_path / "history.sqlite3"
    state = tmp_path / "state.sqlite3"
    log = tmp_path / "alerts.log"
    monitor_state = tmp_path / "monitor_state.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(history))
    monkeypatch.setenv("JARVIS_ALERT_STATE_DB", str(state))
    monkeypatch.setenv("JARVIS_ALERT_LOG", str(log))
    monkeypatch.setenv("JARVIS_MONITOR_STATE_DB", str(monitor_state))

    def fail(**kwargs: object) -> None:
        raise AssertionError("check must not fetch")

    monkeypatch.setattr("jarvis_ext.monitor.runner.build_snapshot", fail)

    code = main(["monitor", "run", "--check", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["snapshot"] is None
    assert payload["decision"]["due"] is True
    assert payload["decision"]["reason"] == "first_run"
    assert not history.exists()
    assert not monitor_state.exists()


def test_monitor_cli_force_respects_budget(monkeypatch, capsys, tmp_path) -> None:
    history = tmp_path / "history.sqlite3"
    state = tmp_path / "state.sqlite3"
    log = tmp_path / "alerts.log"
    monitor_state = tmp_path / "monitor_state.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(history))
    monkeypatch.setenv("JARVIS_ALERT_STATE_DB", str(state))
    monkeypatch.setenv("JARVIS_ALERT_LOG", str(log))
    monkeypatch.setenv("JARVIS_MONITOR_STATE_DB", str(monitor_state))
    MonitorStateStore(monitor_state).record_success(
        datetime.now(timezone.utc), "seed", 700
    )
    builder = _SnapshotBuilder(_Snapshot())
    monkeypatch.setattr("jarvis_ext.monitor.runner.build_snapshot", builder)

    code = main(["monitor", "run", "--force", "--format", "json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skipped"] is True
    assert payload["decision"]["reason"] == "budget"
    assert not builder.calls

    code = main(
        [
            "monitor",
            "run",
            "--force",
            "--ignore-budget",
            "--format",
            "json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] is True
    assert payload["decision"]["reason"] == "forced"
    assert builder.calls


def test_monitor_cli_status_after_run(monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setenv(
        "JARVIS_SNAPSHOT_DB", str(tmp_path / "history.sqlite3")
    )
    monkeypatch.setenv(
        "JARVIS_ALERT_STATE_DB", str(tmp_path / "state.sqlite3")
    )
    monkeypatch.setenv(
        "JARVIS_ALERT_LOG", str(tmp_path / "alerts.log")
    )
    monkeypatch.setenv(
        "JARVIS_MONITOR_STATE_DB",
        str(tmp_path / "monitor_state.sqlite3"),
    )
    monkeypatch.setattr(
        "jarvis_ext.monitor.runner.build_snapshot",
        _SnapshotBuilder(_Snapshot()),
    )
    _freeze_monitor_cli_clock(monkeypatch)
    assert main(["monitor", "run", "--format", "json"]) == 0
    capsys.readouterr()

    code = main(["monitor", "status", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["history"]["count"] == 1
    assert payload["history"]["latest"]["id"] == 1
    assert payload["alerts"]["pending"] == 0
    assert payload["monitor_health"]["status"] == "ok"
    assert payload["monitor_health"]["consecutive_errors"] == 0


def test_alert_path_rejects_repository(monkeypatch) -> None:
    monkeypatch.setenv(
        "JARVIS_ALERT_STATE_DB",
        str(Path.cwd() / "alert_state.sqlite3"),
    )

    with pytest.raises(AlertError, match="inside the repository"):
        default_alert_state_path()
