"""Deterministic review of saved snapshot outcomes."""

from __future__ import annotations

from jarvis_ext.review.analytics import (
    analyze_outcomes,
    confidence_calibration,
    pattern_summary,
    wilson_interval,
)
from jarvis_ext.review.diagnostics import (
    DecisionDiagnostic,
    DecisionDiagnosticsReport,
    GateStat,
    classify_block,
    diagnose_snapshots,
)
from jarvis_ext.review.engine import (
    OutcomeEngine,
    group_outcomes,
    summarize_outcomes,
)
from jarvis_ext.review.format import (
    analytics_report_json,
    diagnostics_report_json,
    outcome_report_json,
    render_analytics_report,
    render_diagnostics_report,
    render_outcome_report,
    render_sensitivity_report,
    sensitivity_report_json,
)
from jarvis_ext.review.sensitivity import (
    ParameterHeadroom,
    SensitivityReport,
    SensitivitySnapshot,
    analyze_sensitivity,
)
from jarvis_ext.review.types import (
    DEFAULT_HORIZONS,
    DEFAULT_MIN_DIRECTIONAL_SAMPLES,
    CalibrationBand,
    OutcomeAnalytics,
    OutcomeAnalyticsReport,
    OutcomeParameters,
    OutcomeReport,
    OutcomeStats,
    PatternRow,
    parse_horizons,
)

__all__ = [
    "CalibrationBand",
    "DEFAULT_HORIZONS",
    "DEFAULT_MIN_DIRECTIONAL_SAMPLES",
    "DecisionDiagnostic",
    "DecisionDiagnosticsReport",
    "GateStat",
    "OutcomeAnalytics",
    "OutcomeAnalyticsReport",
    "OutcomeEngine",
    "OutcomeParameters",
    "OutcomeReport",
    "OutcomeStats",
    "ParameterHeadroom",
    "PatternRow",
    "SensitivityReport",
    "SensitivitySnapshot",
    "analytics_report_json",
    "analyze_outcomes",
    "analyze_sensitivity",
    "classify_block",
    "confidence_calibration",
    "diagnose_snapshots",
    "diagnostics_report_json",
    "group_outcomes",
    "outcome_report_json",
    "parse_horizons",
    "pattern_summary",
    "render_analytics_report",
    "render_diagnostics_report",
    "render_outcome_report",
    "render_sensitivity_report",
    "sensitivity_report_json",
    "summarize_outcomes",
    "wilson_interval",
]
