"""Guarded local companion-permission actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from jarvis_ext.companion import (
    CompanionApprovalValidationError,
    CompanionConfig,
    CompanionService,
    PermissionMemory,
    validate_permission_key as validate_companion_permission_key,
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

MAX_PERMISSION_BODY_BYTES = MAX_COMPANION_ACTION_BODY_BYTES
PERMISSION_LIST_LIMIT = 50

class PermissionActionError(CompanionActionError):
    """Base error for dashboard companion-permission actions."""


class PermissionActionDisabledError(
    PermissionActionError, CompanionActionDisabledError
):
    """Companion permissions are disabled by configuration."""


class PermissionActionValidationError(
    PermissionActionError, CompanionActionValidationError
):
    """Companion permission input is invalid."""


class PermissionActionNotFoundError(
    PermissionActionError, CompanionActionNotFoundError
):
    """Requested companion permission was not found."""


class PermissionActionUnavailableError(
    PermissionActionError, CompanionActionUnavailableError
):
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


class DashboardPermissionService(CompanionActionService[CompanionService]):
    """Expose the read-only allowlist and confirm-click permission revoke."""

    def list(self) -> PermissionListResult:
        total, permissions, allowlist = self._run(
            lambda service: (
                service.permission_count(),
                service.permissions(limit=PERMISSION_LIST_LIMIT),
                service.allowlist_items(),
            )
        )
        return PermissionListResult(
            permissions=permissions,
            allowlist=allowlist,
            total=total,
        )

    def revoke(self, permission_key: str) -> str:
        key = validate_permission_key(permission_key)
        removed = self._run(lambda service: service.revoke_permission(key))
        if not removed:
            raise PermissionActionNotFoundError(
                "Companion permission was not found."
            )
        return key

    def _build_service(self, config: CompanionConfig) -> CompanionService:
        return CompanionService(config, now=self._now)

    def _disabled_error(self) -> PermissionActionError:
        return PermissionActionDisabledError(
            "Companion permission actions are disabled."
        )

    def _unavailable_error(self) -> PermissionActionError:
        return PermissionActionUnavailableError(
            "Companion permissions are unavailable."
        )

    def _translate_error(self, exc: Exception) -> PermissionActionError:
        return _translate(exc)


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
