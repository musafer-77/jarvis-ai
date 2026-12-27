"""Guarded local companion-transcript actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvis_ext.companion import (
    MAX_SEARCH_LIMIT,
    CompanionConfig,
    CompanionTranscriptDisabledError,
    CompanionTranscriptService,
    CompanionTranscriptValidationError,
    TranscriptEntry,
)
from jarvis_ext.ui.companion_actions import (
    MAX_COMPANION_ACTION_BODY_BYTES,
    CompanionActionDisabledError,
    CompanionActionError,
    CompanionActionNotFoundError,
    CompanionActionService,
    CompanionActionUnavailableError,
    CompanionActionValidationError,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_TRANSCRIPT_BODY_BYTES = MAX_COMPANION_ACTION_BODY_BYTES
TRANSCRIPT_LIST_LIMIT = 50
TRANSCRIPT_SEARCH_LIMIT = MAX_SEARCH_LIMIT

class TranscriptActionError(CompanionActionError):
    """Base error for dashboard companion-transcript actions."""


class TranscriptActionDisabledError(
    TranscriptActionError, CompanionActionDisabledError
):
    """Companion transcripts are disabled by configuration."""


class TranscriptActionValidationError(
    TranscriptActionError, CompanionActionValidationError
):
    """Companion transcript input is invalid."""


class TranscriptActionNotFoundError(
    TranscriptActionError, CompanionActionNotFoundError
):
    """Requested companion transcript was not found."""


class TranscriptActionUnavailableError(
    TranscriptActionError, CompanionActionUnavailableError
):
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


class DashboardTranscriptService(
    CompanionActionService[CompanionTranscriptService]
):
    """Expose guarded companion-transcript reads and deletes."""

    def __init__(self, *, config_path: str | Path = CONFIG_PATH) -> None:
        super().__init__(config_path=config_path)

    def list(self) -> TranscriptListResult:
        total, entries = self._run(
            lambda service: (
                service.count(),
                service.list(limit=TRANSCRIPT_LIST_LIMIT),
            )
        )
        return TranscriptListResult(entries=entries, total=total)

    def search(self, query: str) -> TranscriptSearchResult:
        entries = self._run(
            lambda service: service.search(
                query,
                limit=TRANSCRIPT_SEARCH_LIMIT,
            )
        )
        return TranscriptSearchResult(entries=entries)

    def delete(self, transcript_id: int) -> int:
        transcript_id = validate_transcript_id(transcript_id)
        deleted = self._run(lambda service: service.delete(transcript_id))
        if not deleted:
            raise TranscriptActionNotFoundError(
                f"Companion transcript #{transcript_id} was not found."
            )
        return transcript_id

    def _build_service(
        self,
        config: CompanionConfig,
    ) -> CompanionTranscriptService:
        return CompanionTranscriptService(config)

    def _enabled(self, config: CompanionConfig) -> bool:
        return bool(config.enabled and config.transcripts)

    def _disabled_error(self) -> TranscriptActionError:
        return TranscriptActionDisabledError(
            "Companion transcript actions are disabled."
        )

    def _unavailable_error(self) -> TranscriptActionError:
        return TranscriptActionUnavailableError(
            "Companion transcripts are unavailable."
        )

    def _translate_error(self, exc: Exception) -> TranscriptActionError:
        return _translate(exc)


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
