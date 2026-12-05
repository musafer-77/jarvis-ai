"""SQLite-backed adaptive monitor state."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from jarvis_ext.monitor.errors import MonitorError

SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS monitor_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    day TEXT,
    last_attempt_at TEXT,
    last_success_at TEXT,
    last_error_at TEXT,
    last_skip_at TEXT,
    last_reason TEXT,
    last_error TEXT,
    runs_today INTEGER NOT NULL DEFAULT 0,
    credits_today INTEGER NOT NULL DEFAULT 0
)
"""


@dataclass(frozen=True, slots=True)
class MonitorState:
    day: str | None = None
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error_at: datetime | None = None
    last_skip_at: datetime | None = None
    last_reason: str | None = None
    last_error: str | None = None
    runs_today: int = 0
    credits_today: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "day": self.day,
            "last_attempt_at": _iso(self.last_attempt_at),
            "last_success_at": _iso(self.last_success_at),
            "last_error_at": _iso(self.last_error_at),
            "last_skip_at": _iso(self.last_skip_at),
            "last_reason": self.last_reason,
            "last_error": self.last_error,
            "runs_today": self.runs_today,
            "credits_today": self.credits_today,
        }


class MonitorStateStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> MonitorState:
        if not self._has_table():
            return MonitorState()
        rows = self._read_rows("SELECT * FROM monitor_state WHERE id = 1", ())
        if not rows:
            return MonitorState()
        row = rows[0]
        return MonitorState(
            day=_optional_text(row["day"]),
            last_attempt_at=_parse_optional(row["last_attempt_at"]),
            last_success_at=_parse_optional(row["last_success_at"]),
            last_error_at=_parse_optional(row["last_error_at"]),
            last_skip_at=_parse_optional(row["last_skip_at"]),
            last_reason=_optional_text(row["last_reason"]),
            last_error=_optional_text(row["last_error"]),
            runs_today=int(row["runs_today"]),
            credits_today=int(row["credits_today"]),
        )

    def record_success(
        self,
        now: datetime,
        reason: str,
        credits: int,
    ) -> MonitorState:
        if isinstance(credits, bool) or not isinstance(credits, int):
            raise ValueError("monitor credits must be an integer.")
        if credits < 0:
            raise ValueError("monitor credits must not be negative.")
        state = self.load()
        day = _as_utc(now).date().isoformat()
        runs, total = _rollover(state, day)
        return self._write(
            day=day,
            last_attempt_at=now,
            last_success_at=now,
            last_error_at=state.last_error_at,
            last_skip_at=state.last_skip_at,
            last_reason=reason,
            last_error=state.last_error,
            runs_today=runs + 1,
            credits_today=total + credits,
        )

    def record_skip(self, now: datetime, reason: str) -> MonitorState:
        state = self.load()
        day = _as_utc(now).date().isoformat()
        runs, total = _rollover(state, day)
        return self._write(
            day=day,
            last_attempt_at=now,
            last_success_at=state.last_success_at,
            last_error_at=state.last_error_at,
            last_skip_at=now,
            last_reason=reason,
            last_error=state.last_error,
            runs_today=runs,
            credits_today=total,
        )

    def record_error(
        self,
        now: datetime,
        reason: str,
        error: str,
    ) -> MonitorState:
        state = self.load()
        day = _as_utc(now).date().isoformat()
        runs, total = _rollover(state, day)
        return self._write(
            day=day,
            last_attempt_at=now,
            last_success_at=state.last_success_at,
            last_error_at=now,
            last_skip_at=state.last_skip_at,
            last_reason=reason,
            last_error=error,
            runs_today=runs,
            credits_today=total,
        )

    def _write(
        self,
        *,
        day: str,
        last_attempt_at: datetime,
        last_success_at: datetime | None,
        last_error_at: datetime | None,
        last_skip_at: datetime | None,
        last_reason: str,
        last_error: str | None,
        runs_today: int,
        credits_today: int,
    ) -> MonitorState:
        if not last_reason.strip():
            raise ValueError("monitor reason must not be empty.")
        try:
            with self._connection(write=True) as conn:
                conn.execute(
                    """
                    INSERT INTO monitor_state (
                        id, day, last_attempt_at, last_success_at,
                        last_error_at, last_skip_at, last_reason, last_error,
                        runs_today, credits_today
                    ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        day = excluded.day,
                        last_attempt_at = excluded.last_attempt_at,
                        last_success_at = excluded.last_success_at,
                        last_error_at = excluded.last_error_at,
                        last_skip_at = excluded.last_skip_at,
                        last_reason = excluded.last_reason,
                        last_error = excluded.last_error,
                        runs_today = excluded.runs_today,
                        credits_today = excluded.credits_today
                    """,
                    (
                        day,
                        _iso(last_attempt_at),
                        _iso(last_success_at),
                        _iso(last_error_at),
                        _iso(last_skip_at),
                        last_reason,
                        last_error,
                        runs_today,
                        credits_today,
                    ),
                )
        except sqlite3.Error as exc:
            raise MonitorError(
                "monitor state database could not save state."
            ) from exc
        return self.load()

    def _read_rows(
        self,
        query: str,
        params: tuple[object, ...],
    ) -> list[sqlite3.Row]:
        if not self._has_table():
            return []
        try:
            with self._connection(write=False) as conn:
                return conn.execute(query, params).fetchall()
        except sqlite3.Error as exc:
            raise MonitorError(
                "monitor state database could not be read."
            ) from exc

    def _has_table(self) -> bool:
        if str(self.path) == ":memory:" or not self.path.exists():
            return False
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'monitor_state'"
                ).fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise MonitorError(
                "monitor state database could not be read."
            ) from exc
        return row is not None

    @contextmanager
    def _connection(self, *, write: bool) -> Iterator[sqlite3.Connection]:
        if write and str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
        except sqlite3.Error as exc:
            raise MonitorError(
                "monitor state database could not be opened."
            ) from exc
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 5000")
            if write and str(self.path) != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
            if write:
                self._ensure_schema(conn)
            yield conn
            if write:
                conn.commit()
        except sqlite3.Error as exc:
            if write:
                conn.rollback()
            raise MonitorError(
                "monitor state database is unavailable."
            ) from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version not in (0, SCHEMA_VERSION):
            raise MonitorError(
                f"monitor state schema version {version} is not supported."
            )
        conn.execute(_SCHEMA)
        if version == 0:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _rollover(state: MonitorState, day: str) -> tuple[int, int]:
    if state.day == day:
        return state.runs_today, state.credits_today
    return 0, 0


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return _as_utc(value).isoformat(timespec="seconds")


def _parse_optional(value: object) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text else None


__all__ = ["MonitorState", "MonitorStateStore", "SCHEMA_VERSION"]
