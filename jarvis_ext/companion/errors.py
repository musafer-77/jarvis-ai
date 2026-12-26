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


class CompanionApprovalError(CompanionError):
    """Base error for companion approval operations."""


class CompanionApprovalValidationError(CompanionApprovalError):
    """Companion approval input failed validation."""


class CompanionApprovalNotFoundError(CompanionApprovalError):
    """Requested companion approval action was not found."""


class CompanionApprovalConflictError(CompanionApprovalError):
    """Companion approval action is no longer pending or cannot transition."""


class CompanionApprovalStorageError(CompanionApprovalError):
    """Companion approval storage could not be read or written."""


class CompanionTranscriptError(CompanionError):
    """Base error for companion transcript operations."""


class CompanionTranscriptDisabledError(CompanionTranscriptError):
    """Companion transcripts are disabled by configuration."""


class CompanionTranscriptValidationError(CompanionTranscriptError):
    """Companion transcript input failed validation."""


class CompanionTranscriptStorageError(CompanionTranscriptError):
    """Companion transcript storage could not be read or written."""


__all__ = [
    "CompanionApprovalConflictError",
    "CompanionApprovalError",
    "CompanionApprovalNotFoundError",
    "CompanionApprovalStorageError",
    "CompanionApprovalValidationError",
    "CompanionError",
    "CompanionMemoryConflictError",
    "CompanionMemoryDisabledError",
    "CompanionMemoryError",
    "CompanionMemoryStorageError",
    "CompanionMemoryValidationError",
    "CompanionTranscriptDisabledError",
    "CompanionTranscriptError",
    "CompanionTranscriptStorageError",
    "CompanionTranscriptValidationError",
]
