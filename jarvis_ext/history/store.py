"""SQLite-backed storage for snapshot history."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from jarvis_ext.history.types import (
    HistoryError,
    HistoryParameters,
    SnapshotHistoryRecord,
)

SCHEMA_VERSION = 1
_COLUMNS = (
    "recorded_at",
    "generated_at",
    "rules_version",
    "symbol",
    "interval",
    "bias",
    "confidence",
    "regime",
    "close",
    "change_pct",
    "event_risk_level",
    "event_blackout",
    "missing_count",
    "warning_count",
    "surprise_events",
    "reaction_events",
    "payload_sha256",
    "payload_json",
)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL,
    bias TEXT NOT NULL,
    confidence TEXT NOT NULL,
    regime TEXT NOT NULL,
    close REAL NOT NULL,
    change_pct REAL,
    event_risk_level TEXT,
    event_blackout INTEGER NOT NULL,
    missing_count INTEGER NOT NULL,
    warning_count INTEGER NOT NULL,
    surprise_events INTEGER NOT NULL,
    reaction_events INTEGER NOT NULL,
    payload_sha256 TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL
)
"""


class SnapshotStore:
    def __init__(
        self,
        path: str | Path,
        params: HistoryParameters | None = None,
    ) -> None:
        self.path = Path(path)
        self.params = params or HistoryParameters()

    def save(
        self, record: SnapshotHistoryRecord
    ) -> tuple[SnapshotHistoryRecord, bool]:
        values = tuple(getattr(record, column) for column in _COLUMNS)
        placeholders = ", ".join("?" for _ in _COLUMNS)
        columns = ", ".join(_COLUMNS)
        try:
            with self._connection(write=True) as conn:
                try:
                    cursor = conn.execute(
                        f"INSERT INTO snapshots ({columns}) VALUES ({placeholders})",
                        values,
                    )
                except sqlite3.IntegrityError:
                    row = conn.execute(
                        "SELECT * FROM snapshots WHERE payload_sha256 = ?",
                        (record.payload_sha256,),
                    ).fetchone()
                    if row is None:
                        raise
                    return _row_to_record(row), False
                new_id = int(cursor.lastrowid)
                self._prune(conn)
                row = conn.execute(
                    "SELECT * FROM snapshots WHERE id = ?", (new_id,)
                ).fetchone()
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not save the record."
            ) from exc
        if row is None:
            raise HistoryError("snapshot history record disappeared after saving.")
        return _row_to_record(row), True

    def latest(
        self,
        *,
        symbol: str | None = None,
        interval: str | None = None,
    ) -> SnapshotHistoryRecord | None:
        rows = self.list(limit=1, symbol=symbol, interval=interval)
        return rows[0] if rows else None

    def previous(
        self,
        record_id: int,
        *,
        symbol: str | None = None,
        interval: str | None = None,
    ) -> SnapshotHistoryRecord | None:
        if isinstance(record_id, bool) or not isinstance(record_id, int):
            raise ValueError("record_id must be an integer.")
        clauses = ["id < ?"]
        params: list[object] = [record_id]
        if symbol is not None:
            clauses.append("symbol = ?")
            params.append(symbol)
        if interval is not None:
            clauses.append("interval = ?")
            params.append(interval)
        query = (
            "SELECT * FROM snapshots WHERE "
            + " AND ".join(clauses)
            + " ORDER BY id DESC LIMIT 1"
        )
        return self._fetch_one(query, tuple(params))

    def list(
        self,
        limit: int = 10,
        *,
        symbol: str | None = None,
        interval: str | None = None,
    ) -> tuple[SnapshotHistoryRecord, ...]:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 1_000
        ):
            raise ValueError("history limit must be between 1 and 1000.")
        clauses: list[str] = []
        params: list[object] = []
        if symbol is not None:
            clauses.append("symbol = ?")
            params.append(symbol)
        if interval is not None:
            clauses.append("interval = ?")
            params.append(interval)
        query = "SELECT * FROM snapshots"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = self._read_rows(query, tuple(params))
        return tuple(_row_to_record(row) for row in rows)

    def count(self) -> int:
        rows = self._read_rows("SELECT COUNT(*) FROM snapshots", ())
        return int(rows[0][0]) if rows else 0

    def _fetch_one(
        self, query: str, params: tuple[object, ...]
    ) -> SnapshotHistoryRecord | None:
        rows = self._read_rows(query, params)
        return _row_to_record(rows[0]) if rows else None

    def _read_rows(
        self, query: str, params: tuple[object, ...]
    ) -> list[sqlite3.Row]:
        if not self._has_table():
            return []
        try:
            with self._connection(write=False) as conn:
                return conn.execute(query, params).fetchall()
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not be read."
            ) from exc

    def _has_table(self) -> bool:
        if str(self.path) == ":memory:" or not self.path.exists():
            return False
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'snapshots'"
                ).fetchone()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not be read."
            ) from exc
        return row is not None

    def _prune(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            DELETE FROM snapshots
            WHERE id NOT IN (
                SELECT id FROM snapshots ORDER BY id DESC LIMIT ?
            )
            """,
            (self.params.retention,),
        )

    @contextmanager
    def _connection(self, *, write: bool) -> Iterator[sqlite3.Connection]:
        if write and str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not be opened."
            ) from exc
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout = 5000")
            if write and str(self.path) != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
            self._ensure_schema(conn, write=write)
            yield conn
            if write:
                conn.commit()
        except sqlite3.Error as exc:
            if write:
                conn.rollback()
            raise HistoryError(
                "snapshot history database is unavailable."
            ) from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_schema(
        self, conn: sqlite3.Connection, *, write: bool
    ) -> None:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version not in (0, SCHEMA_VERSION):
            raise HistoryError(
                f"snapshot history schema version {version} is not supported."
            )
        if not write:
            if version != SCHEMA_VERSION:
                raise HistoryError(
                    "snapshot history schema is not initialized."
                )
            return
        conn.execute(_SCHEMA)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_generated_at "
            "ON snapshots(generated_at DESC)"
        )
        if version == 0:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _row_to_record(row: sqlite3.Row) -> SnapshotHistoryRecord:
    return SnapshotHistoryRecord(
        id=int(row["id"]),
        recorded_at=str(row["recorded_at"]),
        generated_at=str(row["generated_at"]),
        rules_version=str(row["rules_version"]),
        symbol=str(row["symbol"]),
        interval=str(row["interval"]),
        bias=str(row["bias"]),
        confidence=str(row["confidence"]),
        regime=str(row["regime"]),
        close=float(row["close"]),
        change_pct=(
            float(row["change_pct"])
            if row["change_pct"] is not None
            else None
        ),
        event_risk_level=(
            str(row["event_risk_level"])
            if row["event_risk_level"] is not None
            else None
        ),
        event_blackout=bool(row["event_blackout"]),
        missing_count=int(row["missing_count"]),
        warning_count=int(row["warning_count"]),
        surprise_events=int(row["surprise_events"]),
        reaction_events=int(row["reaction_events"]),
        payload_sha256=str(row["payload_sha256"]),
        payload_json=str(row["payload_json"]),
    )


__all__ = ["SCHEMA_VERSION", "SnapshotStore"]
