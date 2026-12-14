"""Deterministic monitor health evaluation and operational alerts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from jarvis_ext.alerts.types import Alert, AlertPriority
from jarvis_ext.monitor._time import as_utc as _as_utc
from jarvis_ext.monitor._time import iso_utc as _iso
from jarvis_ext.monitor.state import MonitorState

MonitorHealthStatus = Literal[
    "ok",
    "stale",
    "erroring",
    "closed",
    "unknown",
    "disabled",
]

_SECRET_PATTERN = re.compile(
    r"(?i)\b(apikey|api_key|token|secret)=([^&\s]+)"
)


@dataclass(frozen=True, slots=True)
class HealthParameters:
    enabled: bool = True
    stale_after_hours: int = 6
    after_consecutive_errors: int = 3
    recovery_notice: bool = True

    def __post_init__(self) -> None:
        for name in ("enabled", "recovery_notice"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"health {name} must be a boolean.")
        if (
            isinstance(self.stale_after_hours, bool)
            or not isinstance(self.stale_after_hours, int)
            or not 1 <= self.stale_after_hours <= 24 * 7
        ):
            raise ValueError(
                "health stale_after_hours must be between 1 and 168."
            )
        if (
            isinstance(self.after_consecutive_errors, bool)
            or not isinstance(self.after_consecutive_errors, int)
            or not 1 <= self.after_consecutive_errors <= 100
        ):
            raise ValueError(
                "health after_consecutive_errors must be between 1 and 100."
            )


@dataclass(frozen=True, slots=True)
class MonitorHealth:
    status: MonitorHealthStatus
    reason: str
    session: str
    age_hours: float | None = None
    consecutive_errors: int = 0
    last_success_at: datetime | None = None
    last_error_at: datetime | None = None
    last_attempt_at: datetime | None = None
    last_error: str | None = None
    breach_since: datetime | None = None
    schedule_reason: str | None = None

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("monitor health reason must not be empty.")
        if self.session not in ("open", "closed"):
            raise ValueError("monitor health session is invalid.")
        if self.consecutive_errors < 0:
            raise ValueError(
                "monitor health consecutive_errors must not be negative."
            )

    @property
    def alertable(self) -> bool:
        return self.status in ("stale", "erroring")

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "reason": self.reason,
            "session": self.session,
            "alertable": self.alertable,
            "age_hours": (
                round(self.age_hours, 2)
                if self.age_hours is not None
                else None
            ),
            "consecutive_errors": self.consecutive_errors,
            "last_success_at": _iso(self.last_success_at),
            "last_error_at": _iso(self.last_error_at),
            "last_attempt_at": _iso(self.last_attempt_at),
            "last_error": self.last_error,
            "breach_since": _iso(self.breach_since),
            "schedule_reason": self.schedule_reason,
        }


def evaluate_monitor_health(
    *,
    now: datetime,
    state: MonitorState,
    session: str,
    params: HealthParameters | None = None,
    schedule_reason: str | None = None,
) -> MonitorHealth:
    settings = params or HealthParameters()
    moment = _as_utc(now)
    if session not in ("open", "closed"):
        raise ValueError("monitor health session is invalid.")

    age_hours: float | None = None
    if state.last_success_at is not None:
        elapsed = (
            moment - _as_utc(state.last_success_at)
        ).total_seconds()
        age_hours = max(0.0, elapsed) / 3600
    errors = state.consecutive_errors

    if not settings.enabled:
        status: MonitorHealthStatus = "disabled"
        reason = "health checking disabled"
    elif session == "closed":
        status = "closed"
        reason = "market closed"
    elif errors >= settings.after_consecutive_errors:
        status = "erroring"
        reason = f"{errors} consecutive fetch errors"
    elif (
        age_hours is not None
        and age_hours >= settings.stale_after_hours
    ):
        status = "stale"
        reason = f"last success {age_hours:.1f}h ago"
    elif state.last_success_at is None:
        status = "unknown"
        reason = "no successful snapshot yet"
    else:
        status = "ok"
        reason = f"last success {age_hours:.1f}h ago"

    breach_since = state.health_breach_since
    if status in ("stale", "erroring"):
        breach_since = breach_since or moment
    elif status == "ok":
        breach_since = None

    return MonitorHealth(
        status=status,
        reason=reason,
        session=session,
        age_hours=age_hours,
        consecutive_errors=errors,
        last_success_at=state.last_success_at,
        last_error_at=state.last_error_at,
        last_attempt_at=state.last_attempt_at,
        last_error=state.last_error,
        breach_since=breach_since,
        schedule_reason=schedule_reason,
    )


def build_health_alert(
    health: MonitorHealth,
    *,
    now: datetime,
    params: HealthParameters | None = None,
    priority: AlertPriority = "high",
) -> Alert | None:
    settings = params or HealthParameters()
    if not settings.enabled or not health.alertable:
        return None
    breach = health.breach_since or _as_utc(now)
    return Alert(
        fingerprint=(
            f"monitor_health:v1:{health.status}:{_episode(breach)}"
        ),
        severity="high",
        priority=priority,
        title=f"JARVIS monitor {health.status}: {health.reason}",
        body=_health_body(health, breach),
        record_id=None,
        generated_at=_iso(now) or "",
    )


def build_recovery_alert(
    health: MonitorHealth,
    *,
    now: datetime,
    breach_since: datetime,
    params: HealthParameters | None = None,
) -> Alert | None:
    settings = params or HealthParameters()
    if not settings.enabled or not settings.recovery_notice:
        return None
    if health.status != "ok":
        return None
    moment = _as_utc(now)
    started = _as_utc(breach_since)
    duration = max(0.0, (moment - started).total_seconds()) / 3600
    lines = [
        "Monitor health recovered.",
        "",
        f"Status: {health.status}",
        f"Session: {health.session}",
        f"Last success: {_display_time(health.last_success_at)}",
        f"Age: {_display_age(health.age_hours)}",
        f"Consecutive errors: {health.consecutive_errors}",
        f"Outage started: {_display_time(started)}",
        f"Outage duration: {duration:.1f}h",
    ]
    if health.schedule_reason:
        lines.append(f"Schedule: {health.schedule_reason}")
    lines.extend(
        [
            "",
            "Operational notice only. JARVIS never executes trades.",
        ]
    )
    return Alert(
        fingerprint=(
            "monitor_health:v1:recovered:" + _episode(started)
        ),
        severity="low",
        priority="info",
        title="JARVIS monitor recovered",
        body="\n".join(lines),
        record_id=None,
        generated_at=_iso(now) or "",
    )


def _health_body(health: MonitorHealth, breach: datetime) -> str:
    lines = [
        f"Monitor health: {health.status.upper()}",
        f"Reason: {health.reason}",
        "",
        f"Session: {health.session}",
        f"Last success: {_display_time(health.last_success_at)}",
        f"Age: {_display_age(health.age_hours)}",
        f"Consecutive errors: {health.consecutive_errors}",
        f"Last attempt: {_display_time(health.last_attempt_at)}",
        f"Last error: {_safe_error(health.last_error)}",
        f"Breach since: {_display_time(breach)}",
    ]
    if health.schedule_reason:
        lines.append(f"Schedule: {health.schedule_reason}")
    lines.extend(
        [
            "",
            "The monitor cannot confirm a fresh snapshot while this "
            "condition persists.",
            "Operational alert only. JARVIS never executes trades.",
        ]
    )
    return "\n".join(lines)


def _safe_error(value: str | None) -> str:
    if not value:
        return "none"
    text = _SECRET_PATTERN.sub(r"\1=***", value)
    text = " ".join(text.split())
    if len(text) > 240:
        text = text[:237] + "..."
    return text


def _display_age(value: float | None) -> str:
    return "unknown" if value is None else f"{value:.1f}h"


def _display_time(value: datetime | None) -> str:
    return _iso(value) or "never"


def _episode(value: datetime) -> str:
    return _as_utc(value).strftime("%Y%m%dT%H%M%SZ")


__all__ = [
    "HealthParameters",
    "MonitorHealth",
    "MonitorHealthStatus",
    "build_health_alert",
    "build_recovery_alert",
    "evaluate_monitor_health",
]
