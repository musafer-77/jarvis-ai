"""Errors raised by the read-only CME market-context package."""

from __future__ import annotations


class CmeError(RuntimeError):
    """Base error for cached CME market context."""


class CmeCacheError(CmeError):
    """A local CME context cache could not be read or written."""


class CmeProviderError(CmeError):
    """A local CME service request failed or returned invalid data."""


__all__ = [
    "CmeCacheError",
    "CmeError",
    "CmeProviderError",
]
