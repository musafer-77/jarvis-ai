"""Deterministic context-only convergence reporting."""

from __future__ import annotations

from jarvis_ext.signals.alerts import (
    MAX_ALERT_CONFLICTS,
    build_convergence_alert,
)
from jarvis_ext.signals.convergence import (
    MAX_CONFLICTS,
    MAX_MISSING,
    MAX_OBSERVATIONS,
    evaluate_convergence,
)
from jarvis_ext.signals.format import convergence_json, render_convergence
from jarvis_ext.signals.types import (
    CONTEXT_ONLY_NOTICE,
    ConvergenceConflict,
    ConvergenceInput,
    ConvergenceObservation,
    ConvergenceReport,
    Direction,
    MissingContext,
    ObservedDirection,
)

__all__ = [
    "CONTEXT_ONLY_NOTICE",
    "MAX_ALERT_CONFLICTS",
    "MAX_CONFLICTS",
    "MAX_MISSING",
    "MAX_OBSERVATIONS",
    "ConvergenceConflict",
    "ConvergenceInput",
    "ConvergenceObservation",
    "ConvergenceReport",
    "Direction",
    "MissingContext",
    "ObservedDirection",
    "build_convergence_alert",
    "convergence_json",
    "evaluate_convergence",
    "render_convergence",
]
