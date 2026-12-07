"""SQLite-backed storage for snapshot history."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

from jarvis_ext.history.types import (
    HistoryError,
    HistoryParameters,
    SnapshotHistoryRecord,
    SnapshotOutcome,
)

SCHEMA_VERSION = 2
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
_OUTCOME_COLUMNS = (
    "snapshot_id",
    "payload_sha256",
    "symbol",
    "interval",
    "generated_at",
    "baseline_date",
    "horizon_days",
    "status",
    "target_date",
    "baseline_close",
    "target_close",
    "return_pct",
    "bias",
    "confidence",
    "regime",
    "event_risk_level",
    "source",
    "error",
    "computed_at",
)
_OUTCOMES_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot_outcomes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    payload_sha256 TEXT NOT NULL,
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    baseline_date TEXT,
    horizon_days INTEGER NOT NULL,
    status TEXT NOT NULL,
    target_date TEXT,
    baseline_close REAL NOT NULL,
    target_close REAL,
    return_pct REAL,
    bias TEXT NOT NULL,
    confidence TEXT NOT NULL,
    regime TEXT NOT NULL,
    event_risk_level TEXT,
    source TEXT,
    error TEXT,
    computed_at TEXT NOT NULL,
    UNIQUE(snapshot_id, horizon_days)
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

    def save_outcomes(self, outcomes: Sequence[SnapshotOutcome]) -> int:
        if not outcomes:
            return 0
        for outcome in outcomes:
            _validate_outcome(outcome)
        placeholders = ", ".join("?" for _ in _OUTCOME_COLUMNS)
        columns = ", ".join(_OUTCOME_COLUMNS)
        updates = ", ".join(
            f"{column} = excluded.{column}"
            for column in _OUTCOME_COLUMNS
            if column not in ("snapshot_id", "horizon_days")
        )
        query = (
            f"INSERT INTO snapshot_outcomes ({columns}) VALUES ({placeholders}) "
            f"ON CONFLICT(snapshot_id, horizon_days) DO UPDATE SET {updates}"
        )
        try:
            with self._connection(write=True) as conn:
                for outcome in outcomes:
                    conn.execute(
                        query,
                        tuple(
                            getattr(outcome, column)
                            for column in _OUTCOME_COLUMNS
                        ),
                    )
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not save outcomes."
            ) from exc
        return len(outcomes)

    def list_outcomes(
        self,
        limit: int = 1_000,
        *,
        symbol: str | None = None,
        horizon: int | None = None,
        snapshot_id: int | None = None,
    ) -> tuple[SnapshotOutcome, ...]:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 10_000
        ):
            raise ValueError("outcome limit must be between 1 and 10000.")
        if horizon is not None and (
            isinstance(horizon, bool)
            or not isinstance(horizon, int)
            or horizon < 1
        ):
            raise ValueError("outcome horizon must be a positive integer.")
        if snapshot_id is not None and (
            isinstance(snapshot_id, bool)
            or not isinstance(snapshot_id, int)
            or snapshot_id < 1
        ):
            raise ValueError("snapshot_id must be a positive integer.")
        clauses: list[str] = []
        params: list[object] = []
        if symbol is not None:
            clauses.append("symbol = ?")
            params.append(symbol)
        if horizon is not None:
            clauses.append("horizon_days = ?")
            params.append(horizon)
        if snapshot_id is not None:
            clauses.append("snapshot_id = ?")
            params.append(snapshot_id)
        query = "SELECT * FROM snapshot_outcomes"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY generated_at DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = self._read_rows(
            query, tuple(params), table="snapshot_outcomes"
        )
        return tuple(_row_to_outcome(row) for row in rows)

    def count_outcomes(self) -> int:
        rows = self._read_rows(
            "SELECT COUNT(*) FROM snapshot_outcomes",
            (),
            table="snapshot_outcomes",
        )
        return int(rows[0][0]) if rows else 0

    def _fetch_one(
        self, query: str, params: tuple[object, ...]
    ) -> SnapshotHistoryRecord | None:
        rows = self._read_rows(query, params)
        return _row_to_record(rows[0]) if rows else None

    def _read_rows(
        self,
        query: str,
        params: tuple[object, ...],
        *,
        table: str = "snapshots",
    ) -> list[sqlite3.Row]:
        if not self._has_table(table):
            return []
        try:
            with self._connection(write=False) as conn:
                return conn.execute(query, params).fetchall()
        except sqlite3.Error as exc:
            raise HistoryError(
                "snapshot history database could not be read."
            ) from exc

    def _has_table(self, table: str = "snapshots") -> bool:
        if str(self.path) == ":memory:" or not self.path.exists():
            return False
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = ?",
                    (table,),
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
        conn.execute(
            """
            DELETE FROM snapshot_outcomes
            WHERE snapshot_id NOT IN (SELECT id FROM snapshots)
            """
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
        if version not in (0, 1, SCHEMA_VERSION):
            raise HistoryError(
                f"snapshot history schema version {version} is not supported."
            )
        if not write:
            if version == 0:
                raise HistoryError(
                    "snapshot history schema is not initialized."
                )
            return
        conn.execute(_SCHEMA)
        conn.execute(_OUTCOMES_SCHEMA)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_generated_at "
            "ON snapshots(generated_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_outcomes_horizon "
            "ON snapshot_outcomes(horizon_days, generated_at DESC)"
        )
        if version != SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _validate_outcome(outcome: SnapshotOutcome) -> None:
    if isinstance(outcome.snapshot_id, bool) or not isinstance(
        outcome.snapshot_id, int
    ):
        raise ValueError("outcome snapshot_id must be an integer.")
    if outcome.snapshot_id < 1:
        raise ValueError("outcome snapshot_id must be positive.")
    if isinstance(outcome.horizon_days, bool) or not isinstance(
        outcome.horizon_days, int
    ):
        raise ValueError("outcome horizon_days must be an integer.")
    if outcome.horizon_days < 1:
        raise ValueError("outcome horizon_days must be positive.")
    if outcome.status not in ("complete", "pending", "unavailable"):
        raise ValueError("outcome status is invalid.")
    if outcome.status == "complete" and not outcome.baseline_date:
        raise ValueError("complete outcome baseline_date is required.")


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


def _row_to_outcome(row: sqlite3.Row) -> SnapshotOutcome:
    return SnapshotOutcome(
        id=int(row["id"]),
        snapshot_id=int(row["snapshot_id"]),
        payload_sha256=str(row["payload_sha256"]),
        symbol=str(row["symbol"]),
        interval=str(row["interval"]),
        generated_at=str(row["generated_at"]),
        baseline_date=(
            str(row["baseline_date"])
            if row["baseline_date"] is not None
            else None
        ),
        horizon_days=int(row["horizon_days"]),
        status=str(row["status"]),
        target_date=(
            str(row["target_date"]) if row["target_date"] is not None else None
        ),
        baseline_close=float(row["baseline_close"]),
        target_close=(
            float(row["target_close"])
            if row["target_close"] is not None
            else None
        ),
        return_pct=(
            float(row["return_pct"]) if row["return_pct"] is not None else None
        ),
        bias=str(row["bias"]),
        confidence=str(row["confidence"]),
        regime=str(row["regime"]),
        event_risk_level=(
            str(row["event_risk_level"])
            if row["event_risk_level"] is not None
            else None
        ),
        source=str(row["source"]) if row["source"] is not None else None,
        error=str(row["error"]) if row["error"] is not None else None,
        computed_at=str(row["computed_at"]),
    )


__all__ = ["SCHEMA_VERSION", "SnapshotStore"]
