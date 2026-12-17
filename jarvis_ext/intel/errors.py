"""Errors raised by the read-only gold intelligence package."""

from __future__ import annotations


class IntelError(RuntimeError):
    """Base error for gold intelligence context."""


class IntelProviderError(IntelError):
    """An external intelligence provider could not be fetched or parsed."""


class IntelCacheError(IntelError):
    """A local intelligence cache could not be read or written."""


__all__ = [
    "IntelCacheError",
    "IntelError",
    "IntelProviderError",
]
