"""Deterministic Gold Snapshot types and parameters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.news import NewsItem
from jarvis_ext.data.releases import ReleaseEvent
from jarvis_ext.ta.types import DataQuality, TechnicalAnalysis

Bias = Literal["buy_bias", "sell_bias", "wait", "no_clear_direction"]
Confidence = Literal["low", "medium", "high"]
EvidenceStance = Literal["bullish", "bearish", "neutral", "unavailable"]
EventRiskLevel = Literal["low", "elevated", "imminent", "unknown"]
TimeframeRole = Literal["weekly", "four_hour"]
TimeframeAlignment = Literal["confirms", "opposes", "neutral", "unavailable"]
SurpriseDirection = Literal["above", "below", "in_line", "unknown"]
NewsCategory = Literal[
    "gold",
    "monetary_policy",
    "inflation",
    "labor",
    "growth",
    "dollar",
    "yields",
    "geopolitics",
]
NEWS_CATEGORIES: tuple[NewsCategory, ...] = (
    "gold",
    "monetary_policy",
    "inflation",
    "labor",
    "growth",
    "dollar",
    "yields",
    "geopolitics",
)
WEEKLY_CONTEXT_INTERVAL = "1week"
FOUR_HOUR_CONTEXT_INTERVAL = "4h"
FOUR_HOUR_STALE_AFTER_BARS = 20.0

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
    "The decision timeframe is daily; weekly and 4H are context only.",
    "Weekly and 4H use the same v0 TA thresholds as daily; per-timeframe "
    "calibration is deferred.",
    "Economic-calendar risk is assessed only from scheduled third-party events; "
    "FedWatch and geopolitics are not assessed.",
    "News is headline context only; it is not sentiment-scored, verified, or "
    "used to change bias or confidence.",
    "Release surprises are third-party context only; they are not used to "
    "change bias or confidence, and they do not establish market direction.",
    "Calendar times, importance and releases can change; a valid empty calendar "
    "does not mean there is no catalyst.",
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
    rules_version: str = "gold_snapshot_v4"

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
class EventRiskParameters:
    window_hours: int = 24
    blackout_minutes: int = 30
    lookback_hours: int = 6

    def __post_init__(self) -> None:
        for name, minimum, maximum in (
            ("window_hours", 1, 24 * 30),
            ("blackout_minutes", 0, 24 * 60),
            ("lookback_hours", 0, 24 * 30),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer.")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} must be between {minimum} and {maximum}."
                )


@dataclass(frozen=True, slots=True)
class NewsContextParameters:
    window_hours: int = 24
    max_items: int = 8

    def __post_init__(self) -> None:
        for name, minimum, maximum in (
            ("window_hours", 1, 24 * 30),
            ("max_items", 1, 20),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer.")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} must be between {minimum} and {maximum}."
                )


@dataclass(frozen=True, slots=True)
class SurpriseParameters:
    lookback_hours: int = 72
    max_events: int = 8

    def __post_init__(self) -> None:
        for name, minimum, maximum in (
            ("lookback_hours", 1, 24 * 30),
            ("max_events", 1, 20),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer.")
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} must be between {minimum} and {maximum}."
                )


@dataclass(frozen=True, slots=True)
class EventRisk:
    available: bool
    level: EventRiskLevel
    blackout: bool
    window_hours: int
    summary: str
    events: tuple[CalendarEvent, ...] = ()
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.available, bool):
            raise ValueError("event risk available must be a boolean.")
        if self.level not in ("low", "elevated", "imminent", "unknown"):
            raise ValueError("event risk level is invalid.")
        if not isinstance(self.blackout, bool):
            raise ValueError("event risk blackout must be a boolean.")
        if (
            isinstance(self.window_hours, bool)
            or not isinstance(self.window_hours, int)
            or self.window_hours <= 0
        ):
            raise ValueError("event risk window_hours must be a positive integer.")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("event risk summary must be a non-empty string.")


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
    calendar_available: bool = True
    news_available: bool = False
    surprises_available: bool = False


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
class TimeframeContext:
    role: TimeframeRole
    interval: str
    analysis: TechnicalAnalysis | None
    available: bool
    alignment: TimeframeAlignment
    note: str

    def __post_init__(self) -> None:
        if self.role not in ("weekly", "four_hour"):
            raise ValueError("timeframe role is invalid.")
        if not isinstance(self.interval, str) or not self.interval.strip():
            raise ValueError("timeframe interval must be a non-empty string.")
        if not isinstance(self.available, bool):
            raise ValueError("timeframe available must be a boolean.")
        if self.alignment not in ("confirms", "opposes", "neutral", "unavailable"):
            raise ValueError("timeframe alignment is invalid.")
        if not isinstance(self.note, str) or not self.note.strip():
            raise ValueError("timeframe note must be a non-empty string.")
        if self.available and self.analysis is None:
            raise ValueError("available timeframe context requires an analysis.")
        if (
            self.analysis is not None
            and self.analysis.interval != self.interval
        ):
            raise ValueError("timeframe analysis interval does not match.")


@dataclass(frozen=True, slots=True)
class NewsContext:
    available: bool
    items: tuple[NewsItem, ...]
    categories: tuple[NewsCategory, ...]
    summary: str
    window_hours: int
    provider: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.available, bool):
            raise ValueError("news available must be a boolean.")
        if not isinstance(self.items, tuple):
            raise ValueError("news items must be a tuple.")
        if not isinstance(self.categories, tuple):
            raise ValueError("news categories must be a tuple.")
        if any(category not in NEWS_CATEGORIES for category in self.categories):
            raise ValueError("news category is invalid.")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("news summary must be a non-empty string.")
        if (
            isinstance(self.window_hours, bool)
            or not isinstance(self.window_hours, int)
            or self.window_hours <= 0
        ):
            raise ValueError("news window_hours must be a positive integer.")
        if not self.available and self.items:
            raise ValueError("unavailable news context cannot contain items.")
        if self.provider is not None and not isinstance(self.provider, str):
            raise ValueError("news provider must be text or null.")
        if not isinstance(self.warnings, tuple):
            raise ValueError("news warnings must be a tuple.")


@dataclass(frozen=True, slots=True)
class ReleaseSurprise:
    event: ReleaseEvent
    direction: SurpriseDirection
    difference: float | None = None
    difference_pct: float | None = None
    previous_change: float | None = None
    previous_revised: float | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.event, ReleaseEvent):
            raise ValueError("release surprise event must be a ReleaseEvent.")
        if self.direction not in ("above", "below", "in_line", "unknown"):
            raise ValueError("release surprise direction is invalid.")
        for name in (
            "difference",
            "difference_pct",
            "previous_change",
            "previous_revised",
        ):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"release surprise {name} must be a finite number or null."
                )
        if self.note is not None and (
            not isinstance(self.note, str) or not self.note.strip()
        ):
            raise ValueError("release surprise note must be text or null.")


@dataclass(frozen=True, slots=True)
class SurpriseContext:
    available: bool
    events: tuple[ReleaseSurprise, ...]
    summary: str
    lookback_hours: int
    provider: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.available, bool):
            raise ValueError("surprise available must be a boolean.")
        if not isinstance(self.events, tuple):
            raise ValueError("surprise events must be a tuple.")
        if any(
            not isinstance(event, ReleaseSurprise) for event in self.events
        ):
            raise ValueError(
                "surprise events must contain ReleaseSurprise values."
            )
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("surprise summary must be a non-empty string.")
        if (
            isinstance(self.lookback_hours, bool)
            or not isinstance(self.lookback_hours, int)
            or self.lookback_hours <= 0
        ):
            raise ValueError("surprise lookback_hours must be a positive integer.")
        if not self.available and self.events:
            raise ValueError("unavailable surprise context cannot contain events.")
        if self.provider is not None and not isinstance(self.provider, str):
            raise ValueError("surprise provider must be text or null.")
        if not isinstance(self.warnings, tuple):
            raise ValueError("surprise warnings must be a tuple.")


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
    event_risk: EventRisk | None = None
    weekly_context: TimeframeContext | None = None
    four_hour_context: TimeframeContext | None = None
    news_context: NewsContext | None = None
    surprise_context: SurpriseContext | None = None
    disclaimer: str = DISCLAIMER


__all__ = [
    "BIAS_LABELS",
    "Bias",
    "Confidence",
    "DISCLAIMER",
    "EventRisk",
    "EventRiskLevel",
    "EventRiskParameters",
    "Evidence",
    "EvidenceStance",
    "Explanation",
    "GoldSnapshot",
    "LIMITATIONS",
    "MacroReading",
    "NEWS_CATEGORIES",
    "NewsCategory",
    "NewsContext",
    "NewsContextParameters",
    "ReleaseSurprise",
    "SnapshotError",
    "SnapshotParameters",
    "SnapshotQuality",
    "SurpriseContext",
    "SurpriseDirection",
    "SurpriseParameters",
    "FOUR_HOUR_CONTEXT_INTERVAL",
    "FOUR_HOUR_STALE_AFTER_BARS",
    "WEEKLY_CONTEXT_INTERVAL",
    "TimeframeAlignment",
    "TimeframeContext",
    "TimeframeRole",
]
