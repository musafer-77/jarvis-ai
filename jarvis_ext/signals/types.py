"""Types for deterministic context-only convergence reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

Direction = Literal["upward", "downward", "neutral", "missing"]
ObservedDirection = Literal["upward", "downward", "neutral"]

CONTEXT_ONLY_NOTICE = (
    "Context only; not a decision input. Does not alter JARVIS outputs or "
    "alerts."
)


@dataclass(frozen=True, slots=True)
class ConvergenceInput:
    symbol: str = "XAU/USD"
    as_of: str | None = None
    price_change_pct: float | None = None
    technical_regime: str | None = None
    weekly_alignment: str | None = None
    four_hour_alignment: str | None = None
    dxy_percent_change: float | None = None
    us10y_change_bps: float | None = None
    us2y_change_bps: float | None = None
    cot_available: bool = False
    cot_net_change: float | None = None
    news_available: bool = False
    news_categories: tuple[str, ...] = ()
    surprise_available: bool = False
    surprise_directions: tuple[str, ...] = ()
    cb_reserves_available: bool = False
    cb_reserves_state: str | None = None
    cross_currency_available: bool = False
    cross_currency_state: str | None = None
    drivers_available: bool = False
    drivers_state: str | None = None


@dataclass(frozen=True, slots=True)
class ConvergenceObservation:
    key: str
    label: str
    direction: ObservedDirection
    detail: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ConvergenceConflict:
    key: str
    title: str
    detail: str
    components: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "title": self.title,
            "detail": self.detail,
            "components": list(self.components),
        }


@dataclass(frozen=True, slots=True)
class MissingContext:
    key: str
    label: str
    detail: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ConvergenceReport:
    symbol: str
    as_of: str | None
    observations: tuple[ConvergenceObservation, ...] = ()
    conflicts: tuple[ConvergenceConflict, ...] = ()
    missing: tuple[MissingContext, ...] = ()
    summary: str = ""
    warnings: tuple[str, ...] = ()
    context_only: bool = True
    notice: str = CONTEXT_ONLY_NOTICE
    dedupe_key: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "as_of": self.as_of,
            "context_only": self.context_only,
            "notice": self.notice,
            "summary": self.summary,
            "dedupe_key": self.dedupe_key,
            "observations": [item.to_dict() for item in self.observations],
            "conflicts": [item.to_dict() for item in self.conflicts],
            "missing": [item.to_dict() for item in self.missing],
            "warnings": list(self.warnings),
        }
