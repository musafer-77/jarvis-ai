"""Deterministic specialist and master-synthesis types."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from jarvis_ext.snapshot.types import Bias, Confidence

SpecialistName = Literal[
    "trend_momentum",
    "structure_levels",
    "volatility_regime",
    "usd",
    "rates",
    "events_context",
    "news_context",
    "timeframe_context",
    "data_quality",
]
Stance = Literal["bullish", "bearish", "neutral", "unavailable"]
Consensus = Literal[
    "aligned",
    "mixed",
    "opposed",
    "non_directional",
    "insufficient",
]

SPECIALIST_NAMES: tuple[SpecialistName, ...] = (
    "trend_momentum",
    "structure_levels",
    "volatility_regime",
    "usd",
    "rates",
    "events_context",
    "news_context",
    "timeframe_context",
    "data_quality",
)

CONSENSUS_LABELS: dict[Consensus, str] = {
    "aligned": "aligned",
    "mixed": "mixed",
    "opposed": "opposed",
    "non_directional": "non-directional",
    "insufficient": "insufficient",
}


class SynthesisError(RuntimeError):
    """A deterministic specialist synthesis error."""


@dataclass(frozen=True, slots=True)
class SpecialistView:
    name: SpecialistName
    title: str
    available: bool
    stance: Stance
    strength: int
    summary: str
    evidence: tuple[str, ...] = ()
    caveats: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class MasterSynthesis:
    symbol: str
    interval: str
    generated_at: str
    bias: Bias
    confidence: Confidence
    confidence_reasons: tuple[str, ...]
    decision_reason: str
    consensus: Consensus
    consensus_reason: str
    views: tuple[SpecialistView, ...]
    strongest: tuple[str, ...]
    weakest: tuple[str, ...]
    conflicts: tuple[str, ...]
    uncertainties: tuple[str, ...]
    what_would_change: tuple[str, ...]
    disclaimer: str

    def view(self, name: SpecialistName) -> SpecialistView:
        for view in self.views:
            if view.name == name:
                return view
        raise KeyError(name)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["views"] = [view.to_dict() for view in self.views]
        return data


__all__ = [
    "CONSENSUS_LABELS",
    "Consensus",
    "MasterSynthesis",
    "SPECIALIST_NAMES",
    "SpecialistName",
    "SpecialistView",
    "Stance",
    "SynthesisError",
]
