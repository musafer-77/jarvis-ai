"""Price data adapters."""

from __future__ import annotations

from jarvis_ext.data.price import PriceProvider


def get_price_provider() -> PriceProvider:
    """Build the configured price provider at the composition root."""

    from jarvis_ext.data.twelve_data import TwelveDataProvider

    return TwelveDataProvider()


__all__ = ["get_price_provider"]
