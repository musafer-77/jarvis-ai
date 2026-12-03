"""Deterministic Gold Snapshot synthesis."""

from __future__ import annotations

from jarvis_ext.snapshot.engine import (
    MACRO_KEYS,
    REQUIRED_MACRO,
    build_gold_snapshot,
)
from jarvis_ext.snapshot.events import evaluate_calendar_risk
from jarvis_ext.snapshot.format import render_text
from jarvis_ext.snapshot.types import (
    BIAS_LABELS,
    DISCLAIMER,
    LIMITATIONS,
    Bias,
    Confidence,
    EventRisk,
    EventRiskLevel,
    EventRiskParameters,
    Evidence,
    EvidenceStance,
    Explanation,
    GoldSnapshot,
    MacroReading,
    SnapshotError,
    SnapshotParameters,
    SnapshotQuality,
)

__all__ = [
    "BIAS_LABELS",
    "DISCLAIMER",
    "LIMITATIONS",
    "Bias",
    "Confidence",
    "EventRisk",
    "EventRiskLevel",
    "EventRiskParameters",
    "Evidence",
    "EvidenceStance",
    "Explanation",
    "GoldSnapshot",
    "MACRO_KEYS",
    "MacroReading",
    "REQUIRED_MACRO",
    "SnapshotError",
    "SnapshotParameters",
    "SnapshotQuality",
    "build_gold_snapshot",
    "evaluate_calendar_risk",
    "render_text",
]
