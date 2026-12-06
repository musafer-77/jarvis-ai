"""Deterministic alert selection rules."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from jarvis_ext.alerts.render import render_alert_body, render_alert_title
from jarvis_ext.alerts.types import (
    PRIORITY_RANK,
    SEVERITY_RANK,
    Alert,
    AlertPriority,
    AlertSeverity,
    priority_for_severity,
)
from jarvis_ext.history.types import SnapshotChange, SnapshotHistoryRecord


@dataclass(frozen=True, slots=True)
class AlertParameters:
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
        if self.min_severity not in SEVERITY_RANK:
            raise ValueError("alert min_severity is invalid.")
        if self.log_min_priority not in PRIORITY_RANK:
            raise ValueError("alert log_min_priority is invalid.")
        if self.telegram_min_priority not in PRIORITY_RANK:
            raise ValueError("alert telegram_min_priority is invalid.")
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
                    f"alert {name} must be between 0 and 10080."
                )
        if (
            isinstance(self.escalation_floor_minutes, bool)
            or not isinstance(self.escalation_floor_minutes, int)
            or not 1 <= self.escalation_floor_minutes <= 7 * 24 * 60
        ):
            raise ValueError(
                "alert escalation_floor_minutes must be between 1 and 10080."
            )
        if (
            isinstance(self.escalate_after_suppressions, bool)
            or not isinstance(self.escalate_after_suppressions, int)
            or not 1 <= self.escalate_after_suppressions <= 100
        ):
            raise ValueError(
                "alert escalate_after_suppressions must be between 1 and 100."
            )
        if not isinstance(self.notify_on_first_run, bool):
            raise ValueError("alert notify_on_first_run must be a boolean.")


class AlertPolicy:
    def __init__(self, params: AlertParameters | None = None) -> None:
        self.params = params or AlertParameters()

    def evaluate(
        self,
        previous: SnapshotHistoryRecord | None,
        current: SnapshotHistoryRecord,
        changes: tuple[SnapshotChange, ...],
        *,
        created: bool,
    ) -> Alert | None:
        if not created:
            return None

        if previous is None:
            if not self.params.notify_on_first_run:
                return None
            severity: AlertSeverity = "high"
            return self._build_alert(
                current,
                (),
                severity,
                priority="high",
            )

        qualifying = tuple(
            change
            for change in changes
            if SEVERITY_RANK[change.severity]
            >= SEVERITY_RANK[self.params.min_severity]
        )
        if not qualifying:
            return None
        severity = max(
            qualifying,
            key=lambda change: SEVERITY_RANK[change.severity],
        ).severity
        priority = _priority_for(severity, current)
        return self._build_alert(
            current,
            qualifying,
            severity,
            priority=priority,
        )

    def cooldown_minutes_for(self, priority: AlertPriority) -> int:
        return {
            "critical": self.params.critical_cooldown_minutes,
            "high": self.params.high_cooldown_minutes,
            "normal": self.params.normal_cooldown_minutes,
            "info": self.params.info_cooldown_minutes,
        }[priority]

    def is_cooling_down(
        self,
        last_sent_at: datetime | None,
        now: datetime,
        priority: AlertPriority = "high",
    ) -> bool:
        cooldown = self.cooldown_minutes_for(priority)
        if last_sent_at is None or cooldown <= 0:
            return False
        elapsed = (now - last_sent_at).total_seconds()
        return elapsed < cooldown * 60

    def _build_alert(
        self,
        current: SnapshotHistoryRecord,
        changes: tuple[SnapshotChange, ...],
        severity: AlertSeverity,
        *,
        priority: AlertPriority,
    ) -> Alert:
        return Alert(
            fingerprint=_fingerprint(current, changes),
            severity=severity,
            priority=priority,
            title=render_alert_title(
                current,
                severity=severity,
                priority=priority,
            ),
            body=render_alert_body(
                current,
                changes,
                severity=severity,
                priority=priority,
            ),
            record_id=current.id,
            generated_at=current.generated_at,
            changes=changes,
        )


def _priority_for(
    severity: AlertSeverity,
    current: SnapshotHistoryRecord,
) -> AlertPriority:
    if severity == "high" and (
        current.event_blackout
        or current.event_risk_level == "imminent"
    ):
        return "critical"
    return priority_for_severity(severity)


def _fingerprint(
    record: SnapshotHistoryRecord,
    changes: tuple[SnapshotChange, ...],
) -> str:
    payload: list[object] = [
        [change.field, change.previous, change.current]
        for change in changes
    ]
    if not payload:
        payload = ["baseline", record.event_blackout, record.bias]
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


__all__ = ["AlertParameters", "AlertPolicy"]
