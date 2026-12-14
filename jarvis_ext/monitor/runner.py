"""One-shot monitor run: schedule, snapshot, history, and alerts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from typing import Callable

from jarvis_ext.alerts import (
    AlertError,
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
from jarvis_ext.monitor.errors import MonitorError
from jarvis_ext.monitor.health import (
    HealthParameters,
    MonitorHealth,
    build_health_alert,
    build_recovery_alert,
    evaluate_monitor_health,
)
from jarvis_ext.monitor.paths import default_monitor_state_path
from jarvis_ext.monitor.schedule import (
    ScheduleDecision,
    SchedulingPolicy,
)
from jarvis_ext.monitor.state import MonitorState, MonitorStateStore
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
    health_alert: AlertReport | None = None
    health: MonitorHealth | None = None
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
            "health_alert": (
                self.health_alert.to_dict() if self.health_alert else None
            ),
            "health": self.health.to_dict() if self.health else None,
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
        state = state_store.load()
        policy = self._policy or SchedulingPolicy(self._config.schedule)
        decision = policy.evaluate(
            now=now,
            state=state,
            latest=latest,
            force=force,
            ignore_budget=ignore_budget,
        )
        health = self._evaluate_health(
            now,
            state,
            decision,
        )
        if check:
            return MonitorResult(
                snapshot=None,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                health=health,
                decision=decision,
                skipped=not decision.due,
            )
        if not decision.due:
            health_alert = None
            if not dry_run:
                state_store.record_skip(
                    now,
                    decision.reason,
                    health_breach_since=health.breach_since,
                )
                if notify and health.alertable:
                    health_alert = self._send_health_alert(
                        health,
                        now,
                    )
            return MonitorResult(
                snapshot=None,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                health_alert=health_alert,
                health=health,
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
            error_text = f"{type(exc).__name__}: {exc}"
            health = evaluate_monitor_health(
                now=now,
                state=replace(
                    state,
                    consecutive_errors=state.consecutive_errors + 1,
                    last_error_at=now,
                    last_attempt_at=now,
                    last_error=error_text,
                ),
                session=decision.session,
                params=self._health_params(),
                schedule_reason=decision.reason,
            )
            if not dry_run:
                try:
                    state_store.record_error(
                        now,
                        "error",
                        error_text,
                        health_breach_since=health.breach_since,
                    )
                except MonitorError:
                    pass
                if notify and health.alertable:
                    try:
                        self._send_health_alert(health, now)
                    except (AlertError, ValueError):
                        pass
            raise

        if dry_run:
            health = evaluate_monitor_health(
                now=now,
                state=replace(
                    state,
                    last_attempt_at=now,
                    last_success_at=now,
                    consecutive_errors=0,
                    health_breach_since=None,
                ),
                session=decision.session,
                params=self._health_params(),
                schedule_reason=decision.reason,
            )
            return MonitorResult(
                snapshot=snapshot,
                saved=None,
                previous=latest,
                created=False,
                changes=(),
                health=health,
                decision=decision,
            )

        previous = latest
        saved, created = store.save(record_from_snapshot(snapshot))
        credits = policy.params.credits_per_run
        state_after = state_store.record_success(
            now,
            decision.reason,
            credits,
        )
        health = self._evaluate_health(now, state_after, decision)
        changes = (
            detect_changes(previous, saved)
            if created and previous is not None
            else ()
        )
        alert_report = None
        health_alert = None
        if notify:
            service = self._alert_service or self._build_alert_service()
            if state.health_breach_since is not None:
                recovery = build_recovery_alert(
                    health,
                    now=now,
                    breach_since=state.health_breach_since,
                    params=self._health_params(),
                )
                if recovery is not None:
                    health_alert = service.send_system_alert(
                        recovery,
                        allow_escalation=False,
                    )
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
            health_alert=health_alert,
            health=health,
            decision=decision,
            credits=credits,
        )

    def _health_params(self) -> HealthParameters:
        return self._config.health.health_parameters()

    def _evaluate_health(
        self,
        now: datetime,
        state: MonitorState,
        decision: ScheduleDecision,
    ) -> MonitorHealth:
        return evaluate_monitor_health(
            now=now,
            state=state,
            session=decision.session,
            params=self._health_params(),
            schedule_reason=decision.reason,
        )

    def _send_health_alert(
        self,
        health: MonitorHealth,
        now: datetime,
    ) -> AlertReport | None:
        alert = build_health_alert(
            health,
            now=now,
            params=self._health_params(),
        )
        if alert is None:
            return None
        service = self._alert_service or self._build_alert_service()
        return service.send_system_alert(alert)

    def _build_alert_service(self) -> AlertService:
        policy = AlertPolicy(self._config.alerts.alert_parameters())
        return AlertService(
            policy,
            AlertStateStore(default_alert_state_path()),
            build_sinks(
                telegram_enabled=self._config.alerts.telegram_enabled
            ),
        )


__all__ = ["MonitorResult", "MonitorRunner"]
