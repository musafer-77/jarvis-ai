"""Guarded local companion-permission actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from jarvis_ext.companion import (
    CompanionApprovalValidationError,
    CompanionError,
    CompanionService,
    PermissionMemory,
    load_companion_config,
    validate_permission_key as validate_companion_permission_key,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_PERMISSION_BODY_BYTES = 4_096
PERMISSION_LIST_LIMIT = 50


class PermissionActionError(RuntimeError):
    """Base error for dashboard companion-permission actions."""


class PermissionActionDisabledError(PermissionActionError):
    """Companion permissions are disabled by configuration."""


class PermissionActionValidationError(PermissionActionError):
    """Companion permission input is invalid."""


class PermissionActionNotFoundError(PermissionActionError):
    """Requested companion permission was not found."""


class PermissionActionUnavailableError(PermissionActionError):
    """Companion permissions could not be accessed."""


@dataclass(frozen=True, slots=True)
class PermissionListResult:
    permissions: tuple[PermissionMemory, ...]
    allowlist: tuple[tuple[str, str], ...]
    total: int
    limit: int = PERMISSION_LIST_LIMIT

    def to_dict(self) -> dict[str, object]:
        return {
            "permissions": [
                permission.to_dict() for permission in self.permissions
            ],
            "allowlist": {
                action_type: tier for action_type, tier in self.allowlist
            },
            "total": self.total,
            "limit": self.limit,
        }


class PermissionActions(Protocol):
    def list(self) -> PermissionListResult: ...

    def revoke(self, permission_key: str) -> str: ...


class DashboardPermissionService:
    """Expose the read-only allowlist and confirm-click permission revoke."""

    def __init__(
        self,
        *,
        config_path: str | Path = CONFIG_PATH,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._config_path = Path(config_path)
        self._now = now

    def list(self) -> PermissionListResult:
        service = self._open()
        try:
            total = service.permission_count()
            permissions = service.permissions(limit=PERMISSION_LIST_LIMIT)
            allowlist = service.config.allowlist_items()
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        return PermissionListResult(
            permissions=permissions,
            allowlist=allowlist,
            total=total,
        )

    def revoke(self, permission_key: str) -> str:
        key = validate_permission_key(permission_key)
        service = self._open()
        try:
            removed = service.revoke_permission(key)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        if not removed:
            raise PermissionActionNotFoundError(
                "Companion permission was not found."
            )
        return key

    def _open(self) -> CompanionService:
        try:
            config = load_companion_config(self._config_path)
        except (OSError, ValueError, CompanionError) as exc:
            raise PermissionActionUnavailableError(
                "Companion permissions are unavailable."
            ) from exc
        if not config.enabled:
            raise PermissionActionDisabledError(
                "Companion permission actions are disabled."
            )
        try:
            return CompanionService(config, now=self._now)
        except (CompanionError, ValueError) as exc:
            raise PermissionActionUnavailableError(
                "Companion permissions are unavailable."
            ) from exc


def validate_permission_key(value: object) -> str:
    if not isinstance(value, str):
        raise PermissionActionValidationError(
            "permission_key must be text."
        )
    try:
        return validate_companion_permission_key(value)
    except ValueError as exc:
        raise PermissionActionValidationError(str(exc)) from exc


def _translate(exc: Exception) -> PermissionActionError:
    if isinstance(exc, CompanionApprovalValidationError):
        return PermissionActionValidationError(str(exc))
    return PermissionActionUnavailableError(
        "Companion permissions are unavailable."
    )


__all__ = [
    "DashboardPermissionService",
    "MAX_PERMISSION_BODY_BYTES",
    "PERMISSION_LIST_LIMIT",
    "PermissionActionDisabledError",
    "PermissionActionError",
    "PermissionActionNotFoundError",
    "PermissionActionUnavailableError",
    "PermissionActionValidationError",
    "PermissionActions",
    "PermissionListResult",
    "validate_permission_key",
]
