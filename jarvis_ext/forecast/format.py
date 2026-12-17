"""Text and JSON rendering for the forecast journal."""

from __future__ import annotations

from jarvis_ext.forecast.types import (
    Forecast,
    ForecastResolutionReport,
    Scorecard,
)


def render_forecast_list(forecasts: tuple[Forecast, ...]) -> str:
    if not forecasts:
        return "No forecasts in the journal."
    lines = [f"Forecast journal: {len(forecasts)} family(ies)"]
    for forecast in forecasts:
        lines.append(
            f"  [{forecast.status}] {forecast.forecast_id} "
            f"{forecast.rule_id}/{forecast.rule_version} "
            f"p={forecast.probability:.2f} deadline={forecast.deadline} "
            f"revision={forecast.revision}"
        )
        lines.append(f"    {forecast.question}")
    lines.append("")
    lines.append(
        "Fixed-rule journal only; not an LLM oracle or a trading signal."
    )
    return "\n".join(lines)


def forecast_list_json(forecasts: tuple[Forecast, ...]) -> dict[str, object]:
    return {
        "forecasts": [forecast.to_dict() for forecast in forecasts],
        "count": len(forecasts),
    }


def render_resolution_report(report: ForecastResolutionReport) -> str:
    lines: list[str] = []
    if not report.resolutions:
        lines.append("No forecasts were resolved.")
    else:
        lines.append(
            f"Resolved {len(report.resolutions)} forecast(s):"
        )
        for resolution in report.resolutions:
            target = resolution.evidence.get("target_date")
            reason = resolution.evidence.get("reason")
            detail = (
                f" target={target}"
                if target is not None
                else f" reason={reason}"
                if reason is not None
                else ""
            )
            lines.append(
                f"  {resolution.status.upper()} "
                f"{resolution.forecast_id} "
                f"revision={resolution.forecast_revision}{detail}"
            )
    if report.warnings:
        lines.append("")
        lines.append("Warnings:")
        lines.extend(f"  - {warning}" for warning in report.warnings)
    return "\n".join(lines)


def render_scorecard(card: Scorecard) -> str:
    lines = [
        "Forecast scorecard (fixed-rule journal; not a trading signal)",
    ]
    if not card.slices:
        lines.append("No forecasts have been recorded.")
        return "\n".join(lines)
    for item in card.slices:
        lines.append("")
        lines.append(
            f"{item.rule_id}/{item.rule_version} "
            f"({item.methodology_version})"
        )
        lines.append(
            f"  Families: {item.families} | resolved: {item.resolvable} | "
            f"pending: {item.pending} | yes: {item.yes} | no: {item.no} | "
            f"void: {item.void}"
        )
        void_text = (
            "n/a" if item.void_rate is None else f"{item.void_rate:.1%}"
        )
        lines.append(f"  VOID share of decided families: {void_text}")
        if item.measurable:
            assert item.brier is not None
            assert item.wilson_low is not None
            assert item.wilson_high is not None
            lines.append(
                f"  Brier: {item.brier:.4f} | YES rate: "
                f"{item.yes / item.resolvable:.1%} "
                f"(Wilson 95% {item.wilson_low:.1%}-"
                f"{item.wilson_high:.1%})"
            )
        else:
            lines.append(
                "  Not yet measurable: need at least "
                f"{item.min_families} resolved families, "
                f"{item.min_yes} YES and {item.min_no} NO."
            )
    if card.warnings:
        lines.append("")
        lines.append("Warnings:")
        lines.extend(f"  - {warning}" for warning in card.warnings)
    return "\n".join(lines)


def scorecard_json(card: Scorecard) -> dict[str, object]:
    return card.to_dict()


__all__ = [
    "forecast_list_json",
    "render_forecast_list",
    "render_resolution_report",
    "render_scorecard",
    "scorecard_json",
]
