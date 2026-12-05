"""One-shot monitor run: snapshot, history, and alerts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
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
from jarvis_ext.snapshot.run import build_snapshot
from jarvis_ext.snapshot.types import GoldSnapshot


@dataclass(frozen=True, slots=True)
class MonitorResult:
    snapshot: GoldSnapshot
    saved: SnapshotHistoryRecord | None
    previous: SnapshotHistoryRecord | None
    created: bool
    changes: tuple[SnapshotChange, ...]
    alerts: AlertReport | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "snapshot": asdict(self.snapshot),
            "saved": self.saved.to_dict() if self.saved else None,
            "previous": (
                self.previous.to_dict() if self.previous else None
            ),
            "created": self.created,
            "changes": [change.to_dict() for change in self.changes],
            "alerts": self.alerts.to_dict() if self.alerts else None,
        }


class MonitorRunner:
    def __init__(
        self,
        config: MonitorConfig,
        *,
        snapshot_builder: Callable[..., GoldSnapshot] | None = None,
        history_store: SnapshotStore | None = None,
        alert_service: AlertService | None = None,
    ) -> None:
        self._config = config
        self._snapshot_builder = snapshot_builder or build_snapshot
        self._history_store = history_store
        self._alert_service = alert_service

    def run(
        self,
        *,
        dry_run: bool = False,
        notify: bool = True,
    ) -> MonitorResult:
        monitor = self._config.monitor
        snapshot = self._snapshot_builder(
            symbol=monitor.symbol,
            interval=monitor.interval,
            outputsize=monitor.outputsize,
        )
        if dry_run:
            return MonitorResult(
                snapshot=snapshot,
                saved=None,
                previous=None,
                created=False,
                changes=(),
            )

        store = self._history_store or SnapshotStore(default_history_path())
        previous = store.latest(
            symbol=snapshot.symbol,
            interval=snapshot.interval,
        )
        saved, created = store.save(record_from_snapshot(snapshot))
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


__all__ = ["MonitorResult", "MonitorRunner"]
