"""Configuration for scheduled Gold Snapshot monitoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from jarvis_ext.alerts.policy import AlertParameters
from jarvis_ext.alerts.types import (
    PRIORITY_RANK,
    SEVERITY_RANK,
    AlertPriority,
    AlertSeverity,
)
from jarvis_ext.monitor.health import HealthParameters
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


@dataclass(frozen=True, slots=True)
class AlertSettings:
    telegram_enabled: bool = False
    min_severity: AlertSeverity = "high"
    notify_on_first_run: bool = False
    log_min_priority: AlertPriority = "info"
    telegram_min_priority: AlertPriority = "high"
    critical_cooldown_minutes: int = 60
    high_cooldown_minutes: int = 360
    normal_cooldown_minutes: int = 720
    info_cooldown_minutes: int = 1440
    escalate_after_suppressions: int = 3
    escalation_floor_minutes: int = 120

    def __post_init__(self) -> None:
        if not isinstance(self.telegram_enabled, bool):
            raise ValueError("alerts telegram_enabled must be a boolean.")
        if self.min_severity not in SEVERITY_RANK:
            raise ValueError("alerts min_severity is invalid.")
        if not isinstance(self.notify_on_first_run, bool):
            raise ValueError("alerts notify_on_first_run must be a boolean.")
        if self.log_min_priority not in PRIORITY_RANK:
            raise ValueError("alerts log_min_priority is invalid.")
        if self.telegram_min_priority not in PRIORITY_RANK:
            raise ValueError("alerts telegram_min_priority is invalid.")
        for name, value in (
            ("critical_cooldown_minutes", self.critical_cooldown_minutes),
            ("high_cooldown_minutes", self.high_cooldown_minutes),
            ("normal_cooldown_minutes", self.normal_cooldown_minutes),
            ("info_cooldown_minutes", self.info_cooldown_minutes),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 7 * 24 * 60
            ):
                raise ValueError(
                    f"alerts {name} must be between 0 and 10080."
                )
        if (
            isinstance(self.escalation_floor_minutes, bool)
            or not isinstance(self.escalation_floor_minutes, int)
            or not 1 <= self.escalation_floor_minutes <= 7 * 24 * 60
        ):
            raise ValueError(
                "alerts escalation_floor_minutes must be between 1 and 10080."
            )
        if (
            isinstance(self.escalate_after_suppressions, bool)
            or not isinstance(self.escalate_after_suppressions, int)
            or not 1 <= self.escalate_after_suppressions <= 100
        ):
            raise ValueError(
                "alerts escalate_after_suppressions must be between 1 and 100."
            )

    def alert_parameters(self) -> AlertParameters:
        return AlertParameters(
            min_severity=self.min_severity,
            notify_on_first_run=self.notify_on_first_run,
            log_min_priority=self.log_min_priority,
            telegram_min_priority=self.telegram_min_priority,
            critical_cooldown_minutes=self.critical_cooldown_minutes,
            high_cooldown_minutes=self.high_cooldown_minutes,
            normal_cooldown_minutes=self.normal_cooldown_minutes,
            info_cooldown_minutes=self.info_cooldown_minutes,
            escalate_after_suppressions=self.escalate_after_suppressions,
            escalation_floor_minutes=self.escalation_floor_minutes,
        )


@dataclass(frozen=True, slots=True)
class HealthSettings:
    enabled: bool = True
    stale_after_hours: int = 6
    after_consecutive_errors: int = 3
    recovery_notice: bool = True

    def __post_init__(self) -> None:
        self.health_parameters()

    def health_parameters(self) -> HealthParameters:
        return HealthParameters(
            enabled=self.enabled,
            stale_after_hours=self.stale_after_hours,
            after_consecutive_errors=self.after_consecutive_errors,
            recovery_notice=self.recovery_notice,
        )


@dataclass(frozen=True, slots=True)
class MonitorConfig:
    monitor: MonitorParameters = MonitorParameters()
    alerts: AlertSettings = AlertSettings()
    schedule: ScheduleParameters = ScheduleParameters()
    health: HealthSettings = HealthSettings()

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
    health = _parse_health(data.get("health", {}))
    return MonitorConfig(
        monitor=monitor,
        alerts=alerts,
        schedule=schedule,
        health=health,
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
        },
        "monitor",
    )
    defaults = MonitorParameters()
    return MonitorParameters(
        symbol=_string(value, "symbol", defaults.symbol),
        interval=_string(value, "interval", defaults.interval),
        outputsize=_integer(value, "outputsize", defaults.outputsize),
    )


def _parse_alerts(value: object) -> AlertSettings:
    if value is None:
        return AlertSettings()
    if not isinstance(value, dict):
        raise ValueError("[alerts] must be a table.")
    _reject_unknown(
        value,
        {
            "telegram_enabled",
            "min_severity",
            "notify_on_first_run",
            "log_min_priority",
            "telegram_min_priority",
            "critical_cooldown_minutes",
            "high_cooldown_minutes",
            "normal_cooldown_minutes",
            "info_cooldown_minutes",
            "escalate_after_suppressions",
            "escalation_floor_minutes",
        },
        "alerts",
    )
    defaults = AlertSettings()
    return AlertSettings(
        telegram_enabled=_boolean(
            value,
            "telegram_enabled",
            defaults.telegram_enabled,
            "alerts",
        ),
        min_severity=_severity(
            value,
            "min_severity",
            defaults.min_severity,
            "alerts",
        ),
        notify_on_first_run=_boolean(
            value,
            "notify_on_first_run",
            defaults.notify_on_first_run,
            "alerts",
        ),
        log_min_priority=_priority(
            value,
            "log_min_priority",
            defaults.log_min_priority,
        ),
        telegram_min_priority=_priority(
            value,
            "telegram_min_priority",
            defaults.telegram_min_priority,
        ),
        critical_cooldown_minutes=_integer(
            value,
            "critical_cooldown_minutes",
            defaults.critical_cooldown_minutes,
            "alerts",
        ),
        high_cooldown_minutes=_integer(
            value,
            "high_cooldown_minutes",
            defaults.high_cooldown_minutes,
            "alerts",
        ),
        normal_cooldown_minutes=_integer(
            value,
            "normal_cooldown_minutes",
            defaults.normal_cooldown_minutes,
            "alerts",
        ),
        info_cooldown_minutes=_integer(
            value,
            "info_cooldown_minutes",
            defaults.info_cooldown_minutes,
            "alerts",
        ),
        escalate_after_suppressions=_integer(
            value,
            "escalate_after_suppressions",
            defaults.escalate_after_suppressions,
            "alerts",
        ),
        escalation_floor_minutes=_integer(
            value,
            "escalation_floor_minutes",
            defaults.escalation_floor_minutes,
            "alerts",
        ),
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


def _parse_health(value: object) -> HealthSettings:
    if value is None:
        return HealthSettings()
    if not isinstance(value, dict):
        raise ValueError("[health] must be a table.")
    _reject_unknown(
        value,
        {
            "enabled",
            "stale_after_hours",
            "after_consecutive_errors",
            "recovery_notice",
        },
        "health",
    )
    defaults = HealthSettings()
    return HealthSettings(
        enabled=_boolean(value, "enabled", defaults.enabled, "health"),
        stale_after_hours=_integer(
            value,
            "stale_after_hours",
            defaults.stale_after_hours,
            "health",
        ),
        after_consecutive_errors=_integer(
            value,
            "after_consecutive_errors",
            defaults.after_consecutive_errors,
            "health",
        ),
        recovery_notice=_boolean(
            value,
            "recovery_notice",
            defaults.recovery_notice,
            "health",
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
    section: str = "monitor",
) -> AlertSeverity:
    raw = value.get(key, default)
    if not isinstance(raw, str) or raw not in SEVERITY_RANK:
        raise ValueError(f"[{section}] {key} is invalid.")
    return raw  # type: ignore[return-value]


def _priority(
    value: dict[str, Any],
    key: str,
    default: AlertPriority,
) -> AlertPriority:
    raw = value.get(key, default)
    if not isinstance(raw, str) or raw not in PRIORITY_RANK:
        raise ValueError(f"[alerts] {key} is invalid.")
    return raw  # type: ignore[return-value]


__all__ = [
    "AlertSettings",
    "HealthSettings",
    "MonitorConfig",
    "MonitorParameters",
    "ScheduleParameters",
    "load_monitor_config",
]
