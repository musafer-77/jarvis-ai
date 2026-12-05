"""Monitor scheduling and state errors."""

from __future__ import annotations


class MonitorError(RuntimeError):
    """Raised when monitor state cannot be read or written."""


__all__ = ["MonitorError"]
