"""Snapshot history records and change types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

DEFAULT_RETENTION = 500
ChangeSeverity = Literal["low", "medium", "high"]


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

    def to_dict(self, *, include_payload: bool = False) -> dict[str, object]:
        data = asdict(self)
        if not include_payload:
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


__all__ = [
    "ChangeSeverity",
    "DEFAULT_RETENTION",
    "HistoryError",
    "HistoryParameters",
    "SnapshotChange",
    "SnapshotHistoryRecord",
]
