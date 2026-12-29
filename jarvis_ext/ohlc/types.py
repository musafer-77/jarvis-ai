"""Validated types for cached daily OHLC context."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from jarvis_ext.data.price import PriceBar
from jarvis_ext.intel.types import DataState

OHLC_CACHE_VERSION = 1
OHLC_SYMBOL = "XAU/USD"
OHLC_INTERVAL = "1day"
OHLC_DEFAULT_OUTPUTSIZE = 250
OHLC_MAX_OUTPUTSIZE = 500
OHLC_DEFAULT_STALE_AFTER_DAYS = 5
DEFAULT_OUTPUTSIZE = OHLC_DEFAULT_OUTPUTSIZE
MAX_OUTPUTSIZE = OHLC_MAX_OUTPUTSIZE
DEFAULT_STALE_AFTER_DAYS = OHLC_DEFAULT_STALE_AFTER_DAYS
OHLC_SOURCE = "Twelve Data /time_series"
OHLC_SOURCE_URL = "https://twelvedata.com"
OHLC_LICENSE_NOTE = (
    "Twelve Data market data via the existing JARVIS free-tier "
    "/time_series adapter; bounded local-only cache (<=500 daily bars), "
    "not redistributed."
)
OHLC_SCOPE_CAVEAT = (
    "Cached daily OHLC chart context only; not a decision input and not "
    "trading advice."
)
MISSING_OHLC_WARNING = (
    "No cached daily OHLC; run `jarvis ohlc --refresh --save`."
)
_SUPPORTED_STATES = (
    DataState.OK,
    DataState.STALE,
    DataState.ERROR,
)


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _datetime_text(value: object, name: str) -> str:
    text = _text(value, name).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be an ISO datetime.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _state(value: object) -> DataState:
    if isinstance(value, DataState):
        return value
    if not isinstance(value, str):
        raise ValueError("state must be a data state.")
    try:
        return DataState(value)
    except ValueError:
        raise ValueError(f"unknown data state: {value}") from None


def _warning_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise ValueError("warnings must be a tuple.")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError("warnings must contain non-empty strings.")
    return value


def _positive_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a positive finite number.")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{name} must be a positive finite number.")
    return number


def _volume_number(value: object, name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a non-negative finite number.")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a non-negative finite number.")
    return number


def parse_bar_timestamp(value: object, name: str = "datetime") -> datetime:
    text = _text(value, name).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{name} must be an ISO date or datetime."
        ) from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _bar(
    datetime_value: object,
    open_value: object,
    high_value: object,
    low_value: object,
    close_value: object,
    volume_value: object,
) -> PriceBar:
    moment = _text(datetime_value, "datetime")
    parse_bar_timestamp(moment, "datetime")
    open_price = _positive_number(open_value, "open")
    high_price = _positive_number(high_value, "high")
    low_price = _positive_number(low_value, "low")
    close_price = _positive_number(close_value, "close")
    volume = _volume_number(volume_value, "volume")
    if high_price < low_price:
        raise ValueError("bar high must be at least low.")
    if high_price < max(open_price, close_price):
        raise ValueError("bar high must be at least open and close.")
    if low_price > min(open_price, close_price):
        raise ValueError("bar low must be at most open and close.")
    return PriceBar(
        datetime=moment,
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
    )


def bar_to_dict(bar: PriceBar) -> dict[str, object]:
    return {
        "datetime": bar.datetime,
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def bar_from_dict(value: object) -> PriceBar:
    if not isinstance(value, dict):
        raise ValueError("OHLC bar must be a JSON object.")
    return _bar(
        value.get("datetime"),
        value.get("open"),
        value.get("high"),
        value.get("low"),
        value.get("close"),
        value.get("volume"),
    )


def normalize_bars(bars: Iterable[PriceBar]) -> tuple[PriceBar, ...]:
    if isinstance(bars, (str, bytes)):
        raise ValueError("daily OHLC bars must be a sequence of PriceBar.")
    items = list(bars)
    if not items:
        raise ValueError("daily OHLC requires at least one bar.")
    if len(items) > OHLC_MAX_OUTPUTSIZE:
        raise ValueError(
            f"daily OHLC supports at most {OHLC_MAX_OUTPUTSIZE} bars."
        )
    validated: list[PriceBar] = []
    for item in items:
        if not isinstance(item, PriceBar):
            raise ValueError("daily OHLC bars must be PriceBar values.")
        validated.append(
            _bar(
                item.datetime,
                item.open,
                item.high,
                item.low,
                item.close,
                item.volume,
            )
        )
    validated.sort(key=lambda bar: parse_bar_timestamp(bar.datetime))
    stamps = [parse_bar_timestamp(bar.datetime) for bar in validated]
    if len(set(stamps)) != len(stamps):
        raise ValueError("daily OHLC bars must have unique timestamps.")
    return tuple(validated)


def validate_stored_bars(bars: tuple[PriceBar, ...]) -> None:
    if not bars:
        raise ValueError("ok OHLC context requires bars.")
    if len(bars) > OHLC_MAX_OUTPUTSIZE:
        raise ValueError(
            f"daily OHLC supports at most {OHLC_MAX_OUTPUTSIZE} bars."
        )
    previous: datetime | None = None
    for item in bars:
        if not isinstance(item, PriceBar):
            raise ValueError("daily OHLC bars must be PriceBar values.")
        checked = _bar(
            item.datetime,
            item.open,
            item.high,
            item.low,
            item.close,
            item.volume,
        )
        stamp = parse_bar_timestamp(checked.datetime)
        if previous is not None and stamp <= previous:
            raise ValueError(
                "daily OHLC bars must be unique and sorted by timestamp."
            )
        previous = stamp


@dataclass(frozen=True, slots=True)
class OhlcContext:
    symbol: str
    interval: str
    source: str
    source_url: str
    bars: tuple[PriceBar, ...]
    fetched_at: str
    state: DataState
    saved_at: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if _text(self.symbol, "symbol") != OHLC_SYMBOL:
            raise ValueError(f"OHLC symbol must be {OHLC_SYMBOL}.")
        if _text(self.interval, "interval") != OHLC_INTERVAL:
            raise ValueError(f"OHLC interval must be {OHLC_INTERVAL}.")
        _text(self.source, "source")
        _text(self.source_url, "source_url")
        _datetime_text(self.fetched_at, "fetched_at")
        if self.saved_at is not None:
            _datetime_text(self.saved_at, "saved_at")
        state = _state(self.state)
        if state not in _SUPPORTED_STATES:
            raise ValueError("OHLC state must be ok, stale, or error.")
        if not isinstance(self.bars, tuple):
            raise ValueError("bars must be a tuple.")
        _warning_tuple(self.warnings)
        if state in (DataState.OK, DataState.STALE):
            validate_stored_bars(self.bars)
            return
        if self.bars:
            raise ValueError(f"{state.value} OHLC context must omit bars.")
        if not self.warnings:
            raise ValueError(
                f"{state.value} OHLC context requires a warning."
            )

    @property
    def last_bar_at(self) -> str | None:
        return self.bars[-1].datetime if self.bars else None

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "source": self.source,
            "source_url": self.source_url,
            "state": self.state.value,
            "fetched_at": self.fetched_at,
            "saved_at": self.saved_at,
            "last_bar_at": self.last_bar_at,
            "bar_count": len(self.bars),
            "bars": [bar_to_dict(bar) for bar in self.bars],
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "OhlcContext":
        if not isinstance(value, dict):
            raise ValueError("OHLC context must be a JSON object.")
        raw_bars = value.get("bars")
        if not isinstance(raw_bars, list):
            raise ValueError("OHLC bars must be a list.")
        raw_warnings = value.get("warnings", [])
        if not isinstance(raw_warnings, list):
            raise ValueError("warnings must be a list.")
        saved_at = value.get("saved_at")
        return cls(
            symbol=_text(value.get("symbol"), "symbol"),
            interval=_text(value.get("interval"), "interval"),
            source=_text(value.get("source"), "source"),
            source_url=_text(value.get("source_url"), "source_url"),
            bars=tuple(bar_from_dict(item) for item in raw_bars),
            fetched_at=_datetime_text(value.get("fetched_at"), "fetched_at"),
            state=_state(value.get("state")),
            saved_at=(
                _datetime_text(saved_at, "saved_at")
                if saved_at is not None
                else None
            ),
            warnings=tuple(_text(item, "warning") for item in raw_warnings),
        )


@dataclass(frozen=True, slots=True)
class OhlcCacheRecord:
    version: int
    saved_at: str
    context: OhlcContext

    def __post_init__(self) -> None:
        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise ValueError("OHLC cache version must be an integer.")
        if self.version != OHLC_CACHE_VERSION:
            raise ValueError(f"unsupported OHLC cache version: {self.version}")
        _datetime_text(self.saved_at, "saved_at")
        if not isinstance(self.context, OhlcContext):
            raise ValueError(
                "OHLC cache context must be an OhlcContext value."
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "context": self.context.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: object) -> "OhlcCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("OHLC cache must be a JSON object.")
        version = value.get("version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("OHLC cache version must be an integer.")
        if version != OHLC_CACHE_VERSION:
            raise ValueError(f"unsupported OHLC cache version: {version}")
        section = value.get("context")
        if not isinstance(section, dict):
            raise ValueError("OHLC cache context must be an object.")
        return cls(
            version=version,
            saved_at=_datetime_text(value.get("saved_at"), "saved_at"),
            context=OhlcContext.from_dict(section),
        )


__all__ = [
    "DEFAULT_OUTPUTSIZE",
    "DEFAULT_STALE_AFTER_DAYS",
    "MAX_OUTPUTSIZE",
    "MISSING_OHLC_WARNING",
    "OHLC_CACHE_VERSION",
    "OHLC_DEFAULT_OUTPUTSIZE",
    "OHLC_DEFAULT_STALE_AFTER_DAYS",
    "OHLC_INTERVAL",
    "OHLC_LICENSE_NOTE",
    "OHLC_MAX_OUTPUTSIZE",
    "OHLC_SCOPE_CAVEAT",
    "OHLC_SOURCE",
    "OHLC_SOURCE_URL",
    "OHLC_SYMBOL",
    "OhlcCacheRecord",
    "OhlcContext",
    "bar_from_dict",
    "bar_to_dict",
    "normalize_bars",
    "parse_bar_timestamp",
    "validate_stored_bars",
]
