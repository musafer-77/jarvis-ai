"""Provider-neutral price data types and validation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

INTERVALS = frozenset(
    {
        "1min",
        "5min",
        "15min",
        "30min",
        "45min",
        "1h",
        "2h",
        "4h",
        "8h",
        "1day",
        "1week",
        "1month",
    }
)
DEFAULT_INTERVAL = "1day"
DEFAULT_OUTPUTSIZE = 30
MAX_OUTPUTSIZE = 5000

_SYMBOL_ALIASES = {
    "GOLD": "XAU/USD",
    "XAU": "XAU/USD",
    "XAUUSD": "XAU/USD",
    "XAG": "XAG/USD",
    "XAGUSD": "XAG/USD",
}
_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{1,10}(?:/[A-Z0-9]{1,10})?$")
_PAIR_PATTERN = re.compile(r"^[A-Z]{6}$")


class PriceError(RuntimeError):
    """A credential-safe price data error."""


@dataclass(frozen=True, slots=True)
class PriceQuote:
    symbol: str
    price: float
    source: str
    fetched_at: str
    name: str | None = None
    currency: str | None = None
    change: float | None = None
    percent_change: float | None = None
    is_market_open: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PriceBar:
    datetime: str
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None


@dataclass(frozen=True, slots=True)
class PriceSeries:
    symbol: str
    interval: str
    source: str
    fetched_at: str
    bars: tuple[PriceBar, ...]
    meta: dict[str, Any] = field(default_factory=dict)


class PriceProvider(Protocol):
    name: str

    def price(self, symbol: str) -> float: ...

    def quote(self, symbol: str) -> PriceQuote: ...

    def time_series(
        self,
        symbol: str,
        *,
        interval: str = DEFAULT_INTERVAL,
        outputsize: int = DEFAULT_OUTPUTSIZE,
    ) -> PriceSeries: ...

    def health(self) -> bool: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_symbol(value: Any) -> str:
    text = value.strip().upper() if isinstance(value, str) else ""
    if not text:
        raise ValueError("symbol is required, for example XAU/USD.")
    text = _SYMBOL_ALIASES.get(text, text)
    if _PAIR_PATTERN.fullmatch(text):
        text = f"{text[:3]}/{text[3:]}"
    if not _SYMBOL_PATTERN.fullmatch(text):
        raise ValueError("symbol must look like XAU/USD, XAUUSD or GOLD.")
    return text


def validate_interval(value: Any) -> str:
    text = value.strip().lower() if isinstance(value, str) else ""
    if text not in INTERVALS:
        raise ValueError(
            "interval must be one of: " + ", ".join(sorted(INTERVALS)) + "."
        )
    return text


def validate_outputsize(value: Any) -> int:
    if value is None:
        return DEFAULT_OUTPUTSIZE
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"outputsize must be an integer from 1 to {MAX_OUTPUTSIZE}.")
    if not 1 <= value <= MAX_OUTPUTSIZE:
        raise ValueError(f"outputsize must be between 1 and {MAX_OUTPUTSIZE}.")
    return value


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def validate_price(value: float, *, label: str = "price") -> float:
    if not math.isfinite(value) or value <= 0:
        raise PriceError(f"{label} must be a positive finite number.")
    return value


def validate_quote(quote: PriceQuote) -> PriceQuote:
    validate_price(quote.price, label=f"price for {quote.symbol}")
    return quote


def validate_series(series: PriceSeries) -> PriceSeries:
    if not series.bars:
        raise PriceError(f"no bars were returned for {series.symbol}.")
    for bar in series.bars:
        validate_price(bar.open, label=f"open for {series.symbol}")
        validate_price(bar.high, label=f"high for {series.symbol}")
        validate_price(bar.low, label=f"low for {series.symbol}")
        validate_price(bar.close, label=f"close for {series.symbol}")
        if bar.high < bar.low:
            raise PriceError(f"high is below low for {series.symbol}.")
    return series


def validate_macro_value(value: float, *, label: str = "macro value") -> float:
    if not math.isfinite(value):
        raise PriceError(f"{label} must be a finite number.")
    return value


def validate_macro_quote(quote: PriceQuote) -> PriceQuote:
    validate_macro_value(quote.price, label=f"value for {quote.symbol}")
    return quote


def validate_macro_series(series: PriceSeries) -> PriceSeries:
    if not series.bars:
        raise PriceError(f"no bars were returned for {series.symbol}.")
    for bar in series.bars:
        validate_macro_value(bar.open, label=f"open for {series.symbol}")
        validate_macro_value(bar.high, label=f"high for {series.symbol}")
        validate_macro_value(bar.low, label=f"low for {series.symbol}")
        validate_macro_value(bar.close, label=f"close for {series.symbol}")
        if bar.high < bar.low:
            raise PriceError(f"high is below low for {series.symbol}.")
    return series


__all__ = [
    "DEFAULT_INTERVAL",
    "DEFAULT_OUTPUTSIZE",
    "INTERVALS",
    "MAX_OUTPUTSIZE",
    "PriceBar",
    "PriceError",
    "PriceProvider",
    "PriceQuote",
    "PriceSeries",
    "normalize_symbol",
    "to_float",
    "utc_now",
    "validate_interval",
    "validate_macro_quote",
    "validate_macro_series",
    "validate_macro_value",
    "validate_outputsize",
    "validate_price",
    "validate_quote",
    "validate_series",
]
