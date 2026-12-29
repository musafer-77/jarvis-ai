"""Errors raised by the read-only daily OHLC context package."""

from __future__ import annotations


class OhlcError(RuntimeError):
    """Base error for daily OHLC context."""


class OhlcCacheError(OhlcError):
    """A local OHLC cache could not be read or written."""


class OhlcProviderError(OhlcError):
    """A daily OHLC provider request failed or returned invalid data."""


__all__ = [
    "OhlcCacheError",
    "OhlcError",
    "OhlcProviderError",
]
