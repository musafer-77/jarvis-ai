"""Snapshot history records and change types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

DEFAULT_RETENTION = 500
ChangeSeverity = Literal["low", "medium", "high"]
OutcomeStatus = Literal["complete", "pending", "unavailable"]


class HistoryError(RuntimeError):
    """Raised when snapshot history cannot be read or written."""


@dataclass(frozen=True, slots=True)
class HistoryParameters:
    retention: int = DEFAULT_RETENTION

    def __post_init__(self) -> None:
        if (
            isinstance(self.retention, bool)
            or not isinstance(self.retention, int)
            or not 1 <= self.retention <= 10_000
        ):
            raise ValueError("history retention must be between 1 and 10000.")


@dataclass(frozen=True, slots=True)
class SnapshotHistoryRecord:
    id: int | None
    recorded_at: str
    generated_at: str
    rules_version: str
    symbol: str
    interval: str
    bias: str
    confidence: str
    regime: str
    close: float
    change_pct: float | None
    event_risk_level: str | None
    event_blackout: bool
    missing_count: int
    warning_count: int
    surprise_events: int
    reaction_events: int
    payload_sha256: str
    payload_json: str

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data.pop("payload_json", None)
        return data


@dataclass(frozen=True, slots=True)
class SnapshotChange:
    field: str
    previous: object
    current: object
    severity: ChangeSeverity
    detail: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SnapshotComparison:
    base: SnapshotHistoryRecord
    current: SnapshotHistoryRecord
    changes: tuple[SnapshotChange, ...]
    close_delta: float
    close_change_pct: float | None

    def to_dict(self) -> dict[str, object]:
        return {
            "base": self.base.to_dict(),
            "current": self.current.to_dict(),
            "changes": [change.to_dict() for change in self.changes],
            "close_delta": self.close_delta,
            "close_change_pct": self.close_change_pct,
        }


@dataclass(frozen=True, slots=True)
class SnapshotOutcome:
    id: int | None
    snapshot_id: int
    payload_sha256: str
    symbol: str
    interval: str
    generated_at: str
    baseline_date: str | None
    horizon_days: int
    status: OutcomeStatus
    target_date: str | None
    baseline_close: float
    target_close: float | None
    return_pct: float | None
    bias: str
    confidence: str
    regime: str
    event_risk_level: str | None
    source: str | None
    error: str | None
    computed_at: str

    @property
    def directional_correct(self) -> bool | None:
        if self.status != "complete" or self.return_pct is None:
            return None
        if self.bias == "buy_bias":
            return self.return_pct > 0
        if self.bias == "sell_bias":
            return self.return_pct < 0
        return None

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["directional_correct"] = self.directional_correct
        return data


__all__ = [
    "ChangeSeverity",
    "DEFAULT_RETENTION",
    "HistoryError",
    "HistoryParameters",
    "OutcomeStatus",
    "SnapshotChange",
    "SnapshotComparison",
    "SnapshotHistoryRecord",
    "SnapshotOutcome",
]
