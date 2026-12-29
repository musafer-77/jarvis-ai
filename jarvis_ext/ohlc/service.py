"""Refresh and validate cached daily OHLC context."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable

from jarvis_ext.data.price import PriceProvider, PriceSeries
from jarvis_ext.intel.types import DataState
from jarvis_ext.ohlc.errors import OhlcProviderError
from jarvis_ext.ohlc.types import (
    OHLC_DEFAULT_OUTPUTSIZE,
    OHLC_DEFAULT_STALE_AFTER_DAYS,
    OHLC_INTERVAL,
    OHLC_MAX_OUTPUTSIZE,
    OHLC_SOURCE,
    OHLC_SOURCE_URL,
    OHLC_SYMBOL,
    OhlcContext,
    normalize_bars,
    parse_bar_timestamp,
)
from jarvis_ext.security.redaction import redact_text

OHLC_STALENESS_WARNING_PREFIX = "OHLC staleness: "
_REQUIRED_PROVIDER = "twelve_data"


def build_ohlc_context(
    series: PriceSeries,
    *,
    fetched_at: datetime | None = None,
    max_bars: int = OHLC_MAX_OUTPUTSIZE,
) -> OhlcContext:
    if not isinstance(series, PriceSeries):
        raise ValueError("daily OHLC requires a PriceSeries value.")
    if series.symbol != OHLC_SYMBOL:
        raise ValueError(f"daily OHLC requires symbol {OHLC_SYMBOL}.")
    if series.interval != OHLC_INTERVAL:
        raise ValueError(f"daily OHLC requires interval {OHLC_INTERVAL}.")
    if series.source != _REQUIRED_PROVIDER:
        raise ValueError(
            "daily OHLC requires the Twelve Data /time_series provider."
        )
    if (
        isinstance(max_bars, bool)
        or not isinstance(max_bars, int)
        or not 1 <= max_bars <= OHLC_MAX_OUTPUTSIZE
    ):
        raise ValueError(
            f"outputsize must be between 1 and {OHLC_MAX_OUTPUTSIZE}."
        )
    bars = normalize_bars(series.bars)
    if len(bars) > max_bars:
        raise ValueError(
            f"daily OHLC returned {len(bars)} bars; limit is {max_bars}."
        )
    stamp = (
        _utc(fetched_at).isoformat(timespec="seconds")
        if fetched_at is not None
        else series.fetched_at
    )
    return OhlcContext(
        symbol=OHLC_SYMBOL,
        interval=OHLC_INTERVAL,
        source=OHLC_SOURCE,
        source_url=OHLC_SOURCE_URL,
        bars=bars,
        fetched_at=stamp,
        state=DataState.OK,
        warnings=(),
    )


def error_ohlc_context(
    message: str,
    *,
    fetched_at: datetime,
) -> OhlcContext:
    stamp = _utc(fetched_at).isoformat(timespec="seconds")
    text = redact_text(" ".join(str(message).split()))
    if not text:
        text = "Daily OHLC is unavailable."
    return OhlcContext(
        symbol=OHLC_SYMBOL,
        interval=OHLC_INTERVAL,
        source=OHLC_SOURCE,
        source_url=OHLC_SOURCE_URL,
        bars=(),
        fetched_at=stamp,
        state=DataState.ERROR,
        warnings=(text,),
    )


def refresh_ohlc_context(
    provider: PriceProvider,
    *,
    outputsize: int = OHLC_DEFAULT_OUTPUTSIZE,
    now: Callable[[], datetime] | None = None,
) -> OhlcContext:
    if (
        isinstance(outputsize, bool)
        or not isinstance(outputsize, int)
        or not 1 <= outputsize <= OHLC_MAX_OUTPUTSIZE
    ):
        raise ValueError(
            f"outputsize must be between 1 and {OHLC_MAX_OUTPUTSIZE}."
        )
    clock = now or (lambda: datetime.now(timezone.utc))
    try:
        series = provider.time_series(
            OHLC_SYMBOL,
            interval=OHLC_INTERVAL,
            outputsize=outputsize,
        )
        return build_ohlc_context(
            series,
            fetched_at=clock(),
            max_bars=outputsize,
        )
    except Exception as exc:
        text = redact_text(" ".join(str(exc).split()))
        raise OhlcProviderError(
            text or "Daily OHLC refresh failed."
        ) from exc


def apply_ohlc_staleness(
    context: OhlcContext,
    *,
    now: datetime,
    stale_after_days: int = OHLC_DEFAULT_STALE_AFTER_DAYS,
) -> OhlcContext:
    if not isinstance(context, OhlcContext):
        raise ValueError("context must be an OhlcContext value.")
    if (
        isinstance(stale_after_days, bool)
        or not isinstance(stale_after_days, int)
        or not 1 <= stale_after_days <= 365
    ):
        raise ValueError("stale_after_days must be between 1 and 365.")
    if context.state not in (DataState.OK, DataState.STALE):
        return context
    current = _utc(now).date()
    base_warnings = tuple(
        warning
        for warning in context.warnings
        if not warning.startswith(OHLC_STALENESS_WARNING_PREFIX)
    )
    last_bar = context.bars[-1]
    last_date = parse_bar_timestamp(last_bar.datetime).date()
    age = (current - last_date).days
    if age > stale_after_days:
        warning = (
            f"{OHLC_STALENESS_WARNING_PREFIX}latest bar {last_bar.datetime} "
            f"is {age} days old (threshold {stale_after_days}d)."
        )
        return replace(
            context,
            state=DataState.STALE,
            warnings=base_warnings + (warning,),
        )
    return replace(
        context,
        state=DataState.OK,
        warnings=base_warnings,
    )


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


__all__ = [
    "OHLC_STALENESS_WARNING_PREFIX",
    "apply_ohlc_staleness",
    "build_ohlc_context",
    "error_ohlc_context",
    "refresh_ohlc_context",
]
