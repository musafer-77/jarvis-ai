"""SQLite-backed companion approvals, permissions and audit trail."""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Literal, Mapping, TypeVar

from jarvis_ext import db
from jarvis_ext.companion.config import CompanionConfig
from jarvis_ext.companion.errors import (
    CompanionApprovalConflictError,
    CompanionApprovalError,
    CompanionApprovalNotFoundError,
    CompanionApprovalStorageError,
    CompanionApprovalValidationError,
    CompanionError,
)
from jarvis_ext.companion.paths import (
    resolve_local_db_path,
    validate_db_path,
)
from jarvis_ext.companion.policy import (
    APPROVAL_TIERS,
    ActionRequest,
    ApprovalTier,
    CompanionPolicy,
    PermissionMemory,
    PolicyDecision,
    validate_permission_key,
)
from jarvis_ext.security.redaction import redact_text

COMPANION_DB_ENV = "JARVIS_COMPANION_DB"
COMPANION_DB_FILENAME = "companion.sqlite3"
SCHEMA_VERSION = 1
DEFAULT_TTL_HOURS = 24
MAX_ACTION_ID = (1 << 63) - 1
MAX_PAYLOAD_BYTES = 32_768
MAX_SUMMARY_CHARS = 500
MAX_EVENT_BYTES = 8_192
MAX_NESTING_DEPTH = 16
_T = TypeVar("_T")

ApprovalStatus = Literal[
    "pending",
    "approved",
    "denied",
    "expired",
    "executed",
]
APPROVAL_STATUSES: tuple[ApprovalStatus, ...] = (
    "pending",
    "approved",
    "denied",
    "expired",
    "executed",
)
DecisionStatus = Literal["approved", "denied"]

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS approval_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action_type TEXT NOT NULL,
        tier TEXT NOT NULL CHECK(tier IN ('trivial', 'low', 'medium', 'high')),
        permission_key TEXT NOT NULL,
        summary TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK(
            status IN ('pending', 'approved', 'denied', 'expired', 'executed')
        ),
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        decided_at TEXT,
        executed_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS approval_permissions (
        permission_key TEXT PRIMARY KEY,
        action_type TEXT NOT NULL,
        tier TEXT NOT NULL CHECK(tier IN ('trivial', 'low', 'medium', 'high')),
        decision TEXT NOT NULL CHECK(decision IN ('allow', 'deny')),
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS approval_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action_id INTEGER,
        event TEXT NOT NULL,
        at TEXT NOT NULL,
        detail_json TEXT NOT NULL
    )
    """,
)
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_approval_actions_status_expires "
    "ON approval_actions(status, expires_at)",
    "CREATE INDEX IF NOT EXISTS idx_approval_events_action "
    "ON approval_events(action_id, id)",
)


@dataclass(frozen=True, slots=True)
class ApprovalAction:
    id: int
    action_type: str
    tier: ApprovalTier
    permission_key: str
    summary: str
    payload: dict[str, object]
    status: ApprovalStatus
    created_at: str
    expires_at: str
    decided_at: str | None = None
    executed_at: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "action_type": self.action_type,
            "tier": self.tier,
            "permission_key": self.permission_key,
            "summary": self.summary,
            "payload": self.payload,
            "status": self.status,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "decided_at": self.decided_at,
            "executed_at": self.executed_at,
        }


@dataclass(frozen=True, slots=True)
class ApprovalEvent:
    id: int
    action_id: int | None
    event: str
    at: str
    detail: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "action_id": self.action_id,
            "event": self.event,
            "at": self.at,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class ApprovalSubmission:
    decision: PolicyDecision
    action: ApprovalAction | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "decision": self.decision.to_dict(),
            "action": self.action.to_dict() if self.action is not None else None,
        }


@dataclass(frozen=True, slots=True)
class CompanionStatus:
    enabled: bool
    voice: bool
    stt: bool
    memory: bool
    memory_context: bool
    database_present: bool
    memory_database_present: bool
    memory_count: int | None
    pending: int
    approved: int
    executed: int
    denied: int
    expired: int
    permissions: int
    allowlisted: int
    transcripts: bool = False
    transcript_database_present: bool = False
    transcript_count: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "voice": self.voice,
            "stt": self.stt,
            "memory": self.memory,
            "memory_context": self.memory_context,
            "database_present": self.database_present,
            "memory_database_present": self.memory_database_present,
            "memory_count": self.memory_count,
            "transcripts": self.transcripts,
            "transcript_database_present": self.transcript_database_present,
            "transcript_count": self.transcript_count,
            "pending": self.pending,
            "approved": self.approved,
            "executed": self.executed,
            "denied": self.denied,
            "expired": self.expired,
            "permissions": self.permissions,
            "allowlisted": self.allowlisted,
        }


def default_companion_path(
    configured: str | Path | None = None,
) -> Path:
    return resolve_local_db_path(
        configured,
        env_var=COMPANION_DB_ENV,
        filename=COMPANION_DB_FILENAME,
        empty_message="companion db_path must not be empty.",
    )


class ApprovalStore:
    def __init__(self, path: str | Path) -> None:
        self.path = validate_db_path(path)

    def create(
        self,
        request: ActionRequest,
        *,
        tier: ApprovalTier,
        now: datetime,
    ) -> ApprovalAction:
        if not isinstance(request, ActionRequest):
            raise ValueError("approval store requires an ActionRequest value.")
        _validate_tier(tier)
        current = _normalize_time(now)
        created_at = _format_time(current)
        expires_at = _format_time(
            current + timedelta(hours=DEFAULT_TTL_HOURS)
        )
        summary, payload = _sanitize_action(request)
        payload_json = _encode_json(payload)

        def operation(conn: sqlite3.Connection) -> ApprovalAction:
            cursor = conn.execute(
                "INSERT INTO approval_actions ("
                "action_type, tier, permission_key, summary, payload_json, "
                "status, created_at, expires_at"
                ") VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)",
                (
                    request.action_type,
                    tier,
                    request.permission_key,
                    summary,
                    payload_json,
                    created_at,
                    expires_at,
                ),
            )
            action_id = int(cursor.lastrowid)
            _log_event(
                conn,
                action_id,
                "submitted",
                created_at,
                {
                    "tier": tier,
                    "action_type": request.action_type,
                    "permission_key": request.permission_key,
                },
            )
            row = conn.execute(
                "SELECT * FROM approval_actions WHERE id = ?",
                (action_id,),
            ).fetchone()
            if row is None:
                raise CompanionApprovalStorageError(
                    "approval action could not be created."
                )
            return _row_to_action(row)

        return self._write(operation)

    def get(
        self,
        action_id: int,
        *,
        now: datetime,
    ) -> ApprovalAction | None:
        _validate_action_id(action_id)
        rows = self._read(
            "SELECT * FROM approval_actions WHERE id = ?",
            (action_id,),
        )
        if not rows:
            return None
        action = _row_to_action(rows[0])
        return _effective_action(action, _normalize_time(now))

    def list_pending(
        self,
        *,
        now: datetime,
        limit: int = 100,
    ) -> tuple[ApprovalAction, ...]:
        _validate_limit(limit)
        current = _normalize_time(now)
        rows = self._read(
            "SELECT * FROM approval_actions WHERE status = 'pending' "
            "ORDER BY expires_at ASC, id ASC",
            (),
        )
        result: list[ApprovalAction] = []
        for row in rows:
            action = _effective_action(_row_to_action(row), current)
            if action.status != "pending":
                continue
            result.append(action)
            if len(result) >= limit:
                break
        return tuple(result)

    def count_pending(self, *, now: datetime) -> int:
        current = _normalize_time(now)
        rows = self._read(
            "SELECT * FROM approval_actions WHERE status = 'pending'",
            (),
        )
        count = 0
        for row in rows:
            action = _effective_action(_row_to_action(row), current)
            if action.status == "pending":
                count += 1
        return count

    def decide(
        self,
        action_id: int,
        *,
        decision: DecisionStatus,
        now: datetime,
        remember: PermissionMemory | None = None,
    ) -> ApprovalAction:
        _validate_action_id(action_id)
        if decision not in ("approved", "denied"):
            raise ValueError("decision must be approved or denied.")
        current = _normalize_time(now)
        now_text = _format_time(current)
        if remember is not None:
            expected = "allow" if decision == "approved" else "deny"
            if remember.decision != expected:
                raise ValueError("remembered permission does not match decision.")

        def operation(conn: sqlite3.Connection) -> ApprovalAction:
            _expire_due(conn, current, now_text)
            row = conn.execute(
                "SELECT * FROM approval_actions WHERE id = ?",
                (action_id,),
            ).fetchone()
            if row is None:
                raise CompanionApprovalNotFoundError(
                    "approval action was not found."
                )
            existing = _effective_action(_row_to_action(row), current)
            if existing.status != "pending":
                raise CompanionApprovalConflictError(
                    f"approval action is {existing.status} and cannot be {decision}."
                )
            if remember is not None:
                if (
                    remember.permission_key != existing.permission_key
                    or remember.action_type != existing.action_type
                    or remember.tier != existing.tier
                ):
                    raise CompanionApprovalConflictError(
                        "remembered permission does not match the action."
                    )
                if existing.tier not in ("low", "medium"):
                    raise CompanionApprovalValidationError(
                        "only low and medium tier actions can be remembered."
                    )
            cursor = conn.execute(
                "UPDATE approval_actions SET status = ?, decided_at = ? "
                "WHERE id = ? AND status = 'pending' AND expires_at > ?",
                (decision, now_text, action_id, now_text),
            )
            if cursor.rowcount != 1:
                raise CompanionApprovalConflictError(
                    "approval action could not be updated."
                )
            event = "approved" if decision == "approved" else "denied"
            _log_event(
                conn,
                action_id,
                event,
                now_text,
                {"tier": existing.tier, "action_type": existing.action_type},
            )
            if remember is not None:
                _save_permission(conn, remember)
                _log_event(
                    conn,
                    action_id,
                    "permission_remembered",
                    now_text,
                    {
                        "permission_key": remember.permission_key,
                        "action_type": remember.action_type,
                        "tier": remember.tier,
                        "decision": remember.decision,
                    },
                )
            updated = conn.execute(
                "SELECT * FROM approval_actions WHERE id = ?",
                (action_id,),
            ).fetchone()
            if updated is None:
                raise CompanionApprovalNotFoundError(
                    "approval action was not found."
                )
            return _row_to_action(updated)

        return self._write(operation)

    def _claim(
        self,
        action_id: int,
        *,
        now: datetime,
    ) -> ApprovalAction:
        _validate_action_id(action_id)
        current = _normalize_time(now)
        now_text = _format_time(current)

        def operation(conn: sqlite3.Connection) -> ApprovalAction:
            _expire_due(conn, current, now_text)
            row = conn.execute(
                "SELECT * FROM approval_actions WHERE id = ?",
                (action_id,),
            ).fetchone()
            if row is None:
                raise CompanionApprovalNotFoundError(
                    "approval action was not found."
                )
            existing = _row_to_action(row)
            if existing.status != "approved":
                raise CompanionApprovalConflictError(
                    f"approval action is {existing.status} and cannot be claimed."
                )
            cursor = conn.execute(
                "UPDATE approval_actions SET status = 'executed', "
                "executed_at = ? WHERE id = ? AND status = 'approved' "
                "AND expires_at > ?",
                (now_text, action_id, now_text),
            )
            if cursor.rowcount != 1:
                raise CompanionApprovalConflictError(
                    "approval action could not be claimed."
                )
            _log_event(
                conn,
                action_id,
                "executed",
                now_text,
                {"tier": existing.tier, "action_type": existing.action_type},
            )
            updated = conn.execute(
                "SELECT * FROM approval_actions WHERE id = ?",
                (action_id,),
            ).fetchone()
            if updated is None:
                raise CompanionApprovalNotFoundError(
                    "approval action was not found."
                )
            return _row_to_action(updated)

        return self._write(operation)

    def expire_due(self, *, now: datetime) -> int:
        current = _normalize_time(now)
        now_text = _format_time(current)
        return self._write(
            lambda conn: _expire_due(conn, current, now_text)
        )

    def get_permission(
        self,
        permission_key: str,
    ) -> PermissionMemory | None:
        key = validate_permission_key(permission_key)
        rows = self._read(
            "SELECT * FROM approval_permissions WHERE permission_key = ?",
            (key,),
        )
        return _row_to_permission(rows[0]) if rows else None

    def list_permissions(
        self,
        *,
        limit: int | None = None,
    ) -> tuple[PermissionMemory, ...]:
        if limit is not None and (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
        ):
            raise ValueError("limit must be a positive integer.")
        if limit is None:
            rows = self._read(
                "SELECT * FROM approval_permissions "
                "ORDER BY updated_at DESC, permission_key ASC",
                (),
            )
        else:
            rows = self._read(
                "SELECT * FROM approval_permissions "
                "ORDER BY updated_at DESC, permission_key ASC LIMIT ?",
                (limit,),
            )
        return tuple(_row_to_permission(row) for row in rows)

    def count_permissions(self) -> int:
        rows = self._read(
            "SELECT COUNT(*) AS total FROM approval_permissions",
            (),
        )
        return int(rows[0]["total"]) if rows else 0

    def revoke_permission(
        self,
        permission_key: str,
        *,
        now: datetime,
    ) -> bool:
        key = validate_permission_key(permission_key)
        if not self.path.exists():
            return False
        current = _normalize_time(now)
        now_text = _format_time(current)

        def operation(conn: sqlite3.Connection) -> bool:
            cursor = conn.execute(
                "DELETE FROM approval_permissions WHERE permission_key = ?",
                (key,),
            )
            if cursor.rowcount < 1:
                return False
            _log_event(
                conn,
                None,
                "permission_revoked",
                now_text,
                {"permission_key": key},
            )
            return True

        return self._write(operation)

    def events(
        self,
        action_id: int | None = None,
    ) -> tuple[ApprovalEvent, ...]:
        if action_id is not None:
            _validate_action_id(action_id)
            rows = self._read(
                "SELECT * FROM approval_events WHERE action_id = ? "
                "ORDER BY id ASC",
                (action_id,),
            )
        else:
            rows = self._read(
                "SELECT * FROM approval_events ORDER BY id ASC",
                (),
            )
        return tuple(_row_to_event(row) for row in rows)

    def counts(self, *, now: datetime) -> dict[str, int]:
        current = _normalize_time(now)
        counts = {status: 0 for status in APPROVAL_STATUSES}
        rows = self._read(
            "SELECT * FROM approval_actions",
            (),
        )
        for row in rows:
            action = _effective_action(_row_to_action(row), current)
            counts[action.status] += 1
        return counts

    def _write(self, operation: Callable[[sqlite3.Connection], _T]) -> _T:
        try:
            return db.run_write(
                self.path,
                operation,
                prepare=_ensure_schema,
            )
        except CompanionError:
            raise
        except db.DatabaseBusy as exc:
            raise CompanionApprovalStorageError(
                "companion database write lock was not released after retries."
            ) from exc
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionApprovalStorageError(
                "companion database write failed."
            ) from exc

    def _read(
        self,
        query: str,
        params: tuple[object, ...],
    ) -> list[sqlite3.Row]:
        if not self.path.exists():
            return []
        try:
            with db.connection(self.path, write=False) as conn:
                _check_schema_version(conn)
                return list(conn.execute(query, params).fetchall())
        except CompanionError:
            raise
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                return []
            raise CompanionApprovalStorageError(
                "companion database read failed."
            ) from exc
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionApprovalStorageError(
                "companion database read failed."
            ) from exc


class CompanionService:
    def __init__(
        self,
        config: CompanionConfig,
        *,
        store: ApprovalStore | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(config, CompanionConfig):
            raise ValueError("companion service requires CompanionConfig.")
        self.config = config
        self.policy = CompanionPolicy(
            dict(config.allowlist),
            enabled=config.enabled,
        )
        self._store = store or ApprovalStore(
            default_companion_path(config.db_path)
        )
        self._now = now or _utc_now

    @property
    def store(self) -> ApprovalStore:
        return self._store

    def submit(self, request: ActionRequest) -> ApprovalSubmission:
        if not isinstance(request, ActionRequest):
            raise ValueError("companion submit requires an ActionRequest.")
        decision = self.policy.evaluate(request)
        if decision.outcome == "ask" and decision.tier in (
            "low",
            "medium",
        ):
            memory = self._store.get_permission(request.permission_key)
            if memory is not None:
                decision = self.policy.evaluate(request, memory=memory)
        if decision.outcome == "deny":
            return ApprovalSubmission(decision=decision)
        _sanitize_action(request)
        if decision.outcome != "ask":
            return ApprovalSubmission(decision=decision)
        if decision.tier is None:
            raise CompanionApprovalError("approval tier is missing.")
        action = self._store.create(
            request,
            tier=decision.tier,
            now=self._current_time(),
        )
        return ApprovalSubmission(decision=decision, action=action)

    def approve(
        self,
        action_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        if not isinstance(remember, bool):
            raise ValueError("remember must be a boolean.")
        now = self._current_time()
        action = self._store.get(action_id, now=now)
        if action is None:
            raise CompanionApprovalNotFoundError(
                "approval action was not found."
            )
        current = self._evaluate_action(action)
        if current.outcome == "deny":
            raise CompanionApprovalConflictError(
                f"action cannot be approved: {current.reason}"
            )
        permission = None
        if remember:
            if not self.policy.rememberable(current.tier):
                raise CompanionApprovalValidationError(
                    "only low and medium tier actions can be remembered."
                )
            permission = PermissionMemory(
                permission_key=action.permission_key,
                action_type=action.action_type,
                tier=current.tier,  # type: ignore[arg-type]
                decision="allow",
                updated_at=_format_time(now),
            )
        return self._store.decide(
            action_id,
            decision="approved",
            now=now,
            remember=permission,
        )

    def deny(
        self,
        action_id: int,
        *,
        remember: bool = False,
    ) -> ApprovalAction:
        if not isinstance(remember, bool):
            raise ValueError("remember must be a boolean.")
        now = self._current_time()
        action = self._store.get(action_id, now=now)
        if action is None:
            raise CompanionApprovalNotFoundError(
                "approval action was not found."
            )
        permission = None
        if remember:
            current = self._evaluate_action(action)
            if current.outcome == "deny":
                raise CompanionApprovalConflictError(
                    "action cannot be remembered: "
                    f"{current.reason}"
                )
            if not self.policy.rememberable(current.tier):
                raise CompanionApprovalValidationError(
                    "only low and medium tier actions can be remembered."
                )
            permission = PermissionMemory(
                permission_key=action.permission_key,
                action_type=action.action_type,
                tier=current.tier,  # type: ignore[arg-type]
                decision="deny",
                updated_at=_format_time(now),
            )
        return self._store.decide(
            action_id,
            decision="denied",
            now=now,
            remember=permission,
        )

    def claim(self, action_id: int) -> ApprovalAction:
        now = self._current_time()
        action = self._store.get(action_id, now=now)
        if action is None:
            raise CompanionApprovalNotFoundError(
                "approval action was not found."
            )
        if action.status != "approved":
            raise CompanionApprovalConflictError(
                f"approval action is {action.status} and cannot be claimed."
            )
        current = self._evaluate_action(action)
        if current.outcome == "deny":
            raise CompanionApprovalConflictError(
                f"action cannot be claimed: {current.reason}"
            )
        return self._store._claim(action_id, now=now)

    def pending(
        self,
        *,
        limit: int = 100,
    ) -> tuple[ApprovalAction, ...]:
        return self._store.list_pending(
            now=self._current_time(),
            limit=limit,
        )

    def pending_count(self) -> int:
        return self._store.count_pending(now=self._current_time())

    def permissions(
        self,
        *,
        limit: int | None = None,
    ) -> tuple[PermissionMemory, ...]:
        return self._store.list_permissions(limit=limit)

    def permission_count(self) -> int:
        return self._store.count_permissions()

    def revoke_permission(self, permission_key: str) -> bool:
        key = validate_permission_key(permission_key)
        return self._store.revoke_permission(
            key,
            now=self._current_time(),
        )

    def status(self) -> CompanionStatus:
        from jarvis_ext.companion.memory import (
            CompanionMemoryService,
            default_memory_path,
        )
        from jarvis_ext.companion.transcripts import (
            CompanionTranscriptService,
            default_transcript_path,
        )

        now = self._current_time()
        counts = self._store.counts(now=now)
        permissions = self._store.list_permissions()
        memory_enabled = bool(self.config.enabled and self.config.memory)
        memory_present = False
        memory_count: int | None = None
        if memory_enabled:
            memory_present = default_memory_path(
                self.config.memory_db_path
            ).exists()
            memory_count = CompanionMemoryService(self.config).count()
        transcript_enabled = bool(
            self.config.enabled and self.config.transcripts
        )
        transcript_present = default_transcript_path(
            self.config.transcript_db_path
        ).exists()
        transcript_count: int | None = None
        if transcript_enabled:
            transcript_count = CompanionTranscriptService(self.config).count()
        return CompanionStatus(
            enabled=self.config.enabled,
            voice=bool(self.config.enabled and self.config.voice),
            stt=bool(self.config.enabled and self.config.stt),
            memory=memory_enabled,
            memory_context=bool(
                memory_enabled and self.config.memory_context
            ),
            database_present=self._store.path.exists(),
            memory_database_present=memory_present,
            memory_count=memory_count,
            pending=counts.get("pending", 0),
            approved=counts.get("approved", 0),
            executed=counts.get("executed", 0),
            denied=counts.get("denied", 0),
            expired=counts.get("expired", 0),
            permissions=len(permissions),
            allowlisted=self.policy.allowlisted_count,
            transcripts=transcript_enabled,
            transcript_database_present=transcript_present,
            transcript_count=transcript_count,
        )

    def _evaluate_action(self, action: ApprovalAction) -> PolicyDecision:
        return self.policy.evaluate(
            ActionRequest(
                action_type=action.action_type,
                permission_key=action.permission_key,
                summary=action.summary,
                payload=action.payload,
            )
        )

    def _current_time(self) -> datetime:
        value = self._now()
        if not isinstance(value, datetime):
            raise CompanionApprovalError(
                "companion clock must return a datetime."
            )
        return _normalize_time(value)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_time(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise CompanionApprovalError(
            "companion timestamp must be a datetime."
        )
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return _normalize_time(value).isoformat(timespec="seconds")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value:
        raise CompanionApprovalStorageError(
            "stored approval timestamp is invalid."
        )
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise CompanionApprovalStorageError(
            "stored approval timestamp is invalid."
        ) from exc
    return _normalize_time(parsed)


def _effective_action(
    action: ApprovalAction,
    now: datetime,
) -> ApprovalAction:
    if action.status in ("pending", "approved") and (
        _parse_time(action.expires_at) <= now
    ):
        return ApprovalAction(
            id=action.id,
            action_type=action.action_type,
            tier=action.tier,
            permission_key=action.permission_key,
            summary=action.summary,
            payload=action.payload,
            status="expired",
            created_at=action.created_at,
            expires_at=action.expires_at,
            decided_at=action.decided_at,
            executed_at=action.executed_at,
        )
    return action


def _expire_due(
    conn: sqlite3.Connection,
    now: datetime,
    now_text: str,
) -> int:
    rows = conn.execute(
        "SELECT id, status, expires_at FROM approval_actions "
        "WHERE status IN ('pending', 'approved') ORDER BY id ASC"
    ).fetchall()
    expired = 0
    for row in rows:
        if _parse_time(str(row["expires_at"])) > now:
            continue
        action_id = int(row["id"])
        previous = str(row["status"])
        conn.execute(
            "UPDATE approval_actions SET status = 'expired' WHERE id = ?",
            (action_id,),
        )
        _log_event(
            conn,
            action_id,
            "expired",
            now_text,
            {"previous_status": previous},
        )
        expired += 1
    return expired


def _ensure_schema(conn: sqlite3.Connection) -> None:
    _check_schema_version(conn)
    for statement in _SCHEMA_STATEMENTS:
        conn.execute(statement)
    for statement in _INDEXES:
        conn.execute(statement)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _check_schema_version(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version not in (0, SCHEMA_VERSION):
        raise CompanionApprovalStorageError(
            f"companion database schema version {version} is not supported."
        )


def _sanitize_action(
    request: ActionRequest,
) -> tuple[str, dict[str, object]]:
    summary = redact_text(request.summary, limit=MAX_SUMMARY_CHARS).strip()
    if not summary:
        raise CompanionApprovalValidationError(
            "action summary must not be empty."
        )
    cleaned = _sanitize_value(request.payload)
    if not isinstance(cleaned, dict):
        raise CompanionApprovalValidationError(
            "action payload must be a mapping."
        )
    metadata: dict[str, object] = dict(cleaned)
    size = len(_encode_json(metadata).encode("utf-8"))
    if size > MAX_PAYLOAD_BYTES:
        raise CompanionApprovalValidationError(
            f"action payload exceeds {MAX_PAYLOAD_BYTES} bytes."
        )
    return summary, metadata


def _sanitize_value(value: object, *, depth: int = 0) -> object:
    if depth > MAX_NESTING_DEPTH:
        raise CompanionApprovalValidationError(
            "action payload is nested too deeply."
        )
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CompanionApprovalValidationError(
                "action payload numbers must be finite."
            )
        return value
    if isinstance(value, str):
        return redact_text(value, limit=None)
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CompanionApprovalValidationError(
                    "action payload keys must be strings."
                )
            clean_key = redact_text(key, limit=None)
            result[clean_key] = _sanitize_value(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [
            _sanitize_value(item, depth=depth + 1)
            for item in value
        ]
    raise CompanionApprovalValidationError(
        "action payload must be JSON-compatible."
    )


def _encode_json(value: object) -> str:
    try:
        return json.dumps(
            value,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise CompanionApprovalValidationError(
            "action payload must be JSON-compatible."
        ) from exc


def _log_event(
    conn: sqlite3.Connection,
    action_id: int | None,
    event: str,
    at: str,
    detail: Mapping[str, object],
) -> None:
    cleaned = _sanitize_value(detail)
    if not isinstance(cleaned, dict):
        cleaned = {"detail": cleaned}
    text = _encode_json(cleaned)
    if len(text.encode("utf-8")) > MAX_EVENT_BYTES:
        text = _encode_json({"note": "event detail truncated"})
    conn.execute(
        "INSERT INTO approval_events (action_id, event, at, detail_json) "
        "VALUES (?, ?, ?, ?)",
        (action_id, event, at, text),
    )


def _save_permission(
    conn: sqlite3.Connection,
    memory: PermissionMemory,
) -> None:
    conn.execute(
        "INSERT INTO approval_permissions ("
        "permission_key, action_type, tier, decision, updated_at"
        ") VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(permission_key) DO UPDATE SET "
        "action_type = excluded.action_type, "
        "tier = excluded.tier, "
        "decision = excluded.decision, "
        "updated_at = excluded.updated_at",
        (
            memory.permission_key,
            memory.action_type,
            memory.tier,
            memory.decision,
            memory.updated_at,
        ),
    )


def _row_to_action(row: sqlite3.Row) -> ApprovalAction:
    try:
        raw_payload = json.loads(row["payload_json"])
    except (TypeError, ValueError) as exc:
        raise CompanionApprovalStorageError(
            "stored approval payload is invalid."
        ) from exc
    if not isinstance(raw_payload, dict):
        raise CompanionApprovalStorageError(
            "stored approval payload is invalid."
        )
    tier = str(row["tier"])
    if tier not in APPROVAL_TIERS:
        raise CompanionApprovalStorageError(
            "stored approval tier is invalid."
        )
    status = str(row["status"])
    if status not in APPROVAL_STATUSES:
        raise CompanionApprovalStorageError(
            "stored approval status is invalid."
        )
    return ApprovalAction(
        id=int(row["id"]),
        action_type=str(row["action_type"]),
        tier=tier,  # type: ignore[arg-type]
        permission_key=str(row["permission_key"]),
        summary=str(row["summary"]),
        payload=raw_payload,
        status=status,  # type: ignore[arg-type]
        created_at=str(row["created_at"]),
        expires_at=str(row["expires_at"]),
        decided_at=(
            str(row["decided_at"])
            if row["decided_at"] is not None
            else None
        ),
        executed_at=(
            str(row["executed_at"])
            if row["executed_at"] is not None
            else None
        ),
    )


def _row_to_permission(row: sqlite3.Row) -> PermissionMemory:
    tier = str(row["tier"])
    if tier not in APPROVAL_TIERS:
        raise CompanionApprovalStorageError(
            "stored permission tier is invalid."
        )
    decision = str(row["decision"])
    if decision not in ("allow", "deny"):
        raise CompanionApprovalStorageError(
            "stored permission decision is invalid."
        )
    return PermissionMemory(
        permission_key=str(row["permission_key"]),
        action_type=str(row["action_type"]),
        tier=tier,  # type: ignore[arg-type]
        decision=decision,  # type: ignore[arg-type]
        updated_at=str(row["updated_at"]),
    )


def _row_to_event(row: sqlite3.Row) -> ApprovalEvent:
    try:
        raw_detail = json.loads(row["detail_json"])
    except (TypeError, ValueError) as exc:
        raise CompanionApprovalStorageError(
            "stored approval event is invalid."
        ) from exc
    if not isinstance(raw_detail, dict):
        raise CompanionApprovalStorageError(
            "stored approval event is invalid."
        )
    return ApprovalEvent(
        id=int(row["id"]),
        action_id=(
            int(row["action_id"])
            if row["action_id"] is not None
            else None
        ),
        event=str(row["event"]),
        at=str(row["at"]),
        detail=raw_detail,
    )


def _validate_tier(tier: object) -> None:
    if tier not in APPROVAL_TIERS:
        raise ValueError("approval tier is invalid.")


def _validate_action_id(action_id: object) -> None:
    if (
        isinstance(action_id, bool)
        or not isinstance(action_id, int)
        or not 1 <= action_id <= MAX_ACTION_ID
    ):
        raise ValueError("action_id must be a positive 64-bit integer.")


def _validate_limit(limit: object) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 1_000
    ):
        raise ValueError("pending limit must be between 1 and 1000.")


__all__ = [
    "APPROVAL_STATUSES",
    "ApprovalAction",
    "ApprovalEvent",
    "ApprovalStatus",
    "ApprovalStore",
    "ApprovalSubmission",
    "COMPANION_DB_ENV",
    "COMPANION_DB_FILENAME",
    "CompanionError",
    "CompanionService",
    "CompanionStatus",
    "DEFAULT_TTL_HOURS",
    "MAX_ACTION_ID",
    "MAX_PAYLOAD_BYTES",
    "SCHEMA_VERSION",
    "default_companion_path",
]
