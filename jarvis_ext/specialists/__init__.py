"""Deterministic specialist views and master synthesis."""

from __future__ import annotations

from .analysis import analyze_snapshot
from .format import render_synthesis, render_views, synthesis_payload
from .types import (
    CONSENSUS_LABELS,
    SPECIALIST_NAMES,
    MasterSynthesis,
    SpecialistName,
    SpecialistView,
    SynthesisError,
)

__all__ = [
    "CONSENSUS_LABELS",
    "MasterSynthesis",
    "SPECIALIST_NAMES",
    "SpecialistName",
    "SpecialistView",
    "SynthesisError",
    "analyze_snapshot",
    "render_synthesis",
    "render_views",
    "synthesis_payload",
]
