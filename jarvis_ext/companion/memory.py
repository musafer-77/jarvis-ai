"""Default-off local companion memory for explicit facts and preferences."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Literal, TypeVar

from jarvis_ext import db
from jarvis_ext.companion.approvals import default_companion_path
from jarvis_ext.companion.config import CompanionConfig
from jarvis_ext.companion.errors import (
    CompanionError,
    CompanionMemoryConflictError,
    CompanionMemoryDisabledError,
    CompanionMemoryStorageError,
    CompanionMemoryValidationError,
)
from jarvis_ext.companion.paths import (
    resolve_local_db_path,
    validate_db_path,
)
from jarvis_ext.security.redaction import redact_text

MemoryKind = Literal["fact", "preference"]

COMPANION_MEMORY_DB_ENV = "JARVIS_COMPANION_MEMORY_DB"
COMPANION_MEMORY_DB_FILENAME = "companion-memory.sqlite3"
MEMORY_SCHEMA_VERSION = 1
MEMORY_NAMESPACE = "companion"
MEMORY_KINDS: tuple[MemoryKind, ...] = ("fact", "preference")
MAX_CONTENT_CHARS = 1_000
MAX_TAGS = 8
MAX_TAG_CHARS = 32
MAX_ENTRIES = 500
DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 100
DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50
MAX_QUERY_CHARS = 200
MAX_QUERY_TOKENS = 8
_T = TypeVar("_T")

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        namespace TEXT NOT NULL CHECK(namespace = 'companion'),
        kind TEXT NOT NULL CHECK(kind IN ('fact', 'preference')),
        content TEXT NOT NULL,
        search_text TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        tags_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(namespace, kind, content_hash)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        memory_id INTEGER,
        event TEXT NOT NULL,
        at TEXT NOT NULL,
        detail_json TEXT NOT NULL
    )
    """,
)
_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_memories_namespace_kind_id "
    "ON memories(namespace, kind, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_memories_namespace_id "
    "ON memories(namespace, id DESC)",
)


@dataclass(frozen=True, slots=True)
class MemoryEntry:
    id: int
    namespace: str
    kind: MemoryKind
    content: str
    tags: tuple[str, ...]
    created_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "namespace": self.namespace,
            "kind": self.kind,
            "content": self.content,
            "tags": list(self.tags),
            "created_at": self.created_at,
        }


def default_memory_path(
    configured: str | Path | None = None,
) -> Path:
    return resolve_local_db_path(
        configured,
        env_var=COMPANION_MEMORY_DB_ENV,
        filename=COMPANION_MEMORY_DB_FILENAME,
        empty_message="companion memory_db_path must not be empty.",
    )


class _MemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = validate_db_path(path)

    def add(
        self,
        content: str,
        *,
        kind: MemoryKind,
        tags: tuple[str, ...],
        now: datetime,
    ) -> MemoryEntry:
        created_at = _format_time(now)
        search_content = _fold(content)
        search_tags = _fold(" ".join(tags))
        search_text = f"{search_content}\n{search_tags}".strip()
        content_hash = hashlib.sha256(
            f"{kind}\0{search_content}".encode("utf-8")
        ).hexdigest()
        tags_json = json.dumps(
            list(tags),
            ensure_ascii=True,
            separators=(",", ":"),
        )

        def operation(conn: sqlite3.Connection) -> MemoryEntry:
            count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM memories WHERE namespace = ?",
                    (MEMORY_NAMESPACE,),
                ).fetchone()[0]
            )
            if count >= MAX_ENTRIES:
                raise CompanionMemoryConflictError(
                    f"companion memory limit of {MAX_ENTRIES} entries reached."
                )
            duplicate = conn.execute(
                "SELECT 1 FROM memories WHERE namespace = ? "
                "AND kind = ? AND content_hash = ?",
                (MEMORY_NAMESPACE, kind, content_hash),
            ).fetchone()
            if duplicate is not None:
                raise CompanionMemoryConflictError("companion memory already exists.")
            cursor = conn.execute(
                "INSERT INTO memories ("
                "namespace, kind, content, search_text, content_hash, "
                "tags_json, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    MEMORY_NAMESPACE,
                    kind,
                    content,
                    search_text,
                    content_hash,
                    tags_json,
                    created_at,
                ),
            )
            memory_id = int(cursor.lastrowid)
            _log_event(
                conn,
                memory_id,
                "memory_added",
                created_at,
                {"kind": kind, "tag_count": len(tags)},
            )
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ?",
                (memory_id,),
            ).fetchone()
            if row is None:
                raise CompanionMemoryStorageError("companion memory could not be created.")
            return _row_to_memory(row)

        return self._write(operation)

    def get(self, memory_id: int) -> MemoryEntry | None:
        rows = self._read(
            "SELECT * FROM memories WHERE namespace = ? AND id = ?",
            (MEMORY_NAMESPACE, memory_id),
        )
        return _row_to_memory(rows[0]) if rows else None

    def count(self) -> int:
        rows = self._read(
            "SELECT COUNT(*) AS total FROM memories WHERE namespace = ?",
            (MEMORY_NAMESPACE,),
        )
        return int(rows[0]["total"]) if rows else 0

    def list(
        self,
        *,
        kind: MemoryKind | None,
        limit: int,
    ) -> tuple[MemoryEntry, ...]:
        if kind is None:
            query = (
                "SELECT * FROM memories WHERE namespace = ? "
                "ORDER BY id DESC LIMIT ?"
            )
            params: tuple[object, ...] = (MEMORY_NAMESPACE, limit)
        else:
            query = (
                "SELECT * FROM memories WHERE namespace = ? AND kind = ? "
                "ORDER BY id DESC LIMIT ?"
            )
            params = (MEMORY_NAMESPACE, kind, limit)
        rows = self._read(query, params)
        return tuple(_row_to_memory(row) for row in rows)

    def search(
        self,
        tokens: tuple[str, ...],
        *,
        kind: MemoryKind | None,
        limit: int,
    ) -> tuple[MemoryEntry, ...]:
        clauses = ["namespace = ?"]
        params: list[object] = [MEMORY_NAMESPACE]
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        for token in tokens:
            clauses.append("instr(search_text, ?) > 0")
            params.append(token)
        params.append(limit)
        query = (
            "SELECT * FROM memories WHERE "
            + " AND ".join(clauses)
            + " ORDER BY id DESC LIMIT ?"
        )
        rows = self._read(query, tuple(params))
        return tuple(_row_to_memory(row) for row in rows)

    def search_any(
        self,
        tokens: tuple[str, ...],
        *,
        kind: MemoryKind | None,
        limit: int,
    ) -> tuple[MemoryEntry, ...]:
        clauses = ["namespace = ?"]
        params: list[object] = [MEMORY_NAMESPACE]
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        token_clauses: list[str] = []
        for token in tokens:
            token_clauses.append("instr(search_text, ?) > 0")
            params.append(token)
        clauses.append("(" + " OR ".join(token_clauses) + ")")
        params.append(limit)
        query = (
            "SELECT * FROM memories WHERE "
            + " AND ".join(clauses)
            + " ORDER BY id DESC LIMIT ?"
        )
        rows = self._read(query, tuple(params))
        return tuple(_row_to_memory(row) for row in rows)

    def delete(self, memory_id: int, *, now: datetime) -> bool:
        if not self.path.exists():
            return False
        deleted_at = _format_time(now)

        def operation(conn: sqlite3.Connection) -> bool:
            cursor = conn.execute(
                "DELETE FROM memories WHERE namespace = ? AND id = ?",
                (MEMORY_NAMESPACE, memory_id),
            )
            if cursor.rowcount < 1:
                return False
            _log_event(
                conn,
                memory_id,
                "memory_deleted",
                deleted_at,
                {},
            )
            return True

        return self._write(operation)

    def clear(self, *, now: datetime) -> int:
        if not self.path.exists():
            return 0
        cleared_at = _format_time(now)

        def operation(conn: sqlite3.Connection) -> int:
            count = int(
                conn.execute(
                    "SELECT COUNT(*) FROM memories WHERE namespace = ?",
                    (MEMORY_NAMESPACE,),
                ).fetchone()[0]
            )
            if count < 1:
                return 0
            conn.execute(
                "DELETE FROM memories WHERE namespace = ?",
                (MEMORY_NAMESPACE,),
            )
            _log_event(
                conn,
                None,
                "memory_cleared",
                cleared_at,
                {"count": count},
            )
            return count

        return self._write(operation)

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
            raise CompanionMemoryStorageError(
                "companion memory database write lock was not released "
                "after retries."
            ) from exc
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionMemoryStorageError(
                "companion memory database write failed."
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
            raise CompanionMemoryStorageError(
                "companion memory database read failed."
            ) from exc
        except (db.DatabaseOpenError, sqlite3.Error) as exc:
            raise CompanionMemoryStorageError(
                "companion memory database read failed."
            ) from exc


class CompanionMemoryService:
    def __init__(
        self,
        config: CompanionConfig,
        *,
        store: _MemoryStore | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(config, CompanionConfig):
            raise ValueError("companion memory requires CompanionConfig.")
        memory_path = (
            store.path
            if store is not None
            else default_memory_path(config.memory_db_path)
        )
        approvals_path = default_companion_path(config.db_path)
        if memory_path == approvals_path:
            raise CompanionError(
                "companion memory database must be separate from "
                "the companion approvals database."
            )
        self.config = config
        self._store = store or _MemoryStore(memory_path)
        self._now = now or _utc_now

    def add(
        self,
        content: str,
        *,
        kind: MemoryKind = "fact",
        tags: Iterable[str] = (),
    ) -> MemoryEntry:
        self._require_enabled()
        if not isinstance(content, str):
            raise ValueError("companion memory content must be a string.")
        cleaned_kind = _validate_kind(kind)
        cleaned_content = _clean_content(content)
        cleaned_tags = _clean_tags(tags)
        return self._store.add(
            cleaned_content,
            kind=cleaned_kind,
            tags=cleaned_tags,
            now=self._current_time(),
        )

    def get(self, memory_id: int) -> MemoryEntry | None:
        self._require_enabled()
        _validate_memory_id(memory_id)
        return self._store.get(memory_id)

    def count(self) -> int:
        self._require_enabled()
        return self._store.count()

    def list(
        self,
        *,
        kind: MemoryKind | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[MemoryEntry, ...]:
        self._require_enabled()
        cleaned_kind = _validate_kind(kind) if kind is not None else None
        _validate_limit(limit, maximum=MAX_LIST_LIMIT, label="list")
        return self._store.list(kind=cleaned_kind, limit=limit)

    def search(
        self,
        query: str,
        *,
        kind: MemoryKind | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
    ) -> tuple[MemoryEntry, ...]:
        self._require_enabled()
        tokens = _query_tokens(query)
        cleaned_kind = _validate_kind(kind) if kind is not None else None
        _validate_limit(limit, maximum=MAX_SEARCH_LIMIT, label="search")
        return self._store.search(
            tokens,
            kind=cleaned_kind,
            limit=limit,
        )

    def search_any(
        self,
        query: str,
        *,
        kind: MemoryKind | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
    ) -> tuple[MemoryEntry, ...]:
        self._require_enabled()
        tokens = _query_tokens(query)
        cleaned_kind = _validate_kind(kind) if kind is not None else None
        _validate_limit(limit, maximum=MAX_SEARCH_LIMIT, label="search")
        return self._store.search_any(
            tokens,
            kind=cleaned_kind,
            limit=limit,
        )

    def delete(self, memory_id: int) -> bool:
        self._require_enabled()
        _validate_memory_id(memory_id)
        return self._store.delete(memory_id, now=self._current_time())

    def clear(self) -> int:
        self._require_enabled()
        return self._store.clear(now=self._current_time())

    def _require_enabled(self) -> None:
        if not (self.config.enabled and self.config.memory):
            raise CompanionMemoryDisabledError(
                "companion memory is disabled; set [companion] enabled=true "
                "and memory=true."
            )

    def _current_time(self) -> datetime:
        value = self._now()
        if not isinstance(value, datetime):
            raise CompanionError(
                "companion memory clock must return a datetime."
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


def _clean_content(content: str) -> str:
    cleaned = redact_text(content, limit=None)
    if not cleaned:
        raise CompanionMemoryValidationError("companion memory content must not be empty.")
    if len(cleaned) > MAX_CONTENT_CHARS:
        raise CompanionMemoryValidationError(
            "companion memory content exceeds "
            f"{MAX_CONTENT_CHARS} characters."
        )
    return cleaned


def _clean_tags(tags: Iterable[str]) -> tuple[str, ...]:
    if isinstance(tags, (str, bytes)) or not isinstance(tags, Iterable):
        raise ValueError("companion memory tags must be an iterable.")
    raw_tags = tuple(tags)
    if len(raw_tags) > MAX_TAGS:
        raise CompanionMemoryValidationError(
            f"companion memory accepts at most {MAX_TAGS} tags."
        )
    cleaned: dict[str, str] = {}
    for raw in raw_tags:
        if not isinstance(raw, str):
            raise ValueError("companion memory tags must be strings.")
        tag = " ".join(raw.strip().split())
        if not tag:
            raise ValueError("companion memory tag must not be empty.")
        if len(tag) > MAX_TAG_CHARS:
            raise CompanionMemoryValidationError(
                "companion memory tag exceeds "
                f"{MAX_TAG_CHARS} characters."
            )
        key = _fold(tag)
        if key not in cleaned:
            cleaned[key] = tag
    return tuple(sorted(cleaned.values()))


def _query_tokens(query: str) -> tuple[str, ...]:
    if not isinstance(query, str):
        raise ValueError("companion memory query must be a string.")
    normalized = _fold(query)
    if not normalized:
        raise ValueError("companion memory query must not be empty.")
    if len(normalized) > MAX_QUERY_CHARS:
        raise CompanionMemoryValidationError(
            "companion memory query exceeds "
            f"{MAX_QUERY_CHARS} characters."
        )
    tokens: list[str] = []
    for token in normalized.split():
        if token not in tokens:
            tokens.append(token)
    if len(tokens) > MAX_QUERY_TOKENS:
        raise CompanionMemoryValidationError(
            "companion memory query accepts at most "
            f"{MAX_QUERY_TOKENS} distinct terms."
        )
    return tuple(tokens)


def _validate_kind(kind: object) -> MemoryKind:
    if kind not in MEMORY_KINDS:
        raise ValueError("memory kind must be fact or preference.")
    return kind  # type: ignore[return-value]


def _validate_memory_id(memory_id: object) -> None:
    if (
        isinstance(memory_id, bool)
        or not isinstance(memory_id, int)
        or memory_id < 1
    ):
        raise ValueError("memory_id must be a positive integer.")


def _validate_limit(limit: object, *, maximum: int, label: str) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= maximum
    ):
        raise ValueError(
            f"memory {label} limit must be between 1 and {maximum}."
        )


def _ensure_schema(conn: sqlite3.Connection) -> None:
    _check_schema_version(conn)
    for statement in _SCHEMA_STATEMENTS:
        conn.execute(statement)
    for statement in _INDEXES:
        conn.execute(statement)
    conn.execute(f"PRAGMA user_version = {MEMORY_SCHEMA_VERSION}")


def _check_schema_version(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version not in (0, MEMORY_SCHEMA_VERSION):
        raise CompanionMemoryStorageError(
            "companion memory database schema version "
            f"{version} is not supported."
        )


def _log_event(
    conn: sqlite3.Connection,
    memory_id: int | None,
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
        "INSERT INTO memory_events (memory_id, event, at, detail_json) "
        "VALUES (?, ?, ?, ?)",
        (memory_id, event, at, detail_json),
    )


def _row_to_memory(row: sqlite3.Row) -> MemoryEntry:
    try:
        raw_tags = json.loads(row["tags_json"])
    except (TypeError, ValueError) as exc:
        raise CompanionMemoryStorageError(
            "stored companion memory is invalid."
        ) from exc
    if not isinstance(raw_tags, list) or not all(
        isinstance(tag, str) for tag in raw_tags
    ):
        raise CompanionMemoryStorageError("stored companion memory is invalid.")
    kind = str(row["kind"])
    if kind not in MEMORY_KINDS:
        raise CompanionMemoryStorageError("stored companion memory is invalid.")
    namespace = str(row["namespace"])
    if namespace != MEMORY_NAMESPACE:
        raise CompanionMemoryStorageError("stored companion memory is invalid.")
    return MemoryEntry(
        id=int(row["id"]),
        namespace=namespace,
        kind=kind,  # type: ignore[arg-type]
        content=str(row["content"]),
        tags=tuple(raw_tags),
        created_at=str(row["created_at"]),
    )


__all__ = [
    "COMPANION_MEMORY_DB_ENV",
    "COMPANION_MEMORY_DB_FILENAME",
    "CompanionMemoryService",
    "DEFAULT_LIST_LIMIT",
    "DEFAULT_SEARCH_LIMIT",
    "MAX_CONTENT_CHARS",
    "MAX_ENTRIES",
    "MAX_LIST_LIMIT",
    "MAX_QUERY_CHARS",
    "MAX_QUERY_TOKENS",
    "MAX_SEARCH_LIMIT",
    "MAX_TAGS",
    "MAX_TAG_CHARS",
    "MEMORY_KINDS",
    "MEMORY_NAMESPACE",
    "MEMORY_SCHEMA_VERSION",
    "MemoryEntry",
    "MemoryKind",
    "default_memory_path",
]
