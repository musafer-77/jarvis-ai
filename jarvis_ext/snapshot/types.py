"""Deterministic Gold Snapshot types and parameters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from jarvis_ext.ta.types import DataQuality, TechnicalAnalysis

Bias = Literal["buy_bias", "sell_bias", "wait", "no_clear_direction"]
Confidence = Literal["low", "medium", "high"]
EvidenceStance = Literal["bullish", "bearish", "neutral", "unavailable"]

BIAS_LABELS: dict[Bias, str] = {
    "buy_bias": "BUY BIAS",
    "sell_bias": "SELL BIAS",
    "wait": "WAIT",
    "no_clear_direction": "NO CLEAR DIRECTION",
}

DISCLAIMER = (
    "Analysis only. This is not investment advice, a forecast, or a trade "
    "instruction; JARVIS never executes trades."
)

LIMITATIONS: tuple[str, ...] = (
    "Daily timeframe only; multi-timeframe context is deferred.",
    "News, economic calendar, FedWatch and geopolitics are not assessed in v0.",
    "Alerts, history/outcome tracking and execution are not implemented in v0.",
    "Bias rules are deterministic v0 heuristics, not validated science.",
    "Confidence reflects evidence and data quality, not a probability of profit.",
)


class SnapshotError(RuntimeError):
    """A deterministic Gold Snapshot error."""


@dataclass(frozen=True, slots=True)
class SnapshotParameters:
    dxy_move_pct: float = 0.20
    yield_move_bps: float = 4.0
    gold_move_pct: float = 0.05
    min_technical_confirmations: int = 2
    rules_version: str = "gold_snapshot_v1"

    def __post_init__(self) -> None:
        for name in ("dxy_move_pct", "yield_move_bps", "gold_move_pct"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a positive number.")
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number.")
        if (
            isinstance(self.min_technical_confirmations, bool)
            or not isinstance(self.min_technical_confirmations, int)
            or not 2 <= self.min_technical_confirmations <= 3
        ):
            raise ValueError(
                "min_technical_confirmations must be an integer from 2 to 3."
            )
        if not isinstance(self.rules_version, str) or not self.rules_version.strip():
            raise ValueError("rules_version must be a non-empty string.")


@dataclass(frozen=True, slots=True)
class MacroReading:
    key: str
    price: float
    change: float | None = None
    percent_change: float | None = None
    change_bps: float | None = None
    previous_close: float | None = None
    source: str | None = None
    fetched_at: str | None = None
    as_of: str | None = None
    instrument: str | None = None
    unit: str | None = None
    tenor: str | None = None


@dataclass(frozen=True, slots=True)
class Evidence:
    factor: str
    stance: EvidenceStance
    detail: str


@dataclass(frozen=True, slots=True)
class SnapshotQuality:
    gold: DataQuality
    macro_complete: bool
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Explanation:
    happened: str
    why: str
    matters: str
    supports: tuple[str, ...]
    contradicts: tuple[str, ...]
    could_change: tuple[str, ...]
    watch_next: tuple[str, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GoldSnapshot:
    symbol: str
    interval: str
    generated_at: str
    bias: Bias
    confidence: Confidence
    confidence_reasons: tuple[str, ...]
    decision_reason: str
    technical: TechnicalAnalysis
    macro: tuple[MacroReading, ...]
    evidence: tuple[Evidence, ...]
    contradictions: tuple[str, ...]
    missing: tuple[str, ...]
    quality: SnapshotQuality
    sources: tuple[str, ...]
    explanation: Explanation
    rules_version: str
    disclaimer: str = DISCLAIMER


__all__ = [
    "BIAS_LABELS",
    "Bias",
    "Confidence",
    "DISCLAIMER",
    "Evidence",
    "EvidenceStance",
    "Explanation",
    "GoldSnapshot",
    "LIMITATIONS",
    "MacroReading",
    "SnapshotError",
    "SnapshotParameters",
    "SnapshotQuality",
]
