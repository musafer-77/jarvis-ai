"""Shared companion errors."""

from __future__ import annotations


class CompanionError(RuntimeError):
    """Companion approval, memory, or storage operation failed."""


__all__ = ["CompanionError"]
