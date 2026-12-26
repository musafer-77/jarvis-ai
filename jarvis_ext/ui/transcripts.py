"""Guarded local companion-transcript actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvis_ext.companion import (
    MAX_SEARCH_LIMIT,
    CompanionError,
    CompanionTranscriptDisabledError,
    CompanionTranscriptService,
    CompanionTranscriptValidationError,
    TranscriptEntry,
    load_companion_config,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_TRANSCRIPT_BODY_BYTES = 4_096
TRANSCRIPT_LIST_LIMIT = 50
TRANSCRIPT_SEARCH_LIMIT = MAX_SEARCH_LIMIT


class TranscriptActionError(RuntimeError):
    """Base error for dashboard companion-transcript actions."""


class TranscriptActionDisabledError(TranscriptActionError):
    """Companion transcripts are disabled by configuration."""


class TranscriptActionValidationError(TranscriptActionError):
    """Companion transcript input is invalid."""


class TranscriptActionNotFoundError(TranscriptActionError):
    """Requested companion transcript was not found."""


class TranscriptActionUnavailableError(TranscriptActionError):
    """Companion transcripts could not be accessed."""


@dataclass(frozen=True, slots=True)
class TranscriptListResult:
    entries: tuple[TranscriptEntry, ...]
    total: int
    limit: int = TRANSCRIPT_LIST_LIMIT

    def to_dict(self) -> dict[str, object]:
        return {
            "transcripts": [entry.to_dict() for entry in self.entries],
            "total": self.total,
            "limit": self.limit,
        }


@dataclass(frozen=True, slots=True)
class TranscriptSearchResult:
    entries: tuple[TranscriptEntry, ...]
    limit: int = TRANSCRIPT_SEARCH_LIMIT

    def to_dict(self) -> dict[str, object]:
        return {
            "transcripts": [entry.to_dict() for entry in self.entries],
            "limit": self.limit,
        }


class TranscriptActions(Protocol):
    def list(self) -> TranscriptListResult: ...

    def search(self, query: str) -> TranscriptSearchResult: ...

    def delete(self, transcript_id: int) -> int: ...


class DashboardTranscriptService:
    """Expose guarded companion-transcript reads and deletes."""

    def __init__(self, *, config_path: str | Path = CONFIG_PATH) -> None:
        self._config_path = Path(config_path)

    def list(self) -> TranscriptListResult:
        service = self._open()
        try:
            total = service.count()
            entries = service.list(limit=TRANSCRIPT_LIST_LIMIT)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        return TranscriptListResult(entries=entries, total=total)

    def search(self, query: str) -> TranscriptSearchResult:
        service = self._open()
        try:
            entries = service.search(
                query,
                limit=TRANSCRIPT_SEARCH_LIMIT,
            )
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        return TranscriptSearchResult(entries=entries)

    def delete(self, transcript_id: int) -> int:
        transcript_id = validate_transcript_id(transcript_id)
        service = self._open()
        try:
            deleted = service.delete(transcript_id)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        if not deleted:
            raise TranscriptActionNotFoundError(
                f"Companion transcript #{transcript_id} was not found."
            )
        return transcript_id

    def _open(self) -> CompanionTranscriptService:
        try:
            config = load_companion_config(self._config_path)
        except (OSError, ValueError, CompanionError) as exc:
            raise TranscriptActionUnavailableError(
                "Companion transcripts are unavailable."
            ) from exc
        if not (config.enabled and config.transcripts):
            raise TranscriptActionDisabledError(
                "Companion transcript actions are disabled."
            )
        try:
            return CompanionTranscriptService(config)
        except (CompanionError, ValueError) as exc:
            raise TranscriptActionUnavailableError(
                "Companion transcripts are unavailable."
            ) from exc


def validate_transcript_id(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise TranscriptActionValidationError(
            "id must be a positive integer."
        )
    return value


def _translate(exc: Exception) -> TranscriptActionError:
    if isinstance(exc, CompanionTranscriptDisabledError):
        return TranscriptActionDisabledError(
            "Companion transcript actions are disabled."
        )
    if isinstance(exc, (CompanionTranscriptValidationError, ValueError)):
        return TranscriptActionValidationError(str(exc))
    return TranscriptActionUnavailableError(
        "Companion transcripts are unavailable."
    )


__all__ = [
    "DashboardTranscriptService",
    "MAX_TRANSCRIPT_BODY_BYTES",
    "TRANSCRIPT_LIST_LIMIT",
    "TRANSCRIPT_SEARCH_LIMIT",
    "TranscriptActionDisabledError",
    "TranscriptActionError",
    "TranscriptActionNotFoundError",
    "TranscriptActionUnavailableError",
    "TranscriptActionValidationError",
    "TranscriptActions",
    "TranscriptListResult",
    "TranscriptSearchResult",
    "validate_transcript_id",
]
