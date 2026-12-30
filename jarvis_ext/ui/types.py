"""Read-only dashboard types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from jarvis_ext.alerts.state import AlertCondition
from jarvis_ext.analogs.types import AnalogReport
from jarvis_ext.cme.types import CmeContext
from jarvis_ext.companion.approvals import CompanionStatus
from jarvis_ext.cot.types import CotContext
from jarvis_ext.evidence.types import EvidenceManifest
from jarvis_ext.explanations.types import ExplanationRecord
from jarvis_ext.forecast.types import Scorecard
from jarvis_ext.history.types import (
    SnapshotChange,
    SnapshotHistoryRecord,
    SnapshotOutcome,
)
from jarvis_ext.intel.fed.types import FedMarketPath
from jarvis_ext.intel.types import (
    CbReserves,
    CrossCurrencyGold,
    GoldDriver,
)
from jarvis_ext.monitor.config import MonitorConfig
from jarvis_ext.monitor.health import MonitorHealth
from jarvis_ext.monitor.schedule import ScheduleDecision
from jarvis_ext.monitor.state import MonitorState
from jarvis_ext.ohlc.types import OhlcContext
from jarvis_ext.review.diagnostics import DecisionDiagnosticsReport
from jarvis_ext.review.types import OutcomeAnalytics, OutcomeStats
from jarvis_ext.signals.types import ConvergenceReport
from jarvis_ext.specialists.types import MasterSynthesis


class DashboardError(RuntimeError):
    """Raised when dashboard data cannot be assembled."""


@dataclass(frozen=True, slots=True)
class AlertOverview:
    conditions: tuple[AlertCondition, ...] = ()
    condition_count: int = 0
    pending_count: int = 0
    last_sent_at: str | None = None
    telegram_enabled: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "conditions": [
                {
                    "fingerprint": condition.fingerprint,
                    "first_seen_at": condition.first_seen_at.isoformat(),
                    "last_seen_at": condition.last_seen_at.isoformat(),
                    "last_sent_at": (
                        condition.last_sent_at.isoformat()
                        if condition.last_sent_at
                        else None
                    ),
                    "last_priority": condition.last_priority,
                    "suppressed_count": condition.suppressed_count,
                    "last_escalated_at": (
                        condition.last_escalated_at.isoformat()
                        if condition.last_escalated_at
                        else None
                    ),
                    "severity": condition.severity,
                    "record_id": condition.record_id,
                }
                for condition in self.conditions
            ],
            "condition_count": self.condition_count,
            "pending_count": self.pending_count,
            "last_sent_at": self.last_sent_at,
            "telegram_enabled": self.telegram_enabled,
        }


@dataclass(frozen=True, slots=True)
class TaskHealth:
    name: str
    last_run_at: str | None = None
    last_result: int | None = None
    next_run_at: str | None = None
    missed_runs: int | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return (
            self.error is None
            and self.last_result is not None
            and self.last_result == 0
        )

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["ok"] = self.ok
        return data


@dataclass(frozen=True, slots=True)
class ActivityEntry:
    at: str
    command: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class DashboardData:
    generated_at: str
    config: MonitorConfig
    history_count: int
    records: tuple[SnapshotHistoryRecord, ...]
    latest_payload: dict[str, Any] | None
    changes: tuple[SnapshotChange, ...]
    outcomes: tuple[SnapshotOutcome, ...]
    outcome_summary: dict[int, OutcomeStats]
    alerts: AlertOverview
    monitor_state: MonitorState
    decision: ScheduleDecision
    monitor_health: MonitorHealth | None = None
    outcome_analytics: tuple[OutcomeAnalytics, ...] = ()
    diagnostics: DecisionDiagnosticsReport | None = None
    synthesis: MasterSynthesis | None = None
    evidence_manifest: EvidenceManifest | None = None
    analog_report: AnalogReport | None = None
    cot_context: CotContext | None = None
    cb_reserves: CbReserves | None = None
    cross_currency: tuple[CrossCurrencyGold, ...] = ()
    drivers: tuple[GoldDriver, ...] = ()
    fed_market_path: FedMarketPath | None = None
    ohlc: OhlcContext | None = None
    cme: CmeContext | None = None
    master_explanation: ExplanationRecord | None = None
    master_explanation_fresh: bool = False
    forecast_scorecard: Scorecard | None = None
    convergence: ConvergenceReport | None = None
    companion: CompanionStatus | None = None
    tasks: tuple[TaskHealth, ...] = ()
    activity: tuple[ActivityEntry, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def latest(self) -> SnapshotHistoryRecord | None:
        return self.records[0] if self.records else None

    def to_dict(self) -> dict[str, object]:
        return {
            "generated_at": self.generated_at,
            "config": self.config.to_dict(),
            "history": {
                "count": self.history_count,
                "records": [
                    record.to_dict() for record in self.records
                ],
                "latest": self.latest.to_dict() if self.latest else None,
            },
            "latest_payload": self.latest_payload,
            "changes": [change.to_dict() for change in self.changes],
            "outcomes": {
                "summary": [
                    {"horizon_days": horizon, **stats.to_dict()}
                    for horizon, stats in sorted(
                        self.outcome_summary.items()
                    )
                ],
                "recent": [
                    outcome.to_dict() for outcome in self.outcomes
                ],
                "analytics": [
                    item.to_dict() for item in self.outcome_analytics
                ],
            },
            "diagnostics": (
                self.diagnostics.to_dict()
                if self.diagnostics is not None
                else None
            ),
            "synthesis": (
                self.synthesis.to_dict() if self.synthesis is not None else None
            ),
            "evidence": (
                self.evidence_manifest.to_dict()
                if self.evidence_manifest is not None
                else None
            ),
            "historical_analogs": (
                self.analog_report.to_dict()
                if self.analog_report is not None
                else None
            ),
            "cot_context": (
                self.cot_context.to_dict()
                if self.cot_context is not None
                else None
            ),
            "cb_reserves": (
                self.cb_reserves.to_dict()
                if self.cb_reserves is not None
                else None
            ),
            "cross_currency": [
                entry.to_dict() for entry in self.cross_currency
            ],
            "drivers": [
                driver.to_dict() for driver in self.drivers
            ],
            "fed_market_path": (
                self.fed_market_path.to_dict()
                if self.fed_market_path is not None
                else None
            ),
            "ohlc": (
                self.ohlc.to_dict()
                if self.ohlc is not None
                else None
            ),
            "cme": (
                self.cme.to_dict()
                if self.cme is not None
                else None
            ),
            "master_explanation": (
                {
                    **self.master_explanation.to_dict(),
                    "fresh": self.master_explanation_fresh,
                }
                if self.master_explanation is not None
                else None
            ),
            "forecast_scorecard": (
                self.forecast_scorecard.to_dict()
                if self.forecast_scorecard is not None
                else None
            ),
            "convergence": (
                self.convergence.to_dict()
                if self.convergence is not None
                else None
            ),
            "companion": (
                self.companion.to_dict()
                if self.companion is not None
                else None
            ),
            "alerts": self.alerts.to_dict(),
            "monitor": {
                "state": self.monitor_state.to_dict(),
                "decision": self.decision.to_dict(),
                "health": (
                    self.monitor_health.to_dict()
                    if self.monitor_health is not None
                    else None
                ),
            },
            "tasks": [task.to_dict() for task in self.tasks],
            "activity": [entry.to_dict() for entry in self.activity],
            "warnings": list(self.warnings),
        }


__all__ = [
    "ActivityEntry",
    "AlertOverview",
    "DashboardData",
    "DashboardError",
    "TaskHealth",
]
