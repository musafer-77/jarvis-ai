"""Shared guarded companion-action plumbing for the loopback dashboard."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Generic, TypeVar

from jarvis_ext.companion import (
    CompanionConfig,
    CompanionError,
    load_companion_config,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_COMPANION_ACTION_BODY_BYTES = 4_096

_ServiceT = TypeVar("_ServiceT")
_ResultT = TypeVar("_ResultT")


class CompanionActionError(RuntimeError):
    """Base error for dashboard companion actions."""


class CompanionActionDisabledError(CompanionActionError):
    """Companion actions are disabled by configuration."""


class CompanionActionValidationError(CompanionActionError):
    """Companion action input is invalid."""


class CompanionActionConflictError(CompanionActionError):
    """Companion action conflicts with existing state or limits."""


class CompanionActionNotFoundError(CompanionActionError):
    """Requested companion action target was not found."""


class CompanionActionUnavailableError(CompanionActionError):
    """Companion action state could not be accessed."""


class CompanionActionService(Generic[_ServiceT]):
    """Reload companion config and translate service failures per action."""

    def __init__(
        self,
        *,
        config_path: str | Path = CONFIG_PATH,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._config_path = Path(config_path)
        self._now = now

    def _open(self) -> _ServiceT:
        try:
            config = load_companion_config(self._config_path)
        except (OSError, ValueError, CompanionError) as exc:
            raise self._unavailable_error() from exc
        if not self._enabled(config):
            raise self._disabled_error()
        try:
            return self._build_service(config)
        except (CompanionError, ValueError) as exc:
            raise self._unavailable_error() from exc

    def _run(self, operation: Callable[[_ServiceT], _ResultT]) -> _ResultT:
        service = self._open()
        try:
            return operation(service)
        except (CompanionError, TypeError, ValueError) as exc:
            raise self._translate_error(exc) from exc

    def _enabled(self, config: CompanionConfig) -> bool:
        return config.enabled

    def _build_service(self, config: CompanionConfig) -> _ServiceT:
        raise NotImplementedError

    def _disabled_error(self) -> CompanionActionError:
        raise NotImplementedError

    def _unavailable_error(self) -> CompanionActionError:
        raise NotImplementedError

    def _translate_error(self, exc: Exception) -> CompanionActionError:
        return self._unavailable_error()


__all__ = [
    "CompanionActionConflictError",
    "CompanionActionDisabledError",
    "CompanionActionError",
    "CompanionActionNotFoundError",
    "CompanionActionService",
    "CompanionActionUnavailableError",
    "CompanionActionValidationError",
    "MAX_COMPANION_ACTION_BODY_BYTES",
]
