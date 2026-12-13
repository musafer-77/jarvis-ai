"""Text and JSON rendering for snapshot outcome review."""

from __future__ import annotations

from jarvis_ext.history.types import SnapshotOutcome
from jarvis_ext.review.diagnostics import (
    BLOCK_LABELS,
    GATE_LABELS,
    DecisionDiagnostic,
    DecisionDiagnosticsReport,
)
from jarvis_ext.review.engine import group_outcomes, summarize_outcomes
from jarvis_ext.review.types import (
    OUTCOME_GROUP_FIELDS,
    CalibrationBand,
    OutcomeAnalyticsReport,
    OutcomeReport,
    OutcomeStats,
    PatternRow,
)

_FIELD_LABELS = dict(OUTCOME_GROUP_FIELDS)


def render_outcome_report(report: OutcomeReport) -> str:
    lines: list[str] = []
    if not report.outcomes:
        lines.append("No outcome rows were computed.")
    else:
        snapshots = {outcome.snapshot_id for outcome in report.outcomes}
        horizons = sorted(
            {outcome.horizon_days for outcome in report.outcomes}
        )
        lines.append(
            f"Outcome review: {len(report.outcomes)} outcomes across "
            f"{len(snapshots)} snapshots and {len(horizons)} horizon(s)"
        )
        for horizon, stats in summarize_outcomes(report.outcomes).items():
            lines.append(f"+{horizon}d: {_summary_line(stats)}")
            for field, label in OUTCOME_GROUP_FIELDS:
                groups = group_outcomes(
                    report.outcomes, field, horizon_days=horizon
                )
                if groups:
                    lines.append(f"  {label}: {_group_line(groups)}")
        lines.append("")
        lines.append("Recent outcomes:")
        for outcome in report.outcomes[:10]:
            lines.append(f"  {_outcome_line(outcome)}")
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in report.warnings:
            lines.append(f"  - {warning}")
    return "\n".join(lines)


def outcome_report_json(report: OutcomeReport) -> dict[str, object]:
    summary: list[dict[str, object]] = []
    for horizon, stats in summarize_outcomes(report.outcomes).items():
        item = {"horizon_days": horizon, **stats.to_dict()}
        for field, _ in OUTCOME_GROUP_FIELDS:
            groups = group_outcomes(
                report.outcomes, field, horizon_days=horizon
            )
            item[f"by_{field}"] = {
                key: group.to_dict() for key, group in groups.items()
            }
        summary.append(item)
    return {
        "outcomes": [outcome.to_dict() for outcome in report.outcomes],
        "warnings": list(report.warnings),
        "summary": summary,
    }


def render_analytics_report(report: OutcomeAnalyticsReport) -> str:
    lines: list[str] = []
    if not report.horizons:
        lines.append("No stored outcomes to analyze.")
    else:
        min_samples = report.horizons[0].min_samples
        lines.append(
            f"Outcome analytics: {len(report.horizons)} horizon(s), "
            f"minimum directional samples {min_samples}"
        )
        for item in report.horizons:
            lines.append("")
            lines.append(f"+{item.horizon_days}d: {_summary_line(item.stats)}")
            lines.append("  Calibration:")
            if item.calibration:
                for band in item.calibration:
                    lines.append(f"    {_band_line(band, min_samples)}")
            else:
                lines.append("    no completed outcomes")
            label = " / ".join(
                _FIELD_LABELS.get(field, field) for field in item.patterns[0].fields
            ) if item.patterns else ""
            lines.append(f"  Patterns ({label or 'regime / bias'}):")
            if item.patterns:
                for row in item.patterns:
                    lines.append(f"    {_pattern_line(row, min_samples)}")
            else:
                lines.append("    no completed outcomes")
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in report.warnings:
            lines.append(f"  - {warning}")
    return "\n".join(lines)


def analytics_report_json(report: OutcomeAnalyticsReport) -> dict[str, object]:
    return report.to_dict()


def render_diagnostics_report(report: DecisionDiagnosticsReport) -> str:
    lines: list[str] = []
    if not report.snapshots:
        lines.append("No saved snapshots to diagnose.")
    else:
        lines.append(
            f"Decision diagnostics: {len(report.snapshots)} snapshots"
        )
        lines.append(f"Biases: {_count_line(report.biases)}")
        lines.append(f"Confidence: {_count_line(report.confidence)}")
        lines.append("")
        lines.append("Primary blockers:")
        if report.blocks:
            for block, count in report.blocks:
                lines.append(
                    f"  {BLOCK_LABELS.get(block, block)}: {count}"
                )
        else:
            lines.append("  none")
        lines.append("")
        lines.append("Decision gates:")
        for gate in report.gates:
            lines.append(
                f"  {GATE_LABELS.get(gate.gate, gate.gate)}: "
                f"{gate.passed}/{gate.total} ({_ratio(gate.pass_rate)})"
            )
        lines.append("")
        lines.append("Recent snapshots:")
        for row in report.snapshots[:10]:
            lines.append(f"  {_diagnostic_line(row)}")
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in report.warnings:
            lines.append(f"  - {warning}")
    return "\n".join(lines)


def diagnostics_report_json(
    report: DecisionDiagnosticsReport,
) -> dict[str, object]:
    return report.to_dict()


def _count_line(counts: tuple[tuple[str, int], ...]) -> str:
    if not counts:
        return "none"
    return ", ".join(f"{key} {value}" for key, value in counts)


def _diagnostic_line(row: DecisionDiagnostic) -> str:
    block = BLOCK_LABELS.get(row.primary_block, row.primary_block)
    line = (
        f"#{row.snapshot_id} {row.generated_at} {row.bias}/"
        f"{row.confidence} {block}"
    )
    if row.reason:
        line += f" - {row.reason}"
    return line


def _band_line(band: CalibrationBand, min_samples: int) -> str:
    parts = [f"{band.confidence}:"]
    if band.samples == 0:
        parts.append("no directional calls")
    else:
        parts.append(
            f"{band.hits}/{band.samples} ({_ratio(band.hit_rate)}) "
            f"95% CI {_interval(band.hit_rate_low, band.hit_rate_high)}"
        )
    if band.average_return_pct is not None:
        parts.append(f"avg {_return_pct(band.average_return_pct)}")
    if band.sufficient:
        parts.append("sufficient")
    else:
        parts.append(f"insufficient (n<{min_samples})")
    return " ".join(parts)


def _pattern_line(row: PatternRow, min_samples: int) -> str:
    parts = [f"{row.label}:"]
    if row.samples == 0:
        parts.append(f"{row.complete} complete, no directional calls")
    else:
        parts.append(
            f"{row.hits}/{row.samples} ({_ratio(row.hit_rate)}) "
            f"95% CI {_interval(row.hit_rate_low, row.hit_rate_high)}"
        )
    if row.average_return_pct is not None:
        parts.append(f"avg {_return_pct(row.average_return_pct)}")
    if row.sufficient:
        parts.append("sufficient")
    else:
        parts.append(f"insufficient (n<{min_samples})")
    return " ".join(parts)


def _interval(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return "n/a"
    return f"{low * 100.0:.1f}%-{high * 100.0:.1f}%"


def _summary_line(stats: OutcomeStats) -> str:
    parts = [
        f"{stats.complete} complete",
        f"{stats.pending} pending",
        f"{stats.unavailable} unavailable",
    ]
    if stats.directional_samples:
        parts.append(
            f"directional {stats.directional_hits}/"
            f"{stats.directional_samples} "
            f"({_ratio(stats.hit_rate)})"
        )
    else:
        parts.append("directional n/a")
    if stats.average_return_pct is not None:
        parts.append(f"avg {_return_pct(stats.average_return_pct)}")
    if stats.median_return_pct is not None:
        parts.append(f"median {_return_pct(stats.median_return_pct)}")
    return "; ".join(parts)


def _group_line(groups: dict[str, OutcomeStats]) -> str:
    parts: list[str] = []
    for key, stats in groups.items():
        text = f"{key} {stats.complete}/{stats.total} complete"
        if stats.directional_samples:
            text += (
                f", {stats.directional_hits}/{stats.directional_samples} hit"
            )
        parts.append(text)
    return "; ".join(parts)


def _outcome_line(outcome: SnapshotOutcome) -> str:
    label = (
        f"#{outcome.snapshot_id} +{outcome.horizon_days}d "
        f"{outcome.bias}/{outcome.confidence}"
    )
    if outcome.status == "complete":
        verdict = "no directional call"
        if outcome.directional_correct is True:
            verdict = "hit"
        elif outcome.directional_correct is False:
            verdict = "miss"
        target = (
            f"{outcome.target_close:.2f}"
            if outcome.target_close is not None
            else "n/a"
        )
        return (
            f"{label} complete {outcome.baseline_close:.2f} -> "
            f"{target} ({_return_pct(outcome.return_pct)}) {verdict}"
        )
    if outcome.status == "pending":
        return f"{label} pending ({outcome.error or 'not available yet'})"
    return f"{label} unavailable ({outcome.error or 'unknown error'})"


def _ratio(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100.0:.1f}%"


def _return_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}%"


__all__ = [
    "analytics_report_json",
    "diagnostics_report_json",
    "outcome_report_json",
    "render_analytics_report",
    "render_diagnostics_report",
    "render_outcome_report",
]
