"""Text and JSON renderers for companion status and approvals."""

from __future__ import annotations

from jarvis_ext.companion.approvals import (
    ApprovalAction,
    ApprovalSubmission,
    CompanionStatus,
)
from jarvis_ext.companion.policy import PermissionMemory
from jarvis_ext.security.redaction import redact_text


def render_status(status: CompanionStatus) -> str:
    return "\n".join(
        [
            f"Companion: {'enabled' if status.enabled else 'disabled'}",
            f"Voice: {'enabled' if status.voice else 'disabled'}",
            f"Database: {'present' if status.database_present else 'absent'}",
            f"Allowlisted actions: {status.allowlisted}",
            f"Pending: {status.pending}",
            f"Approved: {status.approved}",
            f"Executed: {status.executed}",
            f"Denied: {status.denied}",
            f"Expired: {status.expired}",
            f"Remembered permissions: {status.permissions}",
        ]
    )


def render_pending(actions: tuple[ApprovalAction, ...]) -> str:
    if not actions:
        return "No pending companion approvals."
    lines = [f"Pending companion approvals ({len(actions)}):"]
    for action in actions:
        lines.append(
            f"#{action.id} [{action.tier}] {action.action_type} "
            f"key={redact_text(action.permission_key, limit=128)} "
            f"expires={action.expires_at} "
            f"{redact_text(action.summary)}"
        )
    return "\n".join(lines)


def render_permissions(
    permissions: tuple[PermissionMemory, ...],
) -> str:
    if not permissions:
        return "No remembered companion permissions."
    lines = [f"Remembered companion permissions ({len(permissions)}):"]
    for permission in permissions:
        lines.append(
            f"{redact_text(permission.permission_key, limit=128)} -> "
            f"{permission.decision} [{permission.tier}] "
            f"{permission.action_type} updated={permission.updated_at}"
        )
    return "\n".join(lines)


def render_action(action: ApprovalAction) -> str:
    return (
        f"Action #{action.id} is {action.status}: "
        f"{action.action_type} [{action.tier}] "
        f"key={redact_text(action.permission_key, limit=128)} "
        f"{redact_text(action.summary)}"
    )


def render_submission(submission: ApprovalSubmission) -> str:
    decision = submission.decision
    lines = [
        f"Decision: {decision.outcome} ({decision.reason})"
    ]
    if submission.action is not None:
        lines.append(render_action(submission.action))
    return "\n".join(lines)


def status_json(status: CompanionStatus) -> dict[str, object]:
    return status.to_dict()


def pending_json(actions: tuple[ApprovalAction, ...]) -> dict[str, object]:
    return {
        "count": len(actions),
        "pending": [action.to_dict() for action in actions],
    }


def permissions_json(
    permissions: tuple[PermissionMemory, ...],
) -> dict[str, object]:
    return {
        "count": len(permissions),
        "permissions": [permission.to_dict() for permission in permissions],
    }


__all__ = [
    "pending_json",
    "permissions_json",
    "render_action",
    "render_pending",
    "render_permissions",
    "render_status",
    "render_submission",
    "status_json",
]
