"""Macro proxy symbols (DXY and Treasury yields) over a macro provider."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Protocol

from jarvis_ext.data.price import PriceQuote, PriceSeries
from jarvis_ext.data.yahoo import YahooChartProvider


@dataclass(frozen=True, slots=True)
class MacroSpec:
    yahoo_symbol: str
    kind: str
    unit: str
    tenor: str | None = None


MACRO_SYMBOLS: dict[str, MacroSpec] = {
    "DXY": MacroSpec("DX-Y.NYB", "dollar_index", "index"),
    "US10Y": MacroSpec("^TNX", "yield", "percent", "10y"),
    "US30Y": MacroSpec("^TYX", "yield", "percent", "30y"),
    "US5Y": MacroSpec("^FVX", "yield", "percent", "5y"),
    "US13W": MacroSpec("^IRX", "yield", "percent", "13w"),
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

    name = "yahoo_macro"

    def __init__(self, *, provider: YahooChartProvider | None = None) -> None:
        self._provider = provider or YahooChartProvider()

    def close(self) -> None:
        self._provider.close()

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec = MACRO_SYMBOLS[resolved]
        quote = self._provider.quote(spec.yahoo_symbol)
        return replace(
            quote,
            symbol=resolved,
            source=self.name,
            extra={
                **quote.extra,
                "macro": resolved,
                "kind": spec.kind,
                "unit": spec.unit,
                "tenor": spec.tenor,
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
        spec = MACRO_SYMBOLS[resolved]
        series = self._provider.time_series(
            spec.yahoo_symbol, range_=range_, interval=interval
        )
        return replace(
            series,
            symbol=resolved,
            source=self.name,
            meta={
                **series.meta,
                "macro": resolved,
                "kind": spec.kind,
                "unit": spec.unit,
                "tenor": spec.tenor,
            },
        )

    def health(self) -> bool:
        return self._provider.health()


__all__ = [
    "MACRO_SYMBOLS",
    "MacroProvider",
    "MacroSpec",
    "YahooMacroProvider",
    "normalize_macro",
]
