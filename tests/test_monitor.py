from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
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
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import (
    MonitorConfig,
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
    assert missing.monitor.min_severity == "high"
    assert missing.alerts.telegram_enabled is False
    assert missing.schedule.enabled is True
    assert missing.schedule.base_interval_minutes == 30

    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[monitor]\n"
        "symbol = \"XAU/USD\"\n"
        "interval = \"1day\"\n"
        "outputsize = 300\n"
        "min_severity = \"medium\"\n"
        "cooldown_minutes = 60\n"
        "notify_on_first_run = true\n"
        "[schedule]\n"
        "base_interval_minutes = 45\n"
        "hot_interval_minutes = 15\n"
        "[alerts]\n"
        "telegram_enabled = true\n",
        encoding="utf-8",
    )
    config = load_monitor_config(path)
    assert config.monitor.outputsize == 300
    assert config.monitor.min_severity == "medium"
    assert config.monitor.notify_on_first_run is True
    assert config.schedule.base_interval_minutes == 45
    assert config.schedule.hot_interval_minutes == 15
    assert config.alerts.telegram_enabled is True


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

    code = main(["monitor", "run", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] is True
    assert payload["saved"]["id"] == 1
    assert payload["snapshot"]["bias"] == "buy_bias"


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
    assert main(["monitor", "run", "--format", "json"]) == 0
    capsys.readouterr()

    code = main(["monitor", "status", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["history"]["count"] == 1
    assert payload["history"]["latest"]["id"] == 1
    assert payload["alerts"]["pending"] == 0


def test_alert_path_rejects_repository(monkeypatch) -> None:
    monkeypatch.setenv(
        "JARVIS_ALERT_STATE_DB",
        str(Path.cwd() / "alert_state.sqlite3"),
    )

    with pytest.raises(AlertError, match="inside the repository"):
        default_alert_state_path()
