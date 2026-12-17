"""Macro proxy symbols (DXY and Treasury yields) over a macro provider."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Protocol

from jarvis_ext.data.price import PriceError, PriceQuote, PriceSeries
from jarvis_ext.data.yahoo import YahooChartProvider


@dataclass(frozen=True, slots=True)
class MacroSpec:
    yahoo_symbol: str | None
    kind: str
    unit: str
    tenor: str | None = None
    fred_series: str | None = None
    instrument: str | None = None
    yahoo_instrument: str | None = None


MACRO_SYMBOLS: dict[str, MacroSpec] = {
    "DXY": MacroSpec(
        "DX-Y.NYB",
        "dollar_index",
        "index",
        instrument="US Dollar Index proxy",
    ),
    "US2Y": MacroSpec(
        "2YY=F",
        "yield",
        "percent",
        "2y",
        fred_series="DGS2",
        instrument="2-year Treasury constant maturity",
        yahoo_instrument="2-year T-note yield futures",
    ),
    "US5Y": MacroSpec(
        "^FVX",
        "yield",
        "percent",
        "5y",
        fred_series="DGS5",
        instrument="5-year Treasury constant maturity",
    ),
    "US10Y": MacroSpec(
        "^TNX",
        "yield",
        "percent",
        "10y",
        fred_series="DGS10",
        instrument="10-year Treasury constant maturity",
    ),
    "US30Y": MacroSpec(
        "^TYX",
        "yield",
        "percent",
        "30y",
        fred_series="DGS30",
        instrument="30-year Treasury constant maturity",
    ),
    "US13W": MacroSpec(
        "^IRX",
        "yield",
        "percent",
        "13w",
        fred_series="DTB3",
        instrument="3-month Treasury bill, discount basis",
        yahoo_instrument="13-week Treasury bill",
    ),
    "OIL": MacroSpec(
        None,
        "commodity",
        "usd_per_barrel",
        fred_series="DCOILWTICO",
        instrument="WTI crude oil spot, USD per barrel",
    ),
    "SPX": MacroSpec(
        None,
        "equity_index",
        "index",
        fred_series="SP500",
        instrument="S&P 500 index",
    ),
}

_ALIASES = {
    "DOLLAR": "DXY",
    "USDX": "DXY",
    "DX": "DXY",
    "DX-Y.NYB": "DXY",
    "2Y": "US2Y",
    "DGS2": "US2Y",
    "US2": "US2Y",
    "5Y": "US5Y",
    "FVX": "US5Y",
    "^FVX": "US5Y",
    "DGS5": "US5Y",
    "10Y": "US10Y",
    "TNX": "US10Y",
    "^TNX": "US10Y",
    "US10": "US10Y",
    "DGS10": "US10Y",
    "30Y": "US30Y",
    "TYX": "US30Y",
    "^TYX": "US30Y",
    "DGS30": "US30Y",
    "13W": "US13W",
    "IRX": "US13W",
    "^IRX": "US13W",
    "DTB3": "US13W",
    "WTI": "OIL",
    "DCOILWTICO": "OIL",
    "SP500": "SPX",
    "S&P500": "SPX",
    "^GSPC": "SPX",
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


def _yahoo_target(resolved: str) -> tuple[MacroSpec, str]:
    spec = MACRO_SYMBOLS[resolved]
    if spec.yahoo_symbol is None:
        raise PriceError(f"Yahoo has no proxy for {resolved}.")
    return spec, spec.yahoo_symbol


def macro_meta(
    spec: MacroSpec, resolved: str, *, yahoo: bool = False
) -> dict[str, Any]:
    instrument = spec.yahoo_instrument if yahoo else spec.instrument
    return {
        "macro": resolved,
        "kind": spec.kind,
        "unit": spec.unit,
        "tenor": spec.tenor,
        "instrument": instrument or spec.instrument,
    }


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
    """Map DXY/yield keys to Yahoo symbols and annotate the result."""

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
            extra={**quote.extra, **macro_meta(spec, resolved, yahoo=True)},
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
            meta={**series.meta, **macro_meta(spec, resolved, yahoo=True)},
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


__all__ = [
    "FallbackMacroProvider",
    "MACRO_SYMBOLS",
    "MacroProvider",
    "MacroSpec",
    "YahooMacroProvider",
    "macro_meta",
    "normalize_macro",
]
