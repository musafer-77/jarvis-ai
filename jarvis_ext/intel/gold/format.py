"""Text rendering for gold intelligence context."""

from __future__ import annotations

from jarvis_ext.intel.types import (
    CbMover,
    CbReserves,
    DataState,
    GoldContextReport,
)

_NUMERIC_STATES = (DataState.OK, DataState.STALE)


def render_gold_text(report: GoldContextReport) -> str:
    section = report.cb_reserves
    lines = ["Gold intelligence context"]
    if section is None:
        lines.append("Central-bank reserves (IMF IRFCL): missing")
        for warning in report.provenance.warnings:
            lines.append(f"Warning: {warning}")
        lines.append("Context only; not a decision input.")
        return "\n".join(lines) + "\n"
    lines.append("Central-bank reserves (IMF IRFCL)")
    if section.state in _NUMERIC_STATES:
        lines.extend(_numeric_lines(section))
    else:
        lines.append(
            f"State: {section.state.value} | fetched {section.fetched_at}"
        )
        lines.append("No numeric values are shown for this state.")
    for warning in section.warnings:
        lines.append(f"Warning: {warning}")
    lines.append(f"Source: {section.source}")
    lines.append(f"Source URL: {section.source_url}")
    lines.append(f"Methodology: {section.methodology_version}")
    lines.append(
        "Context only: monthly official IMF data, published with a lag; "
        "not a decision input."
    )
    return "\n".join(lines) + "\n"


def _numeric_lines(section: CbReserves) -> list[str]:
    lines = [
        f"As of {section.as_of_month} | state {section.state.value} | "
        f"fetched {section.fetched_at}",
        f"Total reported: {section.total_tonnes:,.2f} t across "
        f"{section.holders_count} holders "
        "(sum of each holder's latest report)",
        "Top holders:",
    ]
    for index, holder in enumerate(section.top_holders, start=1):
        if holder.pct_of_reserves is not None:
            detail = (
                f"{holder.pct_of_reserves:.2f}% of reserves "
                f"({holder.pct_as_of_month})"
            )
        else:
            detail = "percent of reserves n/a"
        lines.append(
            f"  {index:>2}. {holder.iso3} {holder.name}: "
            f"{holder.tonnes:,.2f} t ({detail})"
        )
    lines.append("12-month buyers:")
    lines.extend(_mover_lines(section.top_buyers_12m))
    lines.append("12-month sellers:")
    lines.extend(_mover_lines(section.top_sellers_12m))
    return lines


def _mover_lines(movers: tuple[CbMover, ...]) -> list[str]:
    if not movers:
        return ["  none reported"]
    return [
        f"  {mover.iso3} {mover.name}: {mover.delta_tonnes_12m:+,.2f} t "
        f"({mover.from_month} to {mover.to_month})"
        for mover in movers
    ]


__all__ = ["render_gold_text"]
