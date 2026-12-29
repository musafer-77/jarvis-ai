"""Text rendering for cached daily OHLC context."""

from __future__ import annotations

from jarvis_ext.intel.types import DataState
from jarvis_ext.ohlc.types import (
    MISSING_OHLC_WARNING,
    OHLC_LICENSE_NOTE,
    OHLC_SCOPE_CAVEAT,
    OHLC_SOURCE,
    OHLC_SOURCE_URL,
    OhlcContext,
)

_RECENT_BAR_COUNT = 5


def render_ohlc_text(context: OhlcContext | None) -> str:
    lines = ["Daily OHLC (cached context)"]
    if context is None:
        lines.append("State: missing")
        lines.append(f"Warning: {MISSING_OHLC_WARNING}")
        _source_lines(lines)
        lines.append(f"Context only: {OHLC_SCOPE_CAVEAT}")
        return "\n".join(lines) + "\n"
    if context.state in (DataState.ERROR, DataState.MISSING):
        lines.append(f"State: {context.state.value} | fetched {context.fetched_at}")
        lines.append("No numeric values are shown for this state.")
        for warning in context.warnings:
            lines.append(f"Warning: {warning}")
        _source_lines(lines)
        lines.append(f"Context only: {OHLC_SCOPE_CAVEAT}")
        return "\n".join(lines) + "\n"
    lines.append(
        f"Symbol: {context.symbol} | interval: {context.interval} | state "
        f"{context.state.value} | fetched {context.fetched_at} | saved "
        f"{context.saved_at or 'n/a'}"
    )
    lines.append(
        f"Bars: {len(context.bars)} | last bar {context.last_bar_at} | "
        f"source {context.source}"
    )
    last = context.bars[-1]
    volume = (
        f" | volume {last.volume:.0f}" if last.volume is not None else ""
    )
    lines.append(
        f"Latest: open {last.open:.2f} | high {last.high:.2f} | low "
        f"{last.low:.2f} | close {last.close:.2f}{volume}"
    )
    lines.append(
        f"Recent bars (oldest to newest, last {_RECENT_BAR_COUNT}):"
    )
    for bar in context.bars[-_RECENT_BAR_COUNT:]:
        bar_volume = (
            f" | volume {bar.volume:.0f}"
            if bar.volume is not None
            else ""
        )
        lines.append(
            f"  {bar.datetime} | open {bar.open:.2f} | high "
            f"{bar.high:.2f} | low {bar.low:.2f} | close "
            f"{bar.close:.2f}{bar_volume}"
        )
    for warning in context.warnings:
        lines.append(f"Warning: {warning}")
    _source_lines(lines)
    lines.append(f"Context only: {OHLC_SCOPE_CAVEAT}")
    return "\n".join(lines) + "\n"


def _source_lines(lines: list[str]) -> None:
    lines.append(f"Source: {OHLC_SOURCE}")
    lines.append(f"Source URL: {OHLC_SOURCE_URL}")
    lines.append(f"License: {OHLC_LICENSE_NOTE}")


__all__ = ["render_ohlc_text"]
