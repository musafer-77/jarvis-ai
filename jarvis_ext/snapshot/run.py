"""Composition root for building a Gold Snapshot."""

from __future__ import annotations

from jarvis_ext.data.price import DEFAULT_INTERVAL
from jarvis_ext.snapshot.types import GoldSnapshot

_DEFAULT_OUTPUTSIZE = 250


def build_snapshot(
    *,
    symbol: str = "XAU/USD",
    interval: str = DEFAULT_INTERVAL,
    outputsize: int = _DEFAULT_OUTPUTSIZE,
) -> GoldSnapshot:
    """Build a snapshot with the configured providers and close them."""

    from jarvis_ext.data import (
        get_calendar_provider,
        get_macro_provider,
        get_news_provider,
        get_price_provider,
        get_release_provider,
    )
    from jarvis_ext.tools.gold_snapshot import GoldSnapshotTool

    price_provider = get_price_provider()
    macro_provider = get_macro_provider()
    calendar_provider = get_calendar_provider()
    news_provider = get_news_provider()
    release_provider = get_release_provider()
    try:
        tool = GoldSnapshotTool(
            price_provider=price_provider,
            macro_provider=macro_provider,
            calendar_provider=calendar_provider,
            news_provider=news_provider,
            release_provider=release_provider,
        )
        return tool.build(
            symbol=symbol,
            interval=interval,
            outputsize=outputsize,
        )
    finally:
        for provider in (
            price_provider,
            macro_provider,
            calendar_provider,
            news_provider,
            release_provider,
        ):
            close = getattr(provider, "close", None)
            if callable(close):
                close()


__all__ = ["build_snapshot"]
