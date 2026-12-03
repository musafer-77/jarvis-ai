"""Deterministic Gold Snapshot synthesis."""

from __future__ import annotations

from jarvis_ext.snapshot.engine import build_gold_snapshot
from jarvis_ext.snapshot.format import render_text
from jarvis_ext.snapshot.types import (
    BIAS_LABELS,
    DISCLAIMER,
    LIMITATIONS,
    Bias,
    Confidence,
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
    "Evidence",
    "EvidenceStance",
    "Explanation",
    "GoldSnapshot",
    "MacroReading",
    "SnapshotError",
    "SnapshotParameters",
    "SnapshotQuality",
    "build_gold_snapshot",
    "render_text",
]
