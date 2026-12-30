"""Text rendering for cached CME market context."""

from __future__ import annotations

from jarvis_ext.cme.types import (
    CME_DELAY_NOTE,
    CME_LICENSE_NOTE,
    CME_SCOPE_CAVEAT,
    CME_SOURCE,
    CME_SOURCE_URL,
    MISSING_CME_WARNING,
    CmeContext,
)
from jarvis_ext.intel.types import DataState

_GOLD_TERM_ROWS = 4
_FED_MEETING_ROWS = 4
_SOFR_ROWS = 4


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _signed(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.2f}"


def render_cme_text(context: CmeContext | None) -> str:
    lines = ["CME market context (cached, manual)"]
    if context is None:
        lines.append("State: missing")
        lines.append(f"Warning: {MISSING_CME_WARNING}")
    elif context.state is DataState.ERROR:
        lines.append(
            f"State: {context.state.value} | fetched {context.fetched_at}"
        )
        lines.append("No numeric values are shown for this state.")
        for warning in context.warnings:
            lines.append(f"Warning: {warning}")
    else:
        lines.append(
            f"State: {context.state.value} | fetched {context.fetched_at} "
            f"| saved {context.saved_at or 'n/a'}"
        )
        lines.append(
            "Sections: gold="
            + ("ok" if context.gold is not None else "unavailable")
            + " | fedwatch="
            + ("ok" if context.fedwatch is not None else "unavailable")
            + " | sofr_curve="
            + ("ok" if context.sofr_curve is not None else "unavailable")
        )
        if context.gold is not None:
            lines.append("Gold futures (CME):")
            for item in context.gold.symbols:
                front = item.term_structure[0] if item.term_structure else None
                quote = item.quote
                lines.append(
                    f"  {item.symbol} | product {item.product or 'n/a'} | "
                    f"settlement trade date "
                    f"{item.settlement_trade_date or 'n/a'} | front "
                    f"{(front.month if front else 'n/a')} settle "
                    f"{_fmt(front.settle if front else None)} | quote "
                    f"{(quote.quote_code if quote else 'n/a')} last "
                    f"{_fmt(quote.last if quote else None)} | roll "
                    f"{_signed(item.roll_to_next)} | total volume "
                    f"{_fmt(item.total_future_volume, 0)} | total OI "
                    f"{_fmt(item.total_open_interest, 0)}"
                )
                for contract in item.term_structure[:_GOLD_TERM_ROWS]:
                    lines.append(
                        f"    {contract.month} | settle "
                        f"{contract.settle:.2f} | volume "
                        f"{_fmt(contract.volume, 0)} | OI "
                        f"{_fmt(contract.open_interest, 0)}"
                    )
        if context.fedwatch is not None:
            lines.append("FedWatch meetings (single-meeting probabilities):")
            for meeting in context.fedwatch.meetings[:_FED_MEETING_ROWS]:
                repricing = ", ".join(
                    f"{item.window} {_signed(item.change_bp)}bp"
                    for item in meeting.repricing
                )
                lines.append(
                    f"  {meeting.meeting} | as of {meeting.as_of} | top "
                    f"{meeting.top_range} {meeting.top_probability * 100:.2f}% "
                    f"| expected {_fmt(meeting.expected_target_rate_pct)}% | "
                    f"repricing {repricing or 'n/a'}"
                )
        if context.sofr_curve is not None:
            lines.append("SOFR implied rate curve (100 - price):")
            for item in context.sofr_curve.symbols:
                lines.append(f"  {item.symbol}:")
                for contract in item.contracts[:_SOFR_ROWS]:
                    lines.append(
                        f"    {contract.quote_code} | "
                        f"{contract.expiration_month or 'n/a'} | implied "
                        f"{contract.implied_rate_pct:.4f}% | last "
                        f"{_fmt(contract.last)} | prior settle "
                        f"{_fmt(contract.prior_settle)} | volume "
                        f"{_fmt(contract.volume, 0)}"
                    )
        for warning in context.warnings:
            lines.append(f"Warning: {warning}")
    _footer_lines(lines)
    return "\n".join(lines) + "\n"


def _footer_lines(lines: list[str]) -> None:
    lines.append(f"Source: {CME_SOURCE}")
    lines.append(f"Source URL: {CME_SOURCE_URL}")
    lines.append(f"Delay: {CME_DELAY_NOTE}")
    lines.append(f"Terms: {CME_LICENSE_NOTE}")
    lines.append(f"Context only: {CME_SCOPE_CAVEAT}")


__all__ = ["render_cme_text"]
