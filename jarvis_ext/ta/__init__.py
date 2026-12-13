"""Deterministic technical-analysis package."""

from __future__ import annotations

from jarvis_ext.ta.engine import analyze
from jarvis_ext.ta.profiles import (
    FOUR_HOUR_STALE_AFTER_BARS,
    resolve_ta_parameters,
)
from jarvis_ext.ta.types import (
    Anomaly,
    AnomalyKind,
    BreakoutState,
    DataQuality,
    IndicatorSet,
    MomentumState,
    Regime,
    StructureState,
    TAParameters,
    TAError,
    TechnicalAnalysis,
    TrendState,
    TrendStrength,
    VolatilityState,
)

__all__ = [
    "Anomaly",
    "AnomalyKind",
    "BreakoutState",
    "DataQuality",
    "FOUR_HOUR_STALE_AFTER_BARS",
    "IndicatorSet",
    "MomentumState",
    "Regime",
    "StructureState",
    "TAParameters",
    "TAError",
    "TechnicalAnalysis",
    "TrendState",
    "TrendStrength",
    "VolatilityState",
    "analyze",
    "resolve_ta_parameters",
]
