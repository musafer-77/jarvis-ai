"""Guarded local companion-memory actions for the loopback dashboard."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvis_ext.companion import (
    CompanionConfig,
    CompanionMemoryConflictError,
    CompanionMemoryDisabledError,
    CompanionMemoryService,
    CompanionMemoryValidationError,
    MemoryEntry,
)
from jarvis_ext.ui.companion_actions import (
    MAX_COMPANION_ACTION_BODY_BYTES,
    CompanionActionConflictError,
    CompanionActionDisabledError,
    CompanionActionError,
    CompanionActionNotFoundError,
    CompanionActionService,
    CompanionActionUnavailableError,
    CompanionActionValidationError,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_MEMORY_BODY_BYTES = MAX_COMPANION_ACTION_BODY_BYTES
MEMORY_LIST_LIMIT = 50

class MemoryActionError(CompanionActionError):
    """Base error for dashboard companion-memory actions."""


class MemoryActionDisabledError(
    MemoryActionError, CompanionActionDisabledError
):
    """Companion memory is disabled by configuration."""


class MemoryActionValidationError(
    MemoryActionError, CompanionActionValidationError
):
    """Companion memory input is invalid."""


class MemoryActionConflictError(
    MemoryActionError, CompanionActionConflictError
):
    """Companion memory already exists or reached its entry limit."""


class MemoryActionNotFoundError(
    MemoryActionError, CompanionActionNotFoundError
):
    """Requested companion memory was not found."""


class MemoryActionUnavailableError(
    MemoryActionError, CompanionActionUnavailableError
):
    """Companion memory could not be accessed."""


@dataclass(frozen=True, slots=True)
class MemoryListResult:
    entries: tuple[MemoryEntry, ...]
    total: int
    limit: int = MEMORY_LIST_LIMIT

    def to_dict(self) -> dict[str, object]:
        return {
            "memories": [entry.to_dict() for entry in self.entries],
            "total": self.total,
            "limit": self.limit,
        }


class MemoryActions(Protocol):
    def add(
        self,
        content: str,
        *,
        kind: str = "fact",
        tags: Iterable[str] = (),
    ) -> MemoryEntry: ...

    def delete(self, memory_id: int) -> int: ...

    def list(self) -> MemoryListResult: ...


class DashboardMemoryService(CompanionActionService[CompanionMemoryService]):
    """Expose explicit companion-memory mutations through existing services."""

    def __init__(self, *, config_path: str | Path = CONFIG_PATH) -> None:
        super().__init__(config_path=config_path)

    def add(
        self,
        content: str,
        *,
        kind: str = "fact",
        tags: Iterable[str] = (),
    ) -> MemoryEntry:
        return self._run(
            lambda service: service.add(content, kind=kind, tags=tags)
        )

    def delete(self, memory_id: int) -> int:
        memory_id = validate_memory_id(memory_id)
        deleted = self._run(lambda service: service.delete(memory_id))
        if not deleted:
            raise MemoryActionNotFoundError(
                f"Companion memory #{memory_id} was not found."
            )
        return memory_id

    def list(self) -> MemoryListResult:
        total, entries = self._run(
            lambda service: (
                service.count(),
                service.list(limit=MEMORY_LIST_LIMIT),
            )
        )
        return MemoryListResult(entries=entries, total=total)

    def _build_service(
        self,
        config: CompanionConfig,
    ) -> CompanionMemoryService:
        return CompanionMemoryService(config)

    def _enabled(self, config: CompanionConfig) -> bool:
        return bool(config.enabled and config.memory)

    def _disabled_error(self) -> MemoryActionError:
        return MemoryActionDisabledError(
            "Companion memory actions are disabled."
        )

    def _unavailable_error(self) -> MemoryActionError:
        return MemoryActionUnavailableError(
            "Companion memory is unavailable."
        )

    def _translate_error(self, exc: Exception) -> MemoryActionError:
        return _translate(exc)


def validate_memory_id(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise MemoryActionValidationError("id must be a positive integer.")
    return value


def _translate(exc: Exception) -> MemoryActionError:
    if isinstance(exc, CompanionMemoryDisabledError):
        return MemoryActionDisabledError(
            "Companion memory actions are disabled."
        )
    if isinstance(exc, (CompanionMemoryValidationError, ValueError)):
        return MemoryActionValidationError(str(exc))
    if isinstance(exc, CompanionMemoryConflictError):
        return MemoryActionConflictError(str(exc))
    return MemoryActionUnavailableError("Companion memory is unavailable.")


__all__ = [
    "DashboardMemoryService",
    "MAX_MEMORY_BODY_BYTES",
    "MEMORY_LIST_LIMIT",
    "MemoryActionConflictError",
    "MemoryActionDisabledError",
    "MemoryActionError",
    "MemoryActionNotFoundError",
    "MemoryActionUnavailableError",
    "MemoryActionValidationError",
    "MemoryActions",
    "MemoryListResult",
    "validate_memory_id",
]
