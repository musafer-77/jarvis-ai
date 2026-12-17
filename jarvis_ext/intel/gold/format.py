"""Text rendering for gold intelligence context."""

from __future__ import annotations

from jarvis_ext.intel.gold.service import (
    MISSING_CB_WARNING,
    MISSING_CROSS_WARNING,
    MISSING_DRIVERS_WARNING,
)
from jarvis_ext.intel.types import (
    CbMover,
    CbReserves,
    CrossCurrencyGold,
    DataState,
    GoldContextReport,
    GoldDriver,
)

_NUMERIC_STATES = (DataState.OK, DataState.STALE)


def render_gold_text(report: GoldContextReport) -> str:
    section = report.cb_reserves
    provenance_warnings = report.provenance.warnings
    lines = ["Gold intelligence context"]
    if section is None:
        if MISSING_CB_WARNING in provenance_warnings:
            lines.append("Central-bank reserves (IMF IRFCL): missing")
            lines.append(f"Warning: {MISSING_CB_WARNING}")
    else:
        lines.extend(_cb_lines(section))
    if report.cross_currency:
        lines.extend(_cross_lines(report.cross_currency))
    elif MISSING_CROSS_WARNING in provenance_warnings:
        lines.append("Cross-currency gold (daily): missing")
        lines.append(f"Warning: {MISSING_CROSS_WARNING}")
    if report.drivers:
        lines.extend(_driver_lines(report.drivers))
    elif MISSING_DRIVERS_WARNING in provenance_warnings:
        lines.append("Gold market drivers (30-observation correlations): missing")
        lines.append(f"Warning: {MISSING_DRIVERS_WARNING}")
    if not lines[1:]:
        for warning in provenance_warnings:
            lines.append(f"Warning: {warning}")
    lines.append("Context only; not a decision input.")
    return "\n".join(lines) + "\n"


def _cb_lines(section: CbReserves) -> list[str]:
    if section.state not in _NUMERIC_STATES:
        lines = [
            "Central-bank reserves (IMF IRFCL)",
            f"State: {section.state.value} | fetched {section.fetched_at}",
            "No numeric values are shown for this state.",
        ]
        for warning in section.warnings:
            lines.append(f"Warning: {warning}")
        lines.append(f"Source: {section.source}")
        lines.append(f"Source URL: {section.source_url}")
        lines.append(f"Methodology: {section.methodology_version}")
        lines.append(
            "Context only: monthly official IMF data, published with a lag; "
            "not a decision input."
        )
        return lines
    lines = ["Central-bank reserves (IMF IRFCL)"]
    lines.extend(_numeric_lines(section))
    for warning in section.warnings:
        lines.append(f"Warning: {warning}")
    lines.append(f"Source: {section.source}")
    lines.append(f"Source URL: {section.source_url}")
    lines.append(f"Methodology: {section.methodology_version}")
    lines.append(
        "Context only: monthly official IMF data, published with a lag; "
        "not a decision input."
    )
    return lines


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


def _cross_lines(entries: tuple[CrossCurrencyGold, ...]) -> list[str]:
    lines = ["Cross-currency gold (daily; ECB reference FX)"]
    for entry in entries:
        if entry.state in _NUMERIC_STATES:
            lines.append(
                f"  {entry.pair}: {entry.value:,.2f} ({entry.state.value}) | "
                f"XAU/USD {entry.gold_usd:,.2f} {entry.gold_date} | "
                f"{entry.fx_pair} {entry.fx_rate:,.6f} "
                f"{entry.fx_orientation} {entry.fx_date}"
            )
        else:
            lines.append(
                f"  {entry.pair}: state {entry.state.value} "
                "(no numeric values)"
            )
        for warning in entry.warnings:
            lines.append(f"    Warning: {warning}")
    first = entries[0]
    lines.append(f"Source: {first.gold_source}; {first.fx_source}")
    lines.append(
        "Methodology: gold USD close converted using daily ECB reference "
        f"rates ({first.methodology_version}); stale FX threshold 3 days."
    )
    lines.append("Derived cross-currency values are calculations by JARVIS.")
    return lines


def _driver_lines(drivers: tuple[GoldDriver, ...]) -> list[str]:
    lines = ["Gold market drivers (30 paired daily return observations)"]
    for driver in drivers:
        if driver.state is DataState.OK:
            lines.append(
                f"  {driver.symbol} ({driver.label}): {driver.value:g} | "
                f"change {driver.change_pct:+.2f}% | "
                f"corr_30d {driver.correlation_30d:+.4f} | "
                f"n={driver.observations} | as of {driver.as_of} | ok"
            )
        else:
            lines.append(
                f"  {driver.symbol} ({driver.label}): state "
                f"{driver.state.value} (no numeric values)"
            )
        for warning in driver.warnings:
            lines.append(f"    Warning: {warning}")
    first = drivers[0]
    lines.append(f"Methodology: {first.methodology_version}; Pearson "
                 "correlation over paired daily percent-change returns; "
                 "descriptive context, not causation.")
    return lines


__all__ = ["render_gold_text"]
