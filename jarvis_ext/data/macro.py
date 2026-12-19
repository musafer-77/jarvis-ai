"""Macro proxy symbols (DXY, Treasury yields, WTI) over a macro provider."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping, Protocol, Sequence

from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
    utc_now,
    validate_macro_quote,
    validate_macro_series,
)
from jarvis_ext.data.yahoo import YahooChartProvider

_YAHOO_SOURCE_URL = "https://finance.yahoo.com/quote/DX-Y.NYB/"
_DAILY_INTERVALS = frozenset({"1d", "1day"})
_RANGE_DAYS = {
    "1d": 10,
    "5d": 10,
    "1w": 14,
    "1mo": 35,
    "3mo": 100,
    "6mo": 190,
    "1y": 370,
    "2y": 740,
    "5y": 1830,
    "10y": 3650,
}


@dataclass(frozen=True, slots=True)
class MacroSpec:
    yahoo_symbol: str | None
    kind: str
    unit: str
    tenor: str | None = None
    instrument: str | None = None
    h15_series: str | None = None
    treasury_dataset: str | None = None
    treasury_column: str | None = None
    treasury_instrument: str | None = None
    eia_series: str | None = None


MACRO_SYMBOLS: dict[str, MacroSpec] = {
    "DXY": MacroSpec(
        "DX-Y.NYB",
        "dollar_index",
        "index",
        instrument="US Dollar Index proxy",
    ),
    "US2Y": MacroSpec(
        None,
        "yield",
        "percent",
        "2y",
        instrument="2-year Treasury constant maturity",
        h15_series="RIFLGFCY02_N.B",
        treasury_dataset="daily_treasury_yield_curve",
        treasury_column="2 Yr",
    ),
    "US5Y": MacroSpec(
        None,
        "yield",
        "percent",
        "5y",
        instrument="5-year Treasury constant maturity",
        h15_series="RIFLGFCY05_N.B",
        treasury_dataset="daily_treasury_yield_curve",
        treasury_column="5 Yr",
    ),
    "US10Y": MacroSpec(
        None,
        "yield",
        "percent",
        "10y",
        instrument="10-year Treasury constant maturity",
        h15_series="RIFLGFCY10_N.B",
        treasury_dataset="daily_treasury_yield_curve",
        treasury_column="10 Yr",
    ),
    "US30Y": MacroSpec(
        None,
        "yield",
        "percent",
        "30y",
        instrument="30-year Treasury constant maturity",
        h15_series="RIFLGFCY30_N.B",
        treasury_dataset="daily_treasury_yield_curve",
        treasury_column="30 Yr",
    ),
    "US13W": MacroSpec(
        None,
        "yield",
        "percent",
        "13w",
        instrument="3-month Treasury bill, secondary-market discount basis",
        h15_series="RIFSGFSM03_N.B",
        treasury_dataset="daily_treasury_bill_rates",
        treasury_column="13 WEEKS BANK DISCOUNT",
        treasury_instrument="13-week Treasury bill, bank discount basis",
    ),
    "OIL": MacroSpec(
        None,
        "commodity",
        "usd_per_barrel",
        instrument="WTI crude oil spot, USD per barrel",
        eia_series="PET.RWTC.D",
    ),
}

_ALIASES = {
    "DOLLAR": "DXY",
    "USDX": "DXY",
    "DX": "DXY",
    "DX-Y.NYB": "DXY",
    "2Y": "US2Y",
    "US2": "US2Y",
    "5Y": "US5Y",
    "US5": "US5Y",
    "10Y": "US10Y",
    "US10": "US10Y",
    "30Y": "US30Y",
    "US30": "US30Y",
    "13W": "US13W",
    "WTI": "OIL",
}


def normalize_macro(value: object) -> str:
    text = value.strip().upper() if isinstance(value, str) else ""
    if not text:
        raise ValueError("macro symbol is required, for example DXY or US10Y.")
    key = _ALIASES.get(text, text)
    if key not in MACRO_SYMBOLS:
        raise ValueError(
            "macro symbol must be one of: " + ", ".join(sorted(MACRO_SYMBOLS)) + "."
        )
    return key


def macro_range_start(range_: str, *, today: date | None = None) -> date:
    text = range_.strip().lower() if isinstance(range_, str) else ""
    if text in {"max", "all"}:
        return date(1900, 1, 1)
    days = _RANGE_DAYS.get(text)
    if days is None:
        allowed = ", ".join(sorted(_RANGE_DAYS))
        raise ValueError(f"range must be one of: {allowed}, max.")
    current = today or datetime.now(timezone.utc).date()
    return current - timedelta(days=days)


def macro_daily_interval(interval: str) -> str:
    text = interval.strip().lower() if isinstance(interval, str) else ""
    if text not in _DAILY_INTERVALS:
        raise ValueError("Macro data is daily; interval must be 1d or 1day.")
    return "1day"


def macro_meta(
    spec: MacroSpec,
    resolved: str,
    *,
    instrument: str | None = None,
    source_url: str | None = None,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "macro": resolved,
        "kind": spec.kind,
        "unit": spec.unit,
        "tenor": spec.tenor,
        "instrument": instrument or spec.instrument,
    }
    if source_url is not None:
        metadata["source_url"] = source_url
    return metadata


def macro_quote_from_points(
    symbol: str,
    points: Sequence[tuple[str, float]],
    *,
    source: str,
    name: str,
    metadata: Mapping[str, Any] | None = None,
) -> PriceQuote:
    if not points:
        raise PriceError(f"No usable macro observations for {symbol}.")
    latest_date, latest_value = points[-1]
    previous_value = points[-2][1] if len(points) > 1 else None
    change = latest_value - previous_value if previous_value is not None else None
    percent_change = (
        change / previous_value * 100.0
        if change is not None and previous_value is not None and previous_value > 0
        else None
    )
    extra = {
        **(metadata or {}),
        "as_of": latest_date,
        "previous_close": previous_value,
    }
    quote = PriceQuote(
        symbol=symbol,
        price=latest_value,
        source=source,
        fetched_at=utc_now(),
        name=name,
        change=change,
        percent_change=percent_change,
        extra=extra,
    )
    return validate_macro_quote(quote)


def macro_series_from_points(
    symbol: str,
    points: Sequence[tuple[str, float]],
    *,
    source: str,
    range_: str,
    interval: str,
    metadata: Mapping[str, Any] | None = None,
) -> PriceSeries:
    canonical = macro_daily_interval(interval)
    if not points:
        raise PriceError(f"No usable macro observations for {symbol}.")
    bars = tuple(
        PriceBar(
            datetime=moment,
            open=value,
            high=value,
            low=value,
            close=value,
            volume=None,
        )
        for moment, value in points
    )
    series = PriceSeries(
        symbol=symbol,
        interval=canonical,
        source=source,
        fetched_at=utc_now(),
        bars=bars,
        meta={
            "range": range_,
            "as_of": points[-1][0],
            **(metadata or {}),
        },
    )
    return validate_macro_series(series)


def _yahoo_target(resolved: str) -> tuple[MacroSpec, str]:
    spec = MACRO_SYMBOLS[resolved]
    if spec.yahoo_symbol is None:
        raise PriceError(f"Yahoo has no proxy for {resolved}.")
    return spec, spec.yahoo_symbol


class MacroProvider(Protocol):
    name: str

    def quote(self, key: str) -> PriceQuote: ...

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries: ...

    def health(self) -> bool: ...


class YahooMacroProvider:
    """Map the DXY key to its accepted-risk Yahoo proxy."""

    name = "yahoo_macro"

    def __init__(self, *, provider: YahooChartProvider | None = None) -> None:
        self._provider = provider or YahooChartProvider()

    def close(self) -> None:
        self._provider.close()

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec, symbol = _yahoo_target(resolved)
        quote = self._provider.quote(symbol)
        return replace(
            quote,
            symbol=resolved,
            source=self.name,
            extra={
                **quote.extra,
                **macro_meta(spec, resolved),
                "source_url": _YAHOO_SOURCE_URL,
            },
        )

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        resolved = normalize_macro(key)
        spec, symbol = _yahoo_target(resolved)
        series = self._provider.time_series(
            symbol, range_=range_, interval=interval
        )
        return replace(
            series,
            symbol=resolved,
            source=self.name,
            meta={
                **series.meta,
                **macro_meta(spec, resolved),
                "source_url": _YAHOO_SOURCE_URL,
            },
        )

    def health(self) -> bool:
        return self._provider.health()


class FallbackMacroProvider:
    """Try the primary macro provider, then a fallback on data errors."""

    name = "macro_fallback"

    def __init__(
        self, primary: MacroProvider, fallback: MacroProvider
    ) -> None:
        self._primary = primary
        self._fallback = fallback

    def close(self) -> None:
        for provider in (self._primary, self._fallback):
            close = getattr(provider, "close", None)
            if callable(close):
                close()

    def quote(self, key: str) -> PriceQuote:
        try:
            return self._primary.quote(key)
        except PriceError:
            return self._fallback.quote(key)

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        try:
            return self._primary.time_series(
                key, range_=range_, interval=interval
            )
        except PriceError:
            return self._fallback.time_series(
                key, range_=range_, interval=interval
            )

    def health(self) -> bool:
        return self._primary.health() or self._fallback.health()


class RoutedMacroProvider:
    """Route each macro symbol to its configured provider chain."""

    name = "macro_router"

    def __init__(self, routes: Mapping[str, MacroProvider]) -> None:
        self._routes = {
            normalize_macro(key): provider for key, provider in routes.items()
        }

    def _provider(self, key: str) -> tuple[str, MacroProvider]:
        resolved = normalize_macro(key)
        provider = self._routes.get(resolved)
        if provider is None:
            raise PriceError(f"No macro provider is configured for {resolved}.")
        return resolved, provider

    def _unique_providers(self) -> list[MacroProvider]:
        seen: set[int] = set()
        providers: list[MacroProvider] = []
        for provider in self._routes.values():
            identity = id(provider)
            if identity in seen:
                continue
            seen.add(identity)
            providers.append(provider)
        return providers

    def close(self) -> None:
        for provider in self._unique_providers():
            close = getattr(provider, "close", None)
            if callable(close):
                close()

    def quote(self, key: str) -> PriceQuote:
        resolved, provider = self._provider(key)
        return provider.quote(resolved)

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        resolved, provider = self._provider(key)
        return provider.time_series(
            resolved, range_=range_, interval=interval
        )

    def health(self) -> bool:
        return all(provider.health() for provider in self._unique_providers())


__all__ = [
    "FallbackMacroProvider",
    "MACRO_SYMBOLS",
    "MacroProvider",
    "MacroSpec",
    "RoutedMacroProvider",
    "YahooMacroProvider",
    "macro_daily_interval",
    "macro_meta",
    "macro_quote_from_points",
    "macro_range_start",
    "macro_series_from_points",
    "normalize_macro",
]
