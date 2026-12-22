"""Text rendering for Fed market-path context."""

from __future__ import annotations

from jarvis_ext.intel.fed.types import (
    FED_MARKET_SCOPE_CAVEAT,
    FedMarketReport,
    FedQuarterWindow,
)
from jarvis_ext.intel.types import DataState


def render_fed_market_text(report: FedMarketReport) -> str:
    lines = ["Fed market path (quarterly SOFR-implied)"]
    section = report.market_path
    if section is None:
        lines.append("State: missing")
        for warning in report.provenance.warnings:
            lines.append(f"Warning: {warning}")
        lines.extend(_source_lines(report))
        lines.append(f"Methodology: {report.methodology_version}")
        lines.append(f"Context only: {FED_MARKET_SCOPE_CAVEAT} Not a decision input.")
        return "\n".join(lines) + "\n"
    if section.state is DataState.ERROR:
        lines.append(f"State: error | fetched {section.fetched_at}")
        lines.append("No numeric values are shown for this state.")
        for warning in section.warnings:
            lines.append(f"Warning: {warning}")
        lines.extend(_source_lines(report))
        lines.append(f"Methodology: {section.methodology_version}")
        lines.append(f"Context only: {FED_MARKET_SCOPE_CAVEAT} Not a decision input.")
        return "\n".join(lines) + "\n"
    lines.append(
        f"As of {section.observation_date} | previous "
        f"{section.previous_observation_date or 'n/a'} | target range "
        f"{section.target_range} | state {section.state.value} | fetched "
        f"{section.fetched_at}"
    )
    if section.effr is not None:
        lines.append(
            f"NY Fed EFFR {section.effr.rate_pct:.2f}% "
            f"({section.effr.effective_date}) | target range "
            f"{section.effr.target_lower_pct:.2f}% - "
            f"{section.effr.target_upper_pct:.2f}%"
        )
    lines.append("Four nearest future quarterly windows:")
    for window in section.windows:
        lines.append(_window_line(window))
    for warning in section.warnings:
        lines.append(f"Warning: {warning}")
    lines.extend(_source_lines(report))
    lines.append(f"Methodology: {section.methodology_version}")
    lines.append(f"Context only: {FED_MARKET_SCOPE_CAVEAT} Not a decision input.")
    return "\n".join(lines) + "\n"


def _window_line(window: FedQuarterWindow) -> str:
    d_cut = window.delta_p_cut
    d_in_range = window.delta_p_in_range
    d_hike = window.delta_p_hike
    d_mean = window.delta_mean_bps
    if (
        d_cut is None
        or d_in_range is None
        or d_hike is None
        or d_mean is None
    ):
        repricing = "repricing n/a"
    else:
        repricing = (
            f"repricing mean {d_mean:+.2f} bps, cut {d_cut:+.2f} pp, "
            f"in-range {d_in_range:+.2f} pp, hike {d_hike:+.2f} pp"
        )
    return (
        f"  {window.quarter_label} (starts {window.reference_start}) | "
        f"mean {window.mean_rate_bps:.2f} bps | 25th {window.p25_bps:.2f} | "
        f"75th {window.p75_bps:.2f} | mode {window.mode_bps:.2f} | "
        f"P(cut) {window.p_cut:.2f}% | P(in range) "
        f"{window.p_in_range:.2f}% | P(hike) {window.p_hike:.2f}% | "
        f"{repricing}"
    )


def _source_lines(report: FedMarketReport) -> list[str]:
    lines: list[str] = []
    for source in report.provenance.sources:
        lines.append(f"Source: {source.name}")
        lines.append(f"Source URL: {source.url}")
        if source.as_of is not None:
            lines.append(f"Source as of: {source.as_of}")
        lines.append(f"License: {source.license_note}")
    return lines


__all__ = ["render_fed_market_text"]
