"""Guarded local companion-approval actions for the loopback dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from jarvis_ext.companion import (
    ApprovalAction,
    CompanionApprovalConflictError,
    CompanionApprovalNotFoundError,
    CompanionApprovalValidationError,
    CompanionConfig,
    CompanionService,
    MAX_ACTION_ID,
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

MAX_APPROVAL_BODY_BYTES = MAX_COMPANION_ACTION_BODY_BYTES
APPROVAL_LIST_LIMIT = 50

class ApprovalActionError(CompanionActionError):
    """Base error for dashboard companion-approval actions."""


class ApprovalActionDisabledError(
    ApprovalActionError, CompanionActionDisabledError
):
    """Companion approvals are disabled by configuration."""


class ApprovalActionValidationError(
    ApprovalActionError, CompanionActionValidationError
):
    """Companion approval input is invalid."""


class ApprovalActionNotFoundError(
    ApprovalActionError, CompanionActionNotFoundError
):
    """Requested companion approval action was not found."""


class ApprovalActionConflictError(
    ApprovalActionError, CompanionActionConflictError
):
    """Companion approval action is no longer pending or cannot transition."""


class ApprovalActionUnavailableError(
    ApprovalActionError, CompanionActionUnavailableError
):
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

    def approve(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction: ...

    def deny(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction: ...


class DashboardApprovalService(CompanionActionService[CompanionService]):
    """Expose guarded one-off companion approval decisions."""

    def list(self) -> ApprovalListResult:
        total, approvals = self._run(
            lambda service: (
                service.pending_count(),
                service.pending(limit=APPROVAL_LIST_LIMIT),
            )
        )
        return ApprovalListResult(approvals=approvals, total=total)

    def approve(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        approval_id = validate_approval_id(approval_id)
        remember = validate_approval_remember(remember)
        return self._run(
            lambda service: service.approve(
                approval_id,
                remember=remember,
            )
        )

    def deny(
        self,
        approval_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        approval_id = validate_approval_id(approval_id)
        remember = validate_approval_remember(remember)
        return self._run(
            lambda service: service.deny(
                approval_id,
                remember=remember,
            )
        )

    def _build_service(self, config: CompanionConfig) -> CompanionService:
        return CompanionService(config, now=self._now)

    def _disabled_error(self) -> ApprovalActionError:
        return ApprovalActionDisabledError(
            "Companion approval actions are disabled."
        )

    def _unavailable_error(self) -> ApprovalActionError:
        return ApprovalActionUnavailableError(
            "Companion approvals are unavailable."
        )

    def _translate_error(self, exc: Exception) -> ApprovalActionError:
        return _translate(exc)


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


def validate_approval_remember(value: object) -> bool:
    if not isinstance(value, bool):
        raise ApprovalActionValidationError(
            "remember must be a boolean."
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
    "validate_approval_remember",
]
