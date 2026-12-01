"""Macro proxy symbols (DXY and Treasury yields) over a macro provider."""

from __future__ import annotations

from typing import Protocol

from jarvis_ext.data.price import PriceQuote, PriceSeries
from jarvis_ext.data.yahoo import YahooChartProvider

MACRO_SYMBOLS: dict[str, tuple[str, str, str, str | None]] = {
    "DXY": ("DX-Y.NYB", "dollar_index", "index", None),
    "US10Y": ("^TNX", "yield", "percent", "10y"),
    "US30Y": ("^TYX", "yield", "percent", "30y"),
    "US5Y": ("^FVX", "yield", "percent", "5y"),
    "US13W": ("^IRX", "yield", "percent", "13w"),
}

_ALIASES = {
    "DOLLAR": "DXY",
    "USDX": "DXY",
    "DX": "DXY",
    "DX-Y.NYB": "DXY",
    "10Y": "US10Y",
    "TNX": "US10Y",
    "^TNX": "US10Y",
    "US10": "US10Y",
    "30Y": "US30Y",
    "TYX": "US30Y",
    "^TYX": "US30Y",
    "5Y": "US5Y",
    "FVX": "US5Y",
    "^FVX": "US5Y",
    "13W": "US13W",
    "IRX": "US13W",
    "^IRX": "US13W",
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

    name = "yahoo"

    def __init__(self, *, provider: YahooChartProvider | None = None) -> None:
        self._provider = provider or YahooChartProvider()

    def close(self) -> None:
        self._provider.close()

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        symbol, kind, unit, tenor = MACRO_SYMBOLS[resolved]
        quote = self._provider.quote(symbol)
        return PriceQuote(
            symbol=resolved,
            price=quote.price,
            source=self.name,
            fetched_at=quote.fetched_at,
            name=quote.name,
            currency=quote.currency,
            change=quote.change,
            percent_change=quote.percent_change,
            is_market_open=quote.is_market_open,
            extra={
                **quote.extra,
                "macro": resolved,
                "kind": kind,
                "unit": unit,
                "tenor": tenor,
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
        symbol, kind, unit, tenor = MACRO_SYMBOLS[resolved]
        series = self._provider.time_series(
            symbol, range_=range_, interval=interval
        )
        return PriceSeries(
            symbol=resolved,
            interval=series.interval,
            source=self.name,
            fetched_at=series.fetched_at,
            bars=series.bars,
            meta={
                **series.meta,
                "macro": resolved,
                "kind": kind,
                "unit": unit,
                "tenor": tenor,
            },
        )

    def health(self) -> bool:
        return self._provider.health()


__all__ = ["MACRO_SYMBOLS", "MacroProvider", "YahooMacroProvider", "normalize_macro"]
