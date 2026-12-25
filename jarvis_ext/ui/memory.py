"""Guarded local companion-memory actions for the loopback dashboard."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jarvis_ext.companion import (
    CompanionError,
    CompanionMemoryConflictError,
    CompanionMemoryDisabledError,
    CompanionMemoryService,
    CompanionMemoryStorageError,
    CompanionMemoryValidationError,
    MemoryEntry,
    load_companion_config,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_MEMORY_BODY_BYTES = 4_096
MEMORY_LIST_LIMIT = 50


class MemoryActionError(RuntimeError):
    """Base error for dashboard companion-memory actions."""


class MemoryActionDisabledError(MemoryActionError):
    """Companion memory is disabled by configuration."""


class MemoryActionValidationError(MemoryActionError):
    """Companion memory input is invalid."""


class MemoryActionConflictError(MemoryActionError):
    """Companion memory already exists or reached its entry limit."""


class MemoryActionNotFoundError(MemoryActionError):
    """Requested companion memory was not found."""


class MemoryActionUnavailableError(MemoryActionError):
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


class DashboardMemoryService:
    """Expose explicit companion-memory mutations through existing services."""

    def __init__(self, *, config_path: str | Path = CONFIG_PATH) -> None:
        self._config_path = Path(config_path)

    def add(
        self,
        content: str,
        *,
        kind: str = "fact",
        tags: Iterable[str] = (),
    ) -> MemoryEntry:
        service = self._open()
        try:
            return service.add(content, kind=kind, tags=tags)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc

    def delete(self, memory_id: int) -> int:
        if (
            isinstance(memory_id, bool)
            or not isinstance(memory_id, int)
            or memory_id < 1
        ):
            raise MemoryActionValidationError(
                "memory_id must be a positive integer."
            )
        service = self._open()
        try:
            deleted = service.delete(memory_id)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        if not deleted:
            raise MemoryActionNotFoundError(
                f"Companion memory #{memory_id} was not found."
            )
        return memory_id

    def list(self) -> MemoryListResult:
        service = self._open()
        try:
            total = service.count()
            entries = service.list(limit=MEMORY_LIST_LIMIT)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        return MemoryListResult(entries=entries, total=total)

    def _open(self) -> CompanionMemoryService:
        try:
            config = load_companion_config(self._config_path)
        except (OSError, ValueError, CompanionError) as exc:
            raise MemoryActionUnavailableError(
                "Companion memory is unavailable."
            ) from exc
        if not (config.enabled and config.memory):
            raise MemoryActionDisabledError(
                "Companion memory actions are disabled."
            )
        try:
            return CompanionMemoryService(config)
        except (CompanionError, ValueError) as exc:
            raise MemoryActionUnavailableError(
                "Companion memory is unavailable."
            ) from exc


def _translate(exc: Exception) -> MemoryActionError:
    if isinstance(exc, CompanionMemoryDisabledError):
        return MemoryActionDisabledError(
            "Companion memory actions are disabled."
        )
    if isinstance(exc, (CompanionMemoryValidationError, ValueError)):
        return MemoryActionValidationError(str(exc))
    if isinstance(exc, CompanionMemoryConflictError):
        return MemoryActionConflictError(str(exc))
    if isinstance(exc, CompanionMemoryStorageError):
        return MemoryActionUnavailableError("Companion memory is unavailable.")
    if isinstance(exc, CompanionError):
        return MemoryActionUnavailableError("Companion memory is unavailable.")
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
]
