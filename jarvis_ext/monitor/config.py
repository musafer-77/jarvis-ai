"""Configuration for scheduled Gold Snapshot monitoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from jarvis_ext.alerts.policy import AlertParameters
from jarvis_ext.alerts.types import SEVERITY_RANK, AlertSeverity
from jarvis_ext.monitor.schedule import ScheduleParameters

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]


@dataclass(frozen=True, slots=True)
class MonitorParameters:
    symbol: str = "XAU/USD"
    interval: str = "1day"
    outputsize: int = 250
    min_severity: AlertSeverity = "high"
    cooldown_minutes: int = 360
    notify_on_first_run: bool = False

    def __post_init__(self) -> None:
        if not self.symbol.strip():
            raise ValueError("monitor symbol must not be empty.")
        if not self.interval.strip():
            raise ValueError("monitor interval must not be empty.")
        if (
            isinstance(self.outputsize, bool)
            or not isinstance(self.outputsize, int)
            or not 250 <= self.outputsize <= 5000
        ):
            raise ValueError("monitor outputsize must be between 250 and 5000.")
        if self.min_severity not in SEVERITY_RANK:
            raise ValueError("monitor min_severity is invalid.")
        if (
            isinstance(self.cooldown_minutes, bool)
            or not isinstance(self.cooldown_minutes, int)
            or not 0 <= self.cooldown_minutes <= 7 * 24 * 60
        ):
            raise ValueError(
                "monitor cooldown_minutes must be between 0 and 10080."
            )
        if not isinstance(self.notify_on_first_run, bool):
            raise ValueError("monitor notify_on_first_run must be a boolean.")

    def alert_parameters(self) -> AlertParameters:
        return AlertParameters(
            min_severity=self.min_severity,
            cooldown_minutes=self.cooldown_minutes,
            notify_on_first_run=self.notify_on_first_run,
        )


@dataclass(frozen=True, slots=True)
class AlertSettings:
    telegram_enabled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.telegram_enabled, bool):
            raise ValueError("alerts telegram_enabled must be a boolean.")


@dataclass(frozen=True, slots=True)
class MonitorConfig:
    monitor: MonitorParameters = MonitorParameters()
    alerts: AlertSettings = AlertSettings()
    schedule: ScheduleParameters = ScheduleParameters()

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_monitor_config(path: str | Path) -> MonitorConfig:
    config_path = Path(path)
    if not config_path.exists():
        return MonitorConfig()
    try:
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError("monitor configuration could not be read.") from exc

    monitor = _parse_monitor(data.get("monitor", {}))
    alerts = _parse_alerts(data.get("alerts", {}))
    schedule = _parse_schedule(data.get("schedule", {}))
    return MonitorConfig(
        monitor=monitor,
        alerts=alerts,
        schedule=schedule,
    )


def _parse_monitor(value: object) -> MonitorParameters:
    if value is None:
        return MonitorParameters()
    if not isinstance(value, dict):
        raise ValueError("[monitor] must be a table.")
    _reject_unknown(
        value,
        {
            "symbol",
            "interval",
            "outputsize",
            "min_severity",
            "cooldown_minutes",
            "notify_on_first_run",
        },
        "monitor",
    )
    defaults = MonitorParameters()
    return MonitorParameters(
        symbol=_string(value, "symbol", defaults.symbol),
        interval=_string(value, "interval", defaults.interval),
        outputsize=_integer(value, "outputsize", defaults.outputsize),
        min_severity=_severity(value, "min_severity", defaults.min_severity),
        cooldown_minutes=_integer(
            value,
            "cooldown_minutes",
            defaults.cooldown_minutes,
        ),
        notify_on_first_run=_boolean(
            value,
            "notify_on_first_run",
            defaults.notify_on_first_run,
        ),
    )


def _parse_alerts(value: object) -> AlertSettings:
    if value is None:
        return AlertSettings()
    if not isinstance(value, dict):
        raise ValueError("[alerts] must be a table.")
    _reject_unknown(
        value,
        {"telegram_enabled"},
        "alerts",
    )
    defaults = AlertSettings()
    return AlertSettings(
        telegram_enabled=_boolean(
            value,
            "telegram_enabled",
            defaults.telegram_enabled,
        )
    )


def _parse_schedule(value: object) -> ScheduleParameters:
    if value is None:
        return ScheduleParameters()
    if not isinstance(value, dict):
        raise ValueError("[schedule] must be a table.")
    _reject_unknown(
        value,
        {
            "enabled",
            "session_aware",
            "base_interval_minutes",
            "hot_interval_minutes",
            "event_hot_before_minutes",
            "event_hot_after_minutes",
            "stale_after_hours",
            "error_retry_minutes",
            "max_credits_per_day",
            "credits_per_run",
        },
        "schedule",
    )
    defaults = ScheduleParameters()
    return ScheduleParameters(
        enabled=_boolean(value, "enabled", defaults.enabled, "schedule"),
        session_aware=_boolean(
            value, "session_aware", defaults.session_aware, "schedule"
        ),
        base_interval_minutes=_integer(
            value,
            "base_interval_minutes",
            defaults.base_interval_minutes,
            "schedule",
        ),
        hot_interval_minutes=_integer(
            value,
            "hot_interval_minutes",
            defaults.hot_interval_minutes,
            "schedule",
        ),
        event_hot_before_minutes=_integer(
            value,
            "event_hot_before_minutes",
            defaults.event_hot_before_minutes,
            "schedule",
        ),
        event_hot_after_minutes=_integer(
            value,
            "event_hot_after_minutes",
            defaults.event_hot_after_minutes,
            "schedule",
        ),
        stale_after_hours=_integer(
            value,
            "stale_after_hours",
            defaults.stale_after_hours,
            "schedule",
        ),
        error_retry_minutes=_integer(
            value,
            "error_retry_minutes",
            defaults.error_retry_minutes,
            "schedule",
        ),
        max_credits_per_day=_integer(
            value,
            "max_credits_per_day",
            defaults.max_credits_per_day,
            "schedule",
        ),
        credits_per_run=_integer(
            value,
            "credits_per_run",
            defaults.credits_per_run,
            "schedule",
        ),
    )


def _reject_unknown(
    value: dict[str, Any],
    allowed: set[str],
    section: str,
) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError(
            f"unknown [{section}] key: {', '.join(unknown)}."
        )


def _string(value: dict[str, Any], key: str, default: str) -> str:
    raw = value.get(key, default)
    if not isinstance(raw, str):
        raise ValueError(f"[monitor] {key} must be a string.")
    return raw


def _integer(
    value: dict[str, Any],
    key: str,
    default: int,
    section: str = "monitor",
) -> int:
    raw = value.get(key, default)
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"[{section}] {key} must be an integer.")
    return raw


def _boolean(
    value: dict[str, Any],
    key: str,
    default: bool,
    section: str | None = None,
) -> bool:
    raw = value.get(key, default)
    if not isinstance(raw, bool):
        prefix = f"[{section}] " if section else ""
        raise ValueError(f"{prefix}{key} must be a boolean.")
    return raw


def _severity(
    value: dict[str, Any],
    key: str,
    default: AlertSeverity,
) -> AlertSeverity:
    raw = value.get(key, default)
    if not isinstance(raw, str) or raw not in SEVERITY_RANK:
        raise ValueError(f"[monitor] {key} is invalid.")
    return raw  # type: ignore[return-value]


__all__ = [
    "AlertSettings",
    "MonitorConfig",
    "MonitorParameters",
    "ScheduleParameters",
    "load_monitor_config",
]
