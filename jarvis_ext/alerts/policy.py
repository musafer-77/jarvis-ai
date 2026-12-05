"""Deterministic alert selection rules."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from jarvis_ext.alerts.render import render_alert_body, render_alert_title
from jarvis_ext.alerts.types import (
    SEVERITY_RANK,
    Alert,
    AlertSeverity,
)
from jarvis_ext.history.types import SnapshotChange, SnapshotHistoryRecord


@dataclass(frozen=True, slots=True)
class AlertParameters:
    min_severity: AlertSeverity = "high"
    cooldown_minutes: int = 360
    notify_on_first_run: bool = False

    def __post_init__(self) -> None:
        if self.min_severity not in SEVERITY_RANK:
            raise ValueError("alert min_severity is invalid.")
        if (
            isinstance(self.cooldown_minutes, bool)
            or not isinstance(self.cooldown_minutes, int)
            or not 0 <= self.cooldown_minutes <= 7 * 24 * 60
        ):
            raise ValueError(
                "alert cooldown_minutes must be between 0 and 10080."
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
            if not current.event_blackout:
                return None
            severity: AlertSeverity = "high"
            return self._build_alert(current, (), severity)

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
        return self._build_alert(current, qualifying, severity)

    def is_cooling_down(
        self,
        last_sent_at: datetime | None,
        now: datetime,
    ) -> bool:
        if last_sent_at is None or self.params.cooldown_minutes <= 0:
            return False
        elapsed = (now - last_sent_at).total_seconds()
        return elapsed < self.params.cooldown_minutes * 60

    def _build_alert(
        self,
        current: SnapshotHistoryRecord,
        changes: tuple[SnapshotChange, ...],
        severity: AlertSeverity,
    ) -> Alert:
        return Alert(
            fingerprint=_fingerprint(current, changes),
            severity=severity,
            title=render_alert_title(current, severity=severity),
            body=render_alert_body(current, changes, severity=severity),
            record_id=current.id,
            generated_at=current.generated_at,
            changes=changes,
        )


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
