"""Evaluate and deliver snapshot alerts."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from jarvis_ext.alerts.policy import AlertPolicy
from jarvis_ext.alerts.sinks import AlertSink
from jarvis_ext.alerts.state import AlertStateStore
from jarvis_ext.alerts.types import (
    Alert,
    AlertError,
    AlertReport,
    DeliveryResult,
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
        retried = self.retry_pending()
        alert = self._policy.evaluate(
            previous,
            current,
            changes,
            created=created,
        )
        if alert is None:
            return AlertReport(alert=None, retried=retried)

        now = self._now()
        last_sent_at = self._state.last_sent_at(alert.fingerprint)
        if self._policy.is_cooling_down(last_sent_at, now):
            return AlertReport(
                alert=None,
                retried=retried,
                suppressed="cooldown",
            )

        deliveries = self._deliver(alert, now)
        return AlertReport(
            alert=alert,
            deliveries=deliveries,
            retried=retried,
        )

    def retry_pending(self) -> tuple[DeliveryResult, ...]:
        results: list[DeliveryResult] = []
        for pending in self._state.pending():
            sink = self._sinks.get(pending.sink)
            if sink is None:
                continue
            if self._state.is_sent(pending.alert.fingerprint, sink.name):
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
                results.append(
                    DeliveryResult(sink=sink.name, ok=True)
                )
        return tuple(results)

    def _deliver(
        self,
        alert: Alert,
        now: datetime,
    ) -> tuple[DeliveryResult, ...]:
        results: list[DeliveryResult] = []
        for sink in self._sinks.values():
            if self._state.is_sent(alert.fingerprint, sink.name):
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
