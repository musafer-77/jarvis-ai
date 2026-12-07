"""Text and JSON rendering for snapshot outcome review."""

from __future__ import annotations

from jarvis_ext.history.types import SnapshotOutcome
from jarvis_ext.review.engine import group_outcomes, summarize_outcomes
from jarvis_ext.review.types import OutcomeReport, OutcomeStats

_GROUP_FIELDS = (
    ("bias", "bias"),
    ("confidence", "confidence"),
    ("regime", "regime"),
    ("event_risk_level", "event risk"),
)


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
            for field, label in _GROUP_FIELDS:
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
        for field, _ in _GROUP_FIELDS:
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


__all__ = ["outcome_report_json", "render_outcome_report"]
