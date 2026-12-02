"""Price and macro data adapters."""

from __future__ import annotations

from jarvis_ext.data.macro import FallbackMacroProvider, MacroProvider
from jarvis_ext.data.price import PriceProvider


def get_price_provider() -> PriceProvider:
    """Build the configured price provider at the composition root."""

    from jarvis_ext.data.twelve_data import TwelveDataProvider

    return TwelveDataProvider()


def get_macro_provider() -> MacroProvider:
    """Build the configured macro provider at the composition root."""

    from jarvis_ext.data.fred import FredMacroProvider
    from jarvis_ext.data.macro import YahooMacroProvider

    return FallbackMacroProvider(FredMacroProvider(), YahooMacroProvider())


__all__ = ["get_macro_provider", "get_price_provider"]
