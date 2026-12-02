"""Deterministic technical-analysis package."""

from __future__ import annotations

from jarvis_ext.ta.engine import analyze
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
]
