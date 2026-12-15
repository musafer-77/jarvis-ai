"""Deterministic Gold Snapshot types and parameters."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.news import NewsItem
from jarvis_ext.data.releases import ReleaseEvent
from jarvis_ext.ta.profiles import FOUR_HOUR_STALE_AFTER_BARS
from jarvis_ext.ta.types import DataQuality, TechnicalAnalysis

Bias = Literal["buy_bias", "sell_bias", "wait", "no_clear_direction"]
Confidence = Literal["low", "medium", "high"]
EvidenceStance = Literal["bullish", "bearish", "neutral", "unavailable"]
EventRiskLevel = Literal["low", "elevated", "imminent", "unknown"]
TimeframeRole = Literal["weekly", "four_hour"]
TimeframeAlignment = Literal["confirms", "opposes", "neutral", "unavailable"]
SurpriseDirection = Literal["above", "below", "in_line", "unknown"]
ReactionStatus = Literal["complete", "partial", "pending", "unavailable"]
ReactionPointStatus = Literal["complete", "pending", "unavailable"]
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
REACTION_INTERVAL = "15min"
REACTION_BAR_MINUTES = 15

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
    "Weekly and 4H use explicit interval TA profiles; directional thresholds "
    "remain at the v0 values because calibration evidence did not support "
    "changing them. Per-asset calibration is deferred.",
    "Economic-calendar risk is assessed only from scheduled third-party events; "
    "FedWatch and geopolitics are not assessed.",
    "News is headline context only; it is not sentiment-scored, truth-verified, "
    "or used to change bias or confidence. Source counts describe provenance "
    "only and can reflect syndication, not independent confirmation.",
    "Release surprises are third-party context only; they are not used to "
    "change bias or confidence, and they do not establish market direction.",
    "Post-release moves use third-party 15-minute bars around the scheduled "
    "release time; they are descriptive, may overlap other events, and do "
    "not establish causality.",
    "Calendar times, importance and releases can change; a valid empty calendar "
    "does not mean there is no catalyst.",
    "Alerts and snapshot history are external notification/audit features; "
    "outcome tracking and execution are not implemented.",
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
    rules_version: str = "gold_snapshot_v6"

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
class ReactionParameters:
    outputsize: int = 500
    windows_minutes: tuple[int, ...] = (30, 120)
    max_baseline_gap_minutes: int = 30
    max_endpoint_gap_minutes: int = REACTION_BAR_MINUTES

    def __post_init__(self) -> None:
        if (
            isinstance(self.outputsize, bool)
            or not isinstance(self.outputsize, int)
            or not 1 <= self.outputsize <= 5000
        ):
            raise ValueError("reaction outputsize must be an integer from 1 to 5000.")
        if not isinstance(self.windows_minutes, tuple) or not self.windows_minutes:
            raise ValueError("reaction windows_minutes must be a non-empty tuple.")
        for value in self.windows_minutes:
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not REACTION_BAR_MINUTES <= value <= 240
                or value % REACTION_BAR_MINUTES
            ):
                raise ValueError(
                    "reaction windows_minutes must be positive multiples of "
                    f"{REACTION_BAR_MINUTES} up to 240."
                )
        if tuple(sorted(set(self.windows_minutes))) != self.windows_minutes:
            raise ValueError("reaction windows_minutes must be sorted and unique.")
        for name in (
            "max_baseline_gap_minutes",
            "max_endpoint_gap_minutes",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 120
            ):
                raise ValueError(f"{name} must be an integer from 0 to 120.")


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
class NewsCategoryCoverage:
    category: NewsCategory
    headline_count: int
    sources: tuple[str, ...]
    multi_source: bool = False
    official_source: bool = False

    def __post_init__(self) -> None:
        if self.category not in NEWS_CATEGORIES:
            raise ValueError("news coverage category is invalid.")
        if (
            isinstance(self.headline_count, bool)
            or not isinstance(self.headline_count, int)
            or self.headline_count <= 0
        ):
            raise ValueError(
                "news coverage headline_count must be a positive integer."
            )
        if not isinstance(self.sources, tuple) or not self.sources:
            raise ValueError("news coverage sources must be a non-empty tuple.")
        if any(
            not isinstance(source, str) or not source.strip()
            for source in self.sources
        ):
            raise ValueError(
                "news coverage sources must be non-empty strings."
            )
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("news coverage sources must be unique.")
        if not isinstance(self.multi_source, bool):
            raise ValueError(
                "news coverage multi_source must be a boolean."
            )
        if self.multi_source != (len(self.sources) >= 2):
            raise ValueError(
                "news coverage multi_source must match the source count."
            )
        if not isinstance(self.official_source, bool):
            raise ValueError(
                "news coverage official_source must be a boolean."
            )

    @property
    def source_count(self) -> int:
        return len(self.sources)


@dataclass(frozen=True, slots=True)
class NewsContext:
    available: bool
    items: tuple[NewsItem, ...]
    categories: tuple[NewsCategory, ...]
    summary: str
    window_hours: int
    provider: str | None = None
    warnings: tuple[str, ...] = ()
    category_coverage: tuple[NewsCategoryCoverage, ...] = ()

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
        if not isinstance(self.category_coverage, tuple):
            raise ValueError("news category coverage must be a tuple.")
        if any(
            not isinstance(coverage, NewsCategoryCoverage)
            for coverage in self.category_coverage
        ):
            raise ValueError(
                "news category coverage must contain NewsCategoryCoverage values."
            )
        coverage_categories = tuple(
            coverage.category for coverage in self.category_coverage
        )
        if len(set(coverage_categories)) != len(coverage_categories):
            raise ValueError("news category coverage categories must be unique.")
        if not set(coverage_categories).issubset(set(self.categories)):
            raise ValueError(
                "news category coverage must be included in news categories."
            )
        if not self.available and self.category_coverage:
            raise ValueError(
                "unavailable news context cannot contain category coverage."
            )

    @property
    def multi_source_categories(self) -> int:
        return sum(
            coverage.multi_source for coverage in self.category_coverage
        )

    @property
    def official_source(self) -> bool:
        return any(
            coverage.official_source for coverage in self.category_coverage
        )


@dataclass(frozen=True, slots=True)
class ReactionPoint:
    window_minutes: int
    status: ReactionPointStatus
    observed_at: str | None = None
    move_pct: float | None = None
    overlap: bool = False
    note: str | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.window_minutes, bool)
            or not isinstance(self.window_minutes, int)
            or self.window_minutes <= 0
        ):
            raise ValueError("reaction point window_minutes must be positive.")
        if self.status not in ("complete", "pending", "unavailable"):
            raise ValueError("reaction point status is invalid.")
        if not isinstance(self.overlap, bool):
            raise ValueError("reaction point overlap must be a boolean.")
        if self.status == "complete":
            if not isinstance(self.observed_at, str) or not self.observed_at.strip():
                raise ValueError(
                    "complete reaction point requires an observed timestamp."
                )
            if (
                isinstance(self.move_pct, bool)
                or not isinstance(self.move_pct, (int, float))
                or not math.isfinite(self.move_pct)
            ):
                raise ValueError(
                    "complete reaction point requires a finite move_pct."
                )
        else:
            if self.observed_at is not None or self.move_pct is not None:
                raise ValueError(
                    "incomplete reaction point cannot contain an observed "
                    "timestamp or move."
                )
            if not isinstance(self.note, str) or not self.note.strip():
                raise ValueError(
                    "incomplete reaction point requires a note."
                )
        if self.note is not None and (
            not isinstance(self.note, str) or not self.note.strip()
        ):
            raise ValueError("reaction point note must be text or null.")


@dataclass(frozen=True, slots=True)
class ReleaseReaction:
    status: ReactionStatus
    baseline_at: str | None
    baseline_price: float | None
    points: tuple[ReactionPoint, ...]
    note: str | None = None

    def __post_init__(self) -> None:
        if self.status not in ("complete", "partial", "pending", "unavailable"):
            raise ValueError("release reaction status is invalid.")
        if (self.baseline_at is None) != (self.baseline_price is None):
            raise ValueError(
                "release reaction baseline timestamp and price must both be set."
            )
        if self.baseline_at is not None and (
            not isinstance(self.baseline_at, str) or not self.baseline_at.strip()
        ):
            raise ValueError("release reaction baseline_at must be text or null.")
        if self.baseline_price is not None and (
            isinstance(self.baseline_price, bool)
            or not isinstance(self.baseline_price, (int, float))
            or not math.isfinite(self.baseline_price)
            or self.baseline_price <= 0
        ):
            raise ValueError(
                "release reaction baseline_price must be a positive finite number."
            )
        if not isinstance(self.points, tuple) or not self.points:
            raise ValueError("release reaction points must be a non-empty tuple.")
        if any(not isinstance(point, ReactionPoint) for point in self.points):
            raise ValueError(
                "release reaction points must contain ReactionPoint values."
            )
        windows = tuple(point.window_minutes for point in self.points)
        if len(set(windows)) != len(windows):
            raise ValueError("release reaction point windows must be unique.")
        complete = sum(point.status == "complete" for point in self.points)
        pending = sum(point.status == "pending" for point in self.points)
        unavailable = sum(point.status == "unavailable" for point in self.points)
        if self.status == "complete" and complete != len(self.points):
            raise ValueError("complete release reaction requires all points complete.")
        if self.status == "partial" and not (
            0 < complete < len(self.points)
        ):
            raise ValueError(
                "partial release reaction requires complete and incomplete points."
            )
        if self.status == "pending" and (complete or not pending):
            raise ValueError(
                "pending release reaction requires pending points and no complete "
                "points."
            )
        if self.status == "unavailable" and (complete or pending or not unavailable):
            raise ValueError(
                "unavailable release reaction requires only unavailable points."
            )
        if self.status in ("complete", "partial") and self.baseline_at is None:
            raise ValueError(
                "complete or partial release reaction requires a baseline."
            )
        if self.note is not None and (
            not isinstance(self.note, str) or not self.note.strip()
        ):
            raise ValueError("release reaction note must be text or null.")


@dataclass(frozen=True, slots=True)
class ReleaseSurprise:
    event: ReleaseEvent
    direction: SurpriseDirection
    difference: float | None = None
    difference_pct: float | None = None
    previous_change: float | None = None
    previous_revised: float | None = None
    note: str | None = None
    reaction: ReleaseReaction | None = None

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
        if self.reaction is not None and not isinstance(
            self.reaction, ReleaseReaction
        ):
            raise ValueError(
                "release surprise reaction must be a ReleaseReaction or null."
            )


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
    "NewsCategoryCoverage",
    "NewsContext",
    "NewsContextParameters",
    "REACTION_BAR_MINUTES",
    "REACTION_INTERVAL",
    "ReactionParameters",
    "ReactionPoint",
    "ReactionPointStatus",
    "ReactionStatus",
    "ReleaseReaction",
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
