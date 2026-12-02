"""Deterministic technical-analysis package."""

from __future__ import annotations

from jarvis_ext.ta.engine import analyze
from jarvis_ext.ta.types import (
    Anomaly,
    DataQuality,
    IndicatorSet,
    TAParameters,
    TAError,
    TechnicalAnalysis,
)

__all__ = [
    "Anomaly",
    "DataQuality",
    "IndicatorSet",
    "TAParameters",
    "TAError",
    "TechnicalAnalysis",
    "analyze",
]
