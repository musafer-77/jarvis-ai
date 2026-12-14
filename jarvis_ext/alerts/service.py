"""Evaluate and deliver snapshot alerts."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable

from jarvis_ext.alerts.policy import AlertPolicy
from jarvis_ext.alerts.render import render_alert_body, render_alert_title
from jarvis_ext.alerts.sinks import AlertSink
from jarvis_ext.alerts.state import AlertCondition, AlertStateStore
from jarvis_ext.alerts.types import (
    PRIORITY_RANK,
    Alert,
    AlertError,
    AlertPriority,
    AlertReport,
    DeliveryResult,
    next_priority,
)
from jarvis_ext.history.types import SnapshotChange, SnapshotHistoryRecord


class AlertService:
    def __init__(
        self,
        policy: AlertPolicy,
        state: AlertStateStore,
        sinks: tuple[AlertSink, ...],
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._policy = policy
        self._state = state
        self._sinks = {sink.name: sink for sink in sinks}
        self._now = now or (lambda: datetime.now(timezone.utc))

    @property
    def sink_names(self) -> tuple[str, ...]:
        return tuple(self._sinks)

    def process(
        self,
        previous: SnapshotHistoryRecord | None,
        current: SnapshotHistoryRecord,
        changes: tuple[SnapshotChange, ...],
        *,
        created: bool,
    ) -> AlertReport:
        self._state.ensure_schema()
        retried = self.retry_pending()
        alert = self._policy.evaluate(
            previous,
            current,
            changes,
            created=created,
        )
        if alert is None:
            return AlertReport(alert=None, retried=retried)
        return self._dispatch(
            alert,
            retried=retried,
            rerender=lambda priority: self._with_priority(
                alert,
                current,
                changes,
                priority,
            ),
            allow_escalation=True,
        )

    def send_system_alert(
        self,
        alert: Alert,
        *,
        allow_escalation: bool = True,
    ) -> AlertReport:
        self._state.ensure_schema()
        retried = self.retry_pending()
        return self._dispatch(
            alert,
            retried=retried,
            rerender=lambda priority: replace(
                alert,
                priority=priority,
            ),
            allow_escalation=allow_escalation,
        )

    def _dispatch(
        self,
        alert: Alert,
        *,
        retried: tuple[DeliveryResult, ...],
        rerender: Callable[[AlertPriority], Alert],
        allow_escalation: bool,
    ) -> AlertReport:
        now = self._now()
        condition = self._state.condition(alert.fingerprint)
        priority = self._effective_priority(alert.priority, condition)
        alert = rerender(priority)
        last_sent_at = self._state.last_sent_at(
            alert.fingerprint,
            priority,
        )
        if self._policy.is_cooling_down(last_sent_at, now, priority):
            suppressed_count = (
                condition.suppressed_count if condition else 0
            ) + 1
            if allow_escalation and self._should_escalate(
                condition,
                suppressed_count,
                now,
                priority,
                last_sent_at,
            ):
                escalated = next_priority(priority)
                alert = rerender(escalated)
                self._state.record_escalated(alert, escalated, now)
                deliveries = self._deliver(alert, now)
                if any(item.ok for item in deliveries):
                    self._state.record_sent(alert, escalated, now)
                return AlertReport(
                    alert=alert,
                    deliveries=deliveries,
                    retried=retried,
                )
            self._state.record_suppression(
                alert,
                priority,
                now,
                suppressed_count,
            )
            return AlertReport(
                alert=None,
                retried=retried,
                suppressed="cooldown",
                suppressed_priority=priority,
            )

        deliveries = self._deliver(alert, now)
        if any(item.ok for item in deliveries):
            self._state.record_sent(alert, priority, now)
        return AlertReport(
            alert=alert,
            deliveries=deliveries,
            retried=retried,
        )

    def _effective_priority(
        self,
        base: AlertPriority,
        condition: AlertCondition | None,
    ) -> AlertPriority:
        if condition is None:
            return base
        if PRIORITY_RANK[condition.last_priority] <= PRIORITY_RANK[base]:
            return base
        if condition.last_escalated_at is None:
            return base
        if (
            condition.last_sent_at is not None
            and condition.last_sent_at >= condition.last_escalated_at
        ):
            return base
        return condition.last_priority

    def _should_escalate(
        self,
        condition: AlertCondition | None,
        suppressed_count: int,
        now: datetime,
        priority: AlertPriority,
        last_sent_at: datetime | None,
    ) -> bool:
        params = self._policy.params
        if priority == "critical":
            return False
        if suppressed_count < params.escalate_after_suppressions:
            return False
        references: list[datetime] = []
        if condition is not None:
            if condition.last_escalated_at is not None:
                references.append(condition.last_escalated_at)
            if condition.last_sent_at is not None:
                references.append(condition.last_sent_at)
        if last_sent_at is not None:
            references.append(last_sent_at)
        if not references:
            return True
        elapsed = (now - max(references)).total_seconds()
        return elapsed >= params.escalation_floor_minutes * 60

    def _with_priority(
        self,
        alert: Alert,
        current: SnapshotHistoryRecord,
        changes: tuple[SnapshotChange, ...],
        priority: AlertPriority,
    ) -> Alert:
        return replace(
            alert,
            priority=priority,
            title=render_alert_title(
                current,
                severity=alert.severity,
                priority=priority,
            ),
            body=render_alert_body(
                current,
                changes,
                severity=alert.severity,
                priority=priority,
            ),
        )

    def retry_pending(self) -> tuple[DeliveryResult, ...]:
        results: list[DeliveryResult] = []
        for pending in self._state.pending():
            sink = self._sinks.get(pending.sink)
            if sink is None:
                continue
            if self._state.is_sent(
                pending.alert.fingerprint,
                sink.name,
                pending.alert.priority,
            ):
                continue
            if not self._sink_accepts(sink.name, pending.alert.priority):
                continue
            now = self._now()
            try:
                sink.send(pending.alert)
            except Exception as exc:
                error = _error_text(exc)
                self._state.mark_failed(
                    pending.alert,
                    sink.name,
                    now,
                    error,
                )
                results.append(
                    DeliveryResult(
                        sink=sink.name,
                        ok=False,
                        error=error,
                    )
                )
            else:
                self._state.mark_sent(pending.alert, sink.name, now)
                self._state.record_sent(
                    pending.alert,
                    pending.alert.priority,
                    now,
                )
                results.append(
                    DeliveryResult(sink=sink.name, ok=True)
                )
        return tuple(results)

    def _sink_accepts(
        self,
        sink_name: str,
        priority: AlertPriority,
    ) -> bool:
        minimum = {
            "log": self._policy.params.log_min_priority,
            "telegram": self._policy.params.telegram_min_priority,
        }.get(sink_name)
        if minimum is None:
            return True
        return PRIORITY_RANK[priority] >= PRIORITY_RANK[minimum]

    def _deliver(
        self,
        alert: Alert,
        now: datetime,
    ) -> tuple[DeliveryResult, ...]:
        results: list[DeliveryResult] = []
        for sink in self._sinks.values():
            if self._state.is_sent(
                alert.fingerprint,
                sink.name,
                alert.priority,
            ):
                continue
            if not self._sink_accepts(sink.name, alert.priority):
                continue
            try:
                sink.send(alert)
            except Exception as exc:
                error = _error_text(exc)
                self._state.mark_failed(alert, sink.name, now, error)
                results.append(
                    DeliveryResult(
                        sink=sink.name,
                        ok=False,
                        error=error,
                    )
                )
            else:
                self._state.mark_sent(alert, sink.name, now)
                results.append(
                    DeliveryResult(sink=sink.name, ok=True)
                )
        return tuple(results)


def _error_text(exc: Exception) -> str:
    if isinstance(exc, AlertError):
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


__all__ = ["AlertService"]
