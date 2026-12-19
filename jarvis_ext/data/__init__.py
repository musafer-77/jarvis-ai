"""Price, macro, calendar, news, release, and CFTC COT data adapters."""

from __future__ import annotations

from jarvis_ext.data.calendar import (
    CalendarProvider,
    FallbackCalendarProvider,
    FXMacroDataCalendarProvider,
    ShowMyTradesCalendarProvider,
)
from jarvis_ext.data.cot import CftcCotProvider, CotProvider
from jarvis_ext.data.macro import (
    FallbackMacroProvider,
    MacroProvider,
    RoutedMacroProvider,
)
from jarvis_ext.data.news import (
    GDELTNewsProvider,
    NewsProvider,
    RSSNewsProvider,
    merge_news_items,
)
from jarvis_ext.data.price import PriceProvider
from jarvis_ext.data.releases import (
    BiquoteReleaseProvider,
    ReleaseProvider,
    ReleaseResult,
)


def get_price_provider() -> PriceProvider:
    """Build the configured price provider at the composition root."""

    from jarvis_ext.data.twelve_data import TwelveDataProvider

    return TwelveDataProvider()


def get_macro_provider() -> MacroProvider:
    """Build the configured macro provider at the composition root."""

    from jarvis_ext.data.eia import EiaMacroProvider
    from jarvis_ext.data.h15 import FedH15MacroProvider
    from jarvis_ext.data.macro import YahooMacroProvider
    from jarvis_ext.data.treasury import TreasuryMacroProvider

    yields = FallbackMacroProvider(
        FedH15MacroProvider(), TreasuryMacroProvider()
    )
    return RoutedMacroProvider(
        {
            "DXY": YahooMacroProvider(),
            "US2Y": yields,
            "US5Y": yields,
            "US10Y": yields,
            "US30Y": yields,
            "US13W": yields,
            "OIL": EiaMacroProvider(),
        }
    )


def get_calendar_provider() -> CalendarProvider:
    """Build the configured calendar provider at the composition root."""

    return FallbackCalendarProvider(
        ShowMyTradesCalendarProvider(), FXMacroDataCalendarProvider()
    )


def get_news_provider() -> NewsProvider:
    """Build the configured news provider at the composition root."""

    return RSSNewsProvider()


def get_release_provider() -> ReleaseProvider:
    """Build the configured economic-release provider at the composition root."""

    return BiquoteReleaseProvider()


def get_cot_provider() -> CotProvider:
    """Build the configured CFTC COT provider at the composition root."""

    return CftcCotProvider()


__all__ = [
    "BiquoteReleaseProvider",
    "CalendarProvider",
    "CftcCotProvider",
    "CotProvider",
    "FallbackCalendarProvider",
    "FXMacroDataCalendarProvider",
    "GDELTNewsProvider",
    "NewsProvider",
    "RSSNewsProvider",
    "ReleaseProvider",
    "ReleaseResult",
    "ShowMyTradesCalendarProvider",
    "get_calendar_provider",
    "get_cot_provider",
    "get_macro_provider",
    "get_news_provider",
    "get_price_provider",
    "get_release_provider",
    "merge_news_items",
]
