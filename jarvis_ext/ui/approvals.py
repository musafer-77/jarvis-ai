"""Guarded local companion-approval actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from jarvis_ext.companion import (
    ApprovalAction,
    CompanionApprovalConflictError,
    CompanionApprovalNotFoundError,
    CompanionApprovalValidationError,
    CompanionError,
    CompanionService,
    MAX_ACTION_ID,
    load_companion_config,
)
from jarvis_ext.ui.data import CONFIG_PATH

MAX_APPROVAL_BODY_BYTES = 4_096
APPROVAL_LIST_LIMIT = 50


class ApprovalActionError(RuntimeError):
    """Base error for dashboard companion-approval actions."""


class ApprovalActionDisabledError(ApprovalActionError):
    """Companion approvals are disabled by configuration."""


class ApprovalActionValidationError(ApprovalActionError):
    """Companion approval input is invalid."""


class ApprovalActionNotFoundError(ApprovalActionError):
    """Requested companion approval action was not found."""


class ApprovalActionConflictError(ApprovalActionError):
    """Companion approval action is no longer pending or cannot transition."""


class ApprovalActionUnavailableError(ApprovalActionError):
    """Companion approvals could not be accessed."""


@dataclass(frozen=True, slots=True)
class ApprovalListResult:
    approvals: tuple[ApprovalAction, ...]
    total: int
    limit: int = APPROVAL_LIST_LIMIT

    def to_dict(self) -> dict[str, object]:
        return {
            "approvals": [action.to_dict() for action in self.approvals],
            "total": self.total,
            "limit": self.limit,
        }


class ApprovalActions(Protocol):
    def list(self) -> ApprovalListResult: ...

    def approve(self, approval_id: int) -> ApprovalAction: ...

    def deny(self, approval_id: int) -> ApprovalAction: ...


class DashboardApprovalService:
    """Expose guarded one-off companion approval decisions."""

    def __init__(
        self,
        *,
        config_path: str | Path = CONFIG_PATH,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._config_path = Path(config_path)
        self._now = now

    def list(self) -> ApprovalListResult:
        service = self._open()
        try:
            total = service.pending_count()
            approvals = service.pending(limit=APPROVAL_LIST_LIMIT)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc
        return ApprovalListResult(approvals=approvals, total=total)

    def approve(self, approval_id: int) -> ApprovalAction:
        approval_id = validate_approval_id(approval_id)
        service = self._open()
        try:
            return service.approve(approval_id, remember=False)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc

    def deny(self, approval_id: int) -> ApprovalAction:
        approval_id = validate_approval_id(approval_id)
        service = self._open()
        try:
            return service.deny(approval_id, remember=False)
        except (CompanionError, TypeError, ValueError) as exc:
            raise _translate(exc) from exc

    def _open(self) -> CompanionService:
        try:
            config = load_companion_config(self._config_path)
        except (OSError, ValueError, CompanionError) as exc:
            raise ApprovalActionUnavailableError(
                "Companion approvals are unavailable."
            ) from exc
        if not config.enabled:
            raise ApprovalActionDisabledError(
                "Companion approval actions are disabled."
            )
        try:
            return CompanionService(config, now=self._now)
        except (CompanionError, ValueError) as exc:
            raise ApprovalActionUnavailableError(
                "Companion approvals are unavailable."
            ) from exc


def validate_approval_id(value: object) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_ACTION_ID
    ):
        raise ApprovalActionValidationError(
            "id must be a positive 64-bit integer."
        )
    return value


def _translate(exc: Exception) -> ApprovalActionError:
    if isinstance(exc, CompanionApprovalNotFoundError):
        return ApprovalActionNotFoundError(
            "Companion approval action was not found."
        )
    if isinstance(exc, CompanionApprovalConflictError):
        return ApprovalActionConflictError(str(exc))
    if isinstance(exc, (CompanionApprovalValidationError, ValueError)):
        return ApprovalActionValidationError(str(exc))
    return ApprovalActionUnavailableError(
        "Companion approvals are unavailable."
    )


__all__ = [
    "APPROVAL_LIST_LIMIT",
    "ApprovalActionConflictError",
    "ApprovalActionDisabledError",
    "ApprovalActionError",
    "ApprovalActionNotFoundError",
    "ApprovalActionUnavailableError",
    "ApprovalActionValidationError",
    "ApprovalActions",
    "ApprovalListResult",
    "DashboardApprovalService",
    "MAX_APPROVAL_BODY_BYTES",
    "validate_approval_id",
]
