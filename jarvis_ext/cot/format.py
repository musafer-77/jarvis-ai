"""Text rendering for CFTC COT context."""

from __future__ import annotations

from jarvis_ext.cot.types import CotContext


def render_cot_text(context: CotContext) -> str:
    lines = [
        f"CFTC COT - {context.symbol} ({context.market})",
        (
            f"As of {context.report_date} | lag {context.lag_days}d | "
            f"fetched {context.fetched_at}"
        ),
        f"Open interest: {_int(context.open_interest)} contracts",
        (
            "Non-commercial: "
            f"long {_int(context.noncommercial_long)} | "
            f"short {_int(context.noncommercial_short)} | "
            f"spread {_int(context.noncommercial_spread)} | "
            f"net {_signed(context.noncommercial_net)} "
            f"({context.noncommercial_net_pct_open_interest:+.2f}% OI)"
        ),
        (
            "Weekly change: "
            f"net {_signed_change(context.noncommercial_net_change)} | "
            f"OI {_signed_change(context.open_interest_change)} | "
            f"long {_signed_change(context.noncommercial_long_change)} | "
            f"short {_signed_change(context.noncommercial_short_change)}"
        ),
        (
            "Commercial net: "
            f"{_signed(context.commercial_net)} "
            f"({_signed_change(context.commercial_net_change)} w/w)"
        ),
        (
            "Non-reportable net: "
            f"{_signed(context.nonreportable_net)} "
            f"({_signed_change(context.nonreportable_net_change)} w/w)"
        ),
        (
            "Long/short ratio: "
            f"{context.noncommercial_long_short_ratio:.2f}"
            if context.noncommercial_long_short_ratio is not None
            else "Long/short ratio: unavailable"
        ),
        f"Source: {context.source} ({context.contract_code})",
        f"Source URL: {context.source_url}",
    ]
    for warning in context.warnings:
        lines.append(f"Warning: {warning}")
    lines.append(
        "Context only: weekly positions as of Tuesday, released Friday. "
        "Not a decision input."
    )
    return "\n".join(lines) + "\n"


def _int(value: int) -> str:
    return f"{value:,}"


def _signed(value: int) -> str:
    return f"{value:+,}"


def _signed_change(value: int | None) -> str:
    return "n/a" if value is None else f"{value:+,}"


__all__ = ["render_cot_text"]
