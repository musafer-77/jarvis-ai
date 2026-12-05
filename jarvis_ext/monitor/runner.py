"""One-shot monitor run: schedule, snapshot, history, and alerts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Callable

from jarvis_ext.alerts import (
    AlertPolicy,
    AlertReport,
    AlertService,
    AlertStateStore,
    build_sinks,
    default_alert_state_path,
)
from jarvis_ext.history import (
    SnapshotChange,
    SnapshotHistoryRecord,
    SnapshotStore,
    default_history_path,
    detect_changes,
    record_from_snapshot,
)
from jarvis_ext.monitor.config import MonitorConfig
from jarvis_ext.monitor.paths import default_monitor_state_path
from jarvis_ext.monitor.schedule import (
    ScheduleDecision,
    SchedulingPolicy,
)
from jarvis_ext.monitor.state import MonitorStateStore
from jarvis_ext.snapshot.run import build_snapshot
from jarvis_ext.snapshot.types import GoldSnapshot


@dataclass(frozen=True, slots=True)
class MonitorResult:
    snapshot: GoldSnapshot | None
    saved: SnapshotHistoryRecord | None
    previous: SnapshotHistoryRecord | None
    created: bool
    changes: tuple[SnapshotChange, ...]
    alerts: AlertReport | None = None
    decision: ScheduleDecision | None = None
    skipped: bool = False
    credits: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "snapshot": asdict(self.snapshot) if self.snapshot else None,
            "saved": self.saved.to_dict() if self.saved else None,
            "previous": (
                self.previous.to_dict() if self.previous else None
            ),
            "created": self.created,
            "changes": [change.to_dict() for change in self.changes],
            "alerts": self.alerts.to_dict() if self.alerts else None,
            "decision": self.decision.to_dict() if self.decision else None,
            "skipped": self.skipped,
            "credits": self.credits,
        }


class MonitorRunner:
    def __init__(
        self,
        config: MonitorConfig,
        *,
        snapshot_builder: Callable[..., GoldSnapshot] | None = None,
        history_store: SnapshotStore | None = None,
        alert_service: AlertService | None = None,
        state_store: MonitorStateStore | None = None,
        policy: SchedulingPolicy | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._config = config
        self._snapshot_builder = snapshot_builder or build_snapshot
        self._history_store = history_store
        self._alert_service = alert_service
        self._state_store = state_store
        self._policy = policy
        self._now = now or (lambda: datetime.now(timezone.utc))

    def run(
        self,
        *,
        dry_run: bool = False,
        notify: bool = True,
        force: bool = False,
        ignore_budget: bool = False,
        check: bool = False,
    ) -> MonitorResult:
        monitor = self._config.monitor
        now = self._now()
        store = self._history_store or SnapshotStore(default_history_path())
        latest = store.latest(
            symbol=monitor.symbol,
            interval=monitor.interval,
        )
        state_store = self._state_store or MonitorStateStore(
            default_monitor_state_path()
        )
        policy = self._policy or SchedulingPolicy(self._config.schedule)
        decision = policy.evaluate(
            now=now,
            state=state_store.load(),
            latest=latest,
            force=force,
            ignore_budget=ignore_budget,
        )
        if check:
            return MonitorResult(
                snapshot=None,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                decision=decision,
                skipped=not decision.due,
            )
        if not decision.due:
            if not dry_run:
                state_store.record_skip(now, decision.reason)
            return MonitorResult(
                snapshot=None,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                decision=decision,
                skipped=True,
            )

        try:
            snapshot = self._snapshot_builder(
                symbol=monitor.symbol,
                interval=monitor.interval,
                outputsize=monitor.outputsize,
            )
        except Exception as exc:
            if not dry_run:
                state_store.record_error(
                    now,
                    "error",
                    f"{type(exc).__name__}: {exc}",
                )
            raise

        if dry_run:
            return MonitorResult(
                snapshot=snapshot,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                decision=decision,
            )

        previous = latest
        saved, created = store.save(record_from_snapshot(snapshot))
        credits = _estimate_credits(snapshot)
        state_store.record_success(now, decision.reason, credits)
        changes = (
            detect_changes(previous, saved)
            if created and previous is not None
            else ()
        )
        alert_report = None
        if notify:
            service = self._alert_service or self._build_alert_service()
            alert_report = service.process(
                previous,
                saved,
                changes,
                created=created,
            )
        return MonitorResult(
            snapshot=snapshot,
            saved=saved,
            previous=previous,
            created=created,
            changes=changes,
            alerts=alert_report,
            decision=decision,
            credits=credits,
        )

    def _build_alert_service(self) -> AlertService:
        monitor = self._config.monitor
        policy = AlertPolicy(monitor.alert_parameters())
        return AlertService(
            policy,
            AlertStateStore(default_alert_state_path()),
            build_sinks(
                telegram_enabled=self._config.alerts.telegram_enabled
            ),
        )


def _estimate_credits(snapshot: GoldSnapshot) -> int:
    credits = 3
    surprise_context = getattr(snapshot, "surprise_context", None)
    events = (
        getattr(surprise_context, "events", ())
        if surprise_context is not None
        else ()
    )
    if events:
        credits += 1
    return credits


__all__ = ["MonitorResult", "MonitorRunner"]
