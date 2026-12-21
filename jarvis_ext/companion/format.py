"""Text and JSON renderers for companion status and approvals."""

from __future__ import annotations

from jarvis_ext.companion.approvals import (
    ApprovalAction,
    ApprovalSubmission,
    CompanionStatus,
)
from jarvis_ext.companion.memory import MemoryEntry
from jarvis_ext.companion.policy import PermissionMemory
from jarvis_ext.companion.transcripts import TranscriptEntry
from jarvis_ext.security.redaction import redact_text


def render_status(status: CompanionStatus) -> str:
    return "\n".join(
        [
            f"Companion: {'enabled' if status.enabled else 'disabled'}",
            f"Voice: {'enabled' if status.voice else 'disabled'}",
            f"Speech-to-text: {'enabled' if status.stt else 'disabled'}",
            f"Memory: {'enabled' if status.memory else 'disabled'}",
            f"Memory context: "
            f"{'enabled' if status.memory_context else 'disabled'}",
            f"Transcripts: {'enabled' if status.transcripts else 'disabled'}",
            f"Database: {'present' if status.database_present else 'absent'}",
            f"Memory database: "
            f"{'present' if status.memory_database_present else 'absent'}",
            f"Transcript database: "
            f"{'present' if status.transcript_database_present else 'absent'}",
            "Memory entries: "
            + (
                str(status.memory_count)
                if status.memory_count is not None
                else "n/a"
            ),
            "Transcript entries: "
            + (
                str(status.transcript_count)
                if status.transcript_count is not None
                else "n/a"
            ),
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


def render_memory(entry: MemoryEntry) -> str:
    tags = ", ".join(entry.tags) if entry.tags else "(none)"
    return "\n".join(
        [
            f"Memory #{entry.id} [{entry.kind}] "
            f"namespace={entry.namespace} created={entry.created_at} "
            f"tags={tags}",
            redact_text(entry.content, limit=None),
        ]
    )


def render_memories(
    entries: tuple[MemoryEntry, ...],
    *,
    heading: str = "Companion memories",
    empty: str = "No companion memories.",
) -> str:
    if not entries:
        return empty
    lines = [f"{heading} ({len(entries)}):"]
    for entry in entries:
        lines.append(render_memory(entry))
    return "\n\n".join(lines)


def render_transcript(entry: TranscriptEntry) -> str:
    return "\n".join(
        [
            f"Transcript #{entry.id} "
            f"agent={redact_text(entry.agent, limit=None)} "
            f"route={redact_text(entry.route, limit=None)} "
            f"created={entry.created_at}",
            f"user: {redact_text(entry.user_text, limit=None)}",
            f"assistant: {redact_text(entry.assistant_text, limit=None)}",
        ]
    )


def render_transcripts(
    entries: tuple[TranscriptEntry, ...],
    *,
    heading: str = "Companion transcripts",
    empty: str = "No companion transcripts.",
) -> str:
    if not entries:
        return empty
    lines = [f"{heading} ({len(entries)}):"]
    for entry in entries:
        lines.append(render_transcript(entry))
    return "\n\n".join(lines)


def status_json(status: CompanionStatus) -> dict[str, object]:
    return status.to_dict()


def memory_json(entry: MemoryEntry) -> dict[str, object]:
    return entry.to_dict()


def memories_json(
    entries: tuple[MemoryEntry, ...],
) -> dict[str, object]:
    return {
        "count": len(entries),
        "memories": [entry.to_dict() for entry in entries],
    }


def transcript_json(entry: TranscriptEntry) -> dict[str, object]:
    return entry.to_dict()


def transcripts_json(
    entries: tuple[TranscriptEntry, ...],
) -> dict[str, object]:
    return {
        "count": len(entries),
        "transcripts": [entry.to_dict() for entry in entries],
    }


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
    "memories_json",
    "memory_json",
    "pending_json",
    "permissions_json",
    "render_action",
    "render_memories",
    "render_memory",
    "render_pending",
    "render_permissions",
    "render_status",
    "render_submission",
    "render_transcript",
    "render_transcripts",
    "status_json",
    "transcript_json",
    "transcripts_json",
]
