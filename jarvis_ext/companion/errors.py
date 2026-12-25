"""Shared companion errors."""

from __future__ import annotations


class CompanionError(RuntimeError):
    """Companion approval, memory, or storage operation failed."""


class CompanionMemoryError(CompanionError):
    """Base error for companion memory operations."""


class CompanionMemoryDisabledError(CompanionMemoryError):
    """Companion memory is disabled by configuration."""


class CompanionMemoryValidationError(CompanionMemoryError):
    """Companion memory input failed validation."""


class CompanionMemoryConflictError(CompanionMemoryError):
    """Companion memory already exists or reached its entry limit."""


class CompanionMemoryStorageError(CompanionMemoryError):
    """Companion memory storage could not be read or written."""


__all__ = [
    "CompanionError",
    "CompanionMemoryConflictError",
    "CompanionMemoryDisabledError",
    "CompanionMemoryError",
    "CompanionMemoryStorageError",
    "CompanionMemoryValidationError",
]
