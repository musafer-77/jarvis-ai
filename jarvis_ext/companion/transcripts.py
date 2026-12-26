"""Default-off local transcript history for completed companion turns."""

from __future__ import annotations

import json
import sqlite3
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from jarvis_ext import db
from jarvis_ext.companion.approvals import default_companion_path
from jarvis_ext.companion.config import CompanionConfig
from jarvis_ext.companion.errors import (
    CompanionError,
    CompanionTranscriptDisabledError,
    CompanionTranscriptStorageError,
    CompanionTranscriptValidationError,
)
from jarvis_ext.companion.memory import (
    COMPANION_MEMORY_DB_ENV,
    COMPANION_MEMORY_DB_FILENAME,
)
from jarvis_ext.companion.paths import (
    resolve_local_db_path,
    validate_db_path,
)
from jarvis_ext.security.redaction import redact_text

COMPANION_TRANSCRIPT_DB_ENV = "JARVIS_COMPANION_TRANSCRIPT_DB"
COMPANION_TRANSCRIPT_DB_FILENAME = "companion-transcripts.sqlite3"
TRANSCRIPT_SCHEMA_VERSION = 1
MAX_TRANSCRIPTS = 500
MAX_USER_CHARS = 4_000
MAX_ASSISTANT_CHARS = 8_000
MAX_AGENT_CHARS = 64
MAX_ROUTE_CHARS = 240
DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 100
DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50
MAX_QUERY_CHARS = 200
MAX_QUERY_TOKENS = 8
MAX_AUDIT_EVENTS = 2_000
_T = TypeVar("_T")

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS transcripts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_text TEXT NOT NULL,
        assistant_text TEXT NOT NULL,
        search_text TEXT NOT NULL,
        agent TEXT NOT NULL,
        route TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS transcript_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transcript_id INTEGER,
        event TEXT NOT NULL,
        at TEXT NOT NULL,
        detail_json TEXT NOT NULL
    )
    """,
)
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_transcripts_id "
    "ON transcripts(id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_transcript_events_id "
    "ON transcript_events(id DESC)",
)


@dataclass(frozen=True, slots=True)
class TranscriptEntry:
    id: int
    user_text: str
    assistant_text: str
    agent: str
    route: str
    created_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "user_text": self.user_text,
            "assistant_text": self.assistant_text,
            "agent": self.agent,
            "route": self.route,
            "created_at": self.created_at,
        }


def default_transcript_path(
    configured: str | Path | None = None,
) -> Path:
    return resolve_local_db_path(
        configured,
        env_var=COMPANION_TRANSCRIPT_DB_ENV,
        filename=COMPANION_TRANSCRIPT_DB_FILENAME,
        empty_message="companion transcript_db_path must not be empty.",
    )


class _TranscriptStore:
    def __init__(self, path: str | Path) -> None:
        self.path = validate_db_path(path)

    def record(
        self,
        user_text: str,
        assistant_text: str,
        *,
        agent: str,
        route: str,
        now: datetime,
    ) -> TranscriptEntry:
        created_at = _format_time(now)
        search_text = f"{_fold(user_text)}\n{_fold(assistant_text)}".strip()

        def operation(conn: sqlite3.Connection) -> TranscriptEntry:
            count = int(
                conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0]
            )
            pruned = 0
            if count >= MAX_TRANSCRIPTS:
                pruned = count - MAX_TRANSCRIPTS + 1
                conn.execute(
                    "DELETE FROM transcripts WHERE id IN ("
                    "SELECT id FROM transcripts ORDER BY id ASC LIMIT ?)",
                    (pruned,),
                )
            cursor = conn.execute(
                "INSERT INTO transcripts ("
                "user_text, assistant_text, search_text, agent, route, "
                "created_at"
                ") VALUES (?, ?, ?, ?, ?, ?)",
                (
                    user_text,
                    assistant_text,
                    search_text,
                    agent,
                    route,
                    created_at,
                ),
            )
            transcript_id = int(cursor.lastrowid)
            _log_event(
                conn,
                transcript_id,
                "transcript_saved",
                created_at,
                {"agent": agent, "pruned": pruned},
            )
            _trim_events(conn)
            row = conn.execute(
                "SELECT * FROM transcripts WHERE id = ?",
                (transcript_id,),
            ).fetchone()
            if row is None:
                raise CompanionTranscriptStorageError(
                    "companion transcript could not be created."
                )
            return _row_to_transcript(row)

        existed = self.path.exists()
        if existed and not self._is_initialized_file():
            raise CompanionTranscriptStorageError(
                "companion transcript database is not initialized."
            )
        return self._write(operation, initialize=not existed)

    def count(self) -> int:
        rows = self._read("SELECT COUNT(*) AS total FROM transcripts", ())
        return int(rows[0]["total"]) if rows else 0

    def list(self, *, limit: int) -> tuple[TranscriptEntry, ...]:
        rows = self._read(
            "SELECT * FROM transcripts ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        return tuple(_row_to_transcript(row) for row in rows)

    def search(
        self,
        tokens: tuple[str, ...],
        *,
        limit: int,
    ) -> tuple[TranscriptEntry, ...]:
        clauses: list[str] = []
        params: list[object] = []
        for token in tokens:
            clauses.append("instr(search_text, ?) > 0")
            params.append(token)
        params.append(limit)
        query = (
            "SELECT * FROM transcripts WHERE "
            + " AND ".join(clauses)
            + " ORDER BY id DESC LIMIT ?"
        )
        rows = self._read(query, tuple(params))
        return tuple(_row_to_transcript(row) for row in rows)

    def delete(self, transcript_id: int, *, now: datetime) -> bool:
        if not self._is_initialized_file():
            return False
        deleted_at = _format_time(now)

        def operation(conn: sqlite3.Connection) -> bool:
            cursor = conn.execute(
                "DELETE FROM transcripts WHERE id = ?",
                (transcript_id,),
            )
            if cursor.rowcount < 1:
                return False
            _log_event(
                conn,
                transcript_id,
                "transcript_deleted",
                deleted_at,
                {},
            )
            _trim_events(conn)
            return True

        return self._write(operation, initialize=False)

    def clear(self, *, now: datetime) -> int:
        if not self._is_initialized_file():
            return 0
        cleared_at = _format_time(now)

        def operation(conn: sqlite3.Connection) -> int:
            count = int(
                conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0]
            )
            if count < 1:
                return 0
            conn.execute("DELETE FROM transcripts")
            _log_event(
                conn,
                None,
                "transcript_cleared",
                cleared_at,
                {"count": count},
            )
            _trim_events(conn)
            return count

        return self._write(operation, initialize=False)

    def validate(self) -> None:
        if not self._is_initialized_file():
            if not self.path.exists():
                return
            raise CompanionTranscriptStorageError(
                "companion transcript database is not initialized."
            )

    def _is_initialized_file(self) -> bool:
        if not self.path.exists():
            return False
        try:
            with db.connection(self.path, write=False) as conn:
                return _check_schema_version(conn)
        except CompanionError:
            raise
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionTranscriptStorageError(
                "companion transcript database read failed."
            ) from exc

    def _write(
        self,
        operation: Callable[[sqlite3.Connection], _T],
        *,
        initialize: bool,
    ) -> _T:
        try:
            return db.run_write(
                self.path,
                operation,
                prepare=lambda conn: _ensure_schema(
                    conn,
                    initialize=initialize,
                ),
            )
        except CompanionError:
            raise
        except db.DatabaseBusy as exc:
            raise CompanionTranscriptStorageError(
                "companion transcript database write lock was not released "
                "after retries."
            ) from exc
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionTranscriptStorageError(
                "companion transcript database write failed."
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
                if not _check_schema_version(conn):
                    return []
                return list(conn.execute(query, params).fetchall())
        except CompanionError:
            raise
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionTranscriptStorageError(
                "companion transcript database read failed."
            ) from exc


class CompanionTranscriptService:
    def __init__(
        self,
        config: CompanionConfig,
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(config, CompanionConfig):
            raise ValueError("companion transcripts require CompanionConfig.")
        transcript_path = default_transcript_path(config.transcript_db_path)
        approvals_path = default_companion_path(config.db_path)
        memory_path = resolve_local_db_path(
            config.memory_db_path,
            env_var=COMPANION_MEMORY_DB_ENV,
            filename=COMPANION_MEMORY_DB_FILENAME,
            empty_message="companion memory_db_path must not be empty.",
        )
        if transcript_path == approvals_path:
            raise CompanionError(
                "companion transcript database must be separate from "
                "the companion approvals database."
            )
        if transcript_path == memory_path:
            raise CompanionError(
                "companion transcript database must be separate from "
                "the companion memory database."
            )
        self.config = config
        self._store = _TranscriptStore(transcript_path)
        self._now = now or _utc_now

    def validate(self) -> None:
        self._require_enabled()
        self._store.validate()

    def record(
        self,
        user_text: str,
        assistant_text: str,
        *,
        agent: str,
        route: str,
    ) -> TranscriptEntry:
        self._require_enabled()
        cleaned_user = _clean_value(
            user_text,
            label="user transcript",
            limit=MAX_USER_CHARS,
        )
        cleaned_assistant = _clean_value(
            assistant_text,
            label="assistant answer",
            limit=MAX_ASSISTANT_CHARS,
        )
        cleaned_agent = _clean_value(
            agent,
            label="agent",
            limit=MAX_AGENT_CHARS,
        )
        cleaned_route = _clean_value(
            route,
            label="route",
            limit=MAX_ROUTE_CHARS,
        )
        return self._store.record(
            cleaned_user,
            cleaned_assistant,
            agent=cleaned_agent,
            route=cleaned_route,
            now=self._current_time(),
        )

    def count(self) -> int:
        self._require_enabled()
        return self._store.count()

    def list(
        self,
        *,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[TranscriptEntry, ...]:
        self._require_enabled()
        _validate_limit(limit, maximum=MAX_LIST_LIMIT, label="list")
        return self._store.list(limit=limit)

    def search(
        self,
        query: str,
        *,
        limit: int = DEFAULT_SEARCH_LIMIT,
    ) -> tuple[TranscriptEntry, ...]:
        self._require_enabled()
        tokens = _query_tokens(query)
        _validate_limit(limit, maximum=MAX_SEARCH_LIMIT, label="search")
        return self._store.search(tokens, limit=limit)

    def delete(self, transcript_id: int) -> bool:
        self._require_enabled()
        _validate_transcript_id(transcript_id)
        return self._store.delete(
            transcript_id,
            now=self._current_time(),
        )

    def clear(self) -> int:
        self._require_enabled()
        return self._store.clear(now=self._current_time())

    def _require_enabled(self) -> None:
        if not (self.config.enabled and self.config.transcripts):
            raise CompanionTranscriptDisabledError(
                "companion transcripts are disabled; set "
                "[companion] enabled=true and transcripts=true."
            )

    def _current_time(self) -> datetime:
        value = self._now()
        if not isinstance(value, datetime):
            raise CompanionError(
                "companion transcript clock must return a datetime."
            )
        return _normalize_time(value)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_time(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise CompanionError("companion timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return _normalize_time(value).isoformat(timespec="seconds")


def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())


def _clean_value(value: str, *, label: str, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"companion {label} must be a string.")
    cleaned = redact_text(value, limit=None)
    if not cleaned:
        raise CompanionTranscriptValidationError(
            f"companion {label} must not be empty."
        )
    if len(cleaned) > limit:
        raise CompanionTranscriptValidationError(
            f"companion {label} exceeds {limit} characters."
        )
    return cleaned


def _query_tokens(query: str) -> tuple[str, ...]:
    if not isinstance(query, str):
        raise ValueError("companion transcript query must be a string.")
    if len(query) > MAX_QUERY_CHARS:
        raise CompanionTranscriptValidationError(
            "companion transcript query exceeds "
            f"{MAX_QUERY_CHARS} characters."
        )
    normalized = _fold(query)
    if not normalized:
        raise ValueError("companion transcript query must not be empty.")
    if len(normalized) > MAX_QUERY_CHARS:
        raise CompanionTranscriptValidationError(
            "companion transcript query exceeds "
            f"{MAX_QUERY_CHARS} characters."
        )
    tokens: list[str] = []
    for token in normalized.split():
        if token not in tokens:
            tokens.append(token)
    if len(tokens) > MAX_QUERY_TOKENS:
        raise CompanionTranscriptValidationError(
            "companion transcript query accepts at most "
            f"{MAX_QUERY_TOKENS} distinct terms."
        )
    return tuple(tokens)


def _validate_transcript_id(transcript_id: object) -> None:
    if (
        isinstance(transcript_id, bool)
        or not isinstance(transcript_id, int)
        or transcript_id < 1
    ):
        raise ValueError("transcript_id must be a positive integer.")


def _validate_limit(limit: object, *, maximum: int, label: str) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= maximum
    ):
        raise ValueError(
            f"transcript {label} limit must be between 1 and {maximum}."
        )


def _ensure_schema(
    conn: sqlite3.Connection,
    *,
    initialize: bool,
) -> None:
    if _check_schema_version(conn):
        return
    if not initialize:
        raise CompanionTranscriptStorageError(
            "companion transcript database is not initialized."
        )
    for statement in _SCHEMA_STATEMENTS:
        conn.execute(statement)
    for statement in _INDEXES:
        conn.execute(statement)
    conn.execute(f"PRAGMA user_version = {TRANSCRIPT_SCHEMA_VERSION}")


def _check_schema_version(conn: sqlite3.Connection) -> bool:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version not in (0, TRANSCRIPT_SCHEMA_VERSION):
        raise CompanionTranscriptStorageError(
            "companion transcript database schema version "
            f"{version} is not supported."
        )
    tables = {
        str(row[0])
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    }
    if version == 0:
        if tables:
            raise CompanionTranscriptStorageError(
                "companion transcript database schema version 0 is not "
                "supported for an existing database."
            )
        return False
    if not {"transcripts", "transcript_events"}.issubset(tables):
        raise CompanionTranscriptStorageError(
            "companion transcript database is missing required tables."
        )
    return True


def _log_event(
    conn: sqlite3.Connection,
    transcript_id: int | None,
    event: str,
    at: str,
    detail: dict[str, object],
) -> None:
    detail_json = json.dumps(
        detail,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    conn.execute(
        "INSERT INTO transcript_events (transcript_id, event, at, detail_json) "
        "VALUES (?, ?, ?, ?)",
        (transcript_id, event, at, detail_json),
    )


def _trim_events(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM transcript_events WHERE id IN ("
        "SELECT id FROM transcript_events ORDER BY id DESC LIMIT -1 OFFSET ?)",
        (MAX_AUDIT_EVENTS,),
    )


def _row_to_transcript(row: sqlite3.Row) -> TranscriptEntry:
    try:
        return TranscriptEntry(
            id=int(row["id"]),
            user_text=str(row["user_text"]),
            assistant_text=str(row["assistant_text"]),
            agent=str(row["agent"]),
            route=str(row["route"]),
            created_at=str(row["created_at"]),
        )
    except (TypeError, ValueError) as exc:
        raise CompanionTranscriptStorageError(
            "stored companion transcript is invalid."
        ) from exc


__all__ = [
    "COMPANION_TRANSCRIPT_DB_ENV",
    "COMPANION_TRANSCRIPT_DB_FILENAME",
    "CompanionTranscriptService",
    "DEFAULT_LIST_LIMIT",
    "DEFAULT_SEARCH_LIMIT",
    "MAX_AGENT_CHARS",
    "MAX_ASSISTANT_CHARS",
    "MAX_AUDIT_EVENTS",
    "MAX_LIST_LIMIT",
    "MAX_QUERY_CHARS",
    "MAX_QUERY_TOKENS",
    "MAX_ROUTE_CHARS",
    "MAX_SEARCH_LIMIT",
    "MAX_TRANSCRIPTS",
    "MAX_USER_CHARS",
    "TRANSCRIPT_SCHEMA_VERSION",
    "TranscriptEntry",
    "default_transcript_path",
]
