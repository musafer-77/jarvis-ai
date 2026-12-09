"""SQLite-backed alert delivery state."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from jarvis_ext.alerts.types import (
    PRIORITY_RANK,
    Alert,
    AlertError,
    AlertPriority,
    AlertSeverity,
)

SCHEMA_VERSION = 2
_SCHEMA = """
CREATE TABLE IF NOT EXISTS alert_deliveries (
    fingerprint     TEXT NOT NULL,
    sink            TEXT NOT NULL,
    record_id       INTEGER,
    severity        TEXT NOT NULL,
    priority        TEXT NOT NULL,
    first_seen_at   TEXT NOT NULL,
    last_attempt_at TEXT NOT NULL,
    sent_at         TEXT,
    error           TEXT,
    payload_json    TEXT NOT NULL,
    PRIMARY KEY (fingerprint, sink, priority)
);

CREATE TABLE IF NOT EXISTS alert_conditions (
    fingerprint         TEXT PRIMARY KEY,
    first_seen_at       TEXT NOT NULL,
    last_seen_at        TEXT NOT NULL,
    last_sent_at        TEXT,
    last_priority       TEXT NOT NULL,
    suppressed_count    INTEGER NOT NULL DEFAULT 0,
    last_escalated_at   TEXT,
    record_id           INTEGER,
    severity            TEXT NOT NULL,
    payload_json        TEXT NOT NULL
)
"""


@dataclass(frozen=True, slots=True)
class PendingDelivery:
    alert: Alert
    sink: str
    error: str | None


@dataclass(frozen=True, slots=True)
class AlertCondition:
    fingerprint: str
    first_seen_at: datetime
    last_seen_at: datetime
    last_sent_at: datetime | None
    last_priority: AlertPriority
    suppressed_count: int
    last_escalated_at: datetime | None
    severity: AlertSeverity = "high"
    record_id: int | None = None


class AlertStateStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def last_sent_at(
        self,
        fingerprint: str,
        priority: AlertPriority | None = None,
    ) -> datetime | None:
        query = (
            "SELECT MAX(sent_at) FROM alert_deliveries "
            "WHERE fingerprint = ? AND sent_at IS NOT NULL"
        )
        params: list[object] = [fingerprint]
        if priority is not None:
            query += " AND priority = ?"
            params.append(priority)
        rows = self._read_rows(query, tuple(params))
        if not rows or rows[0][0] is None:
            return None
        return _parse_time(str(rows[0][0]))

    def is_sent(
        self,
        fingerprint: str,
        sink: str,
        priority: AlertPriority | None = None,
    ) -> bool:
        query = (
            "SELECT 1 FROM alert_deliveries "
            "WHERE fingerprint = ? AND sink = ? AND sent_at IS NOT NULL"
        )
        params: list[object] = [fingerprint, sink]
        if priority is not None:
            query += " AND priority = ?"
            params.append(priority)
        rows = self._read_rows(query, tuple(params))
        return bool(rows)

    def latest_sent_at(self) -> datetime | None:
        rows = self._read_rows(
            "SELECT MAX(sent_at) FROM alert_deliveries "
            "WHERE sent_at IS NOT NULL",
            (),
        )
        if not rows or rows[0][0] is None:
            return None
        return _parse_time(str(rows[0][0]))

    def condition(self, fingerprint: str) -> AlertCondition | None:
        rows = self._read_rows(
            "SELECT * FROM alert_conditions WHERE fingerprint = ?",
            (fingerprint,),
            table="alert_conditions",
        )
        return _row_to_condition(rows[0]) if rows else None

    def list_conditions(self, limit: int = 10) -> tuple[AlertCondition, ...]:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 1000
        ):
            raise ValueError("condition limit must be between 1 and 1000.")
        rows = self._read_rows(
            "SELECT * FROM alert_conditions "
            "ORDER BY last_seen_at DESC LIMIT ?",
            (limit,),
            table="alert_conditions",
        )
        return tuple(_row_to_condition(row) for row in rows)

    def condition_count(self) -> int:
        rows = self._read_rows(
            "SELECT COUNT(*) FROM alert_conditions",
            (),
            table="alert_conditions",
        )
        return int(rows[0][0]) if rows else 0

    def record_suppression(
        self,
        alert: Alert,
        priority: AlertPriority,
        now: datetime,
        suppressed_count: int,
    ) -> None:
        self._record_condition(
            alert,
            priority,
            now,
            suppressed_count=suppressed_count,
            sent=False,
            escalated=False,
        )

    def record_sent(
        self,
        alert: Alert,
        priority: AlertPriority,
        now: datetime,
    ) -> None:
        self._record_condition(
            alert,
            priority,
            now,
            suppressed_count=0,
            sent=True,
            escalated=False,
        )

    def record_escalated(
        self,
        alert: Alert,
        priority: AlertPriority,
        now: datetime,
    ) -> None:
        self._record_condition(
            alert,
            priority,
            now,
            suppressed_count=0,
            sent=False,
            escalated=True,
        )

    def pending(self, limit: int = 50) -> tuple[PendingDelivery, ...]:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 1000
        ):
            raise ValueError("pending limit must be between 1 and 1000.")
        rows = self._read_rows(
            "SELECT sink, error, payload_json FROM alert_deliveries "
            "WHERE sent_at IS NULL ORDER BY last_attempt_at ASC LIMIT ?",
            (limit,),
        )
        pending: list[PendingDelivery] = []
        for row in rows:
            try:
                payload = json.loads(str(row["payload_json"]))
                alert = Alert.from_dict(payload)
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise AlertError(
                    "alert state contains an invalid pending alert."
                ) from exc
            pending.append(
                PendingDelivery(
                    alert=alert,
                    sink=str(row["sink"]),
                    error=(
                        str(row["error"])
                        if row["error"] is not None
                        else None
                    ),
                )
            )
        return tuple(pending)

    def pending_count(self) -> int:
        rows = self._read_rows(
            "SELECT COUNT(*) FROM alert_deliveries WHERE sent_at IS NULL",
            (),
        )
        return int(rows[0][0]) if rows else 0

    def mark_sent(self, alert: Alert, sink: str, now: datetime) -> None:
        self._record(alert, sink, now, sent=True, error=None)

    def mark_failed(
        self,
        alert: Alert,
        sink: str,
        now: datetime,
        error: str,
    ) -> None:
        self._record(alert, sink, now, sent=False, error=error)

    def _record(
        self,
        alert: Alert,
        sink: str,
        now: datetime,
        *,
        sent: bool,
        error: str | None,
    ) -> None:
        if not sink.strip():
            raise ValueError("alert sink name must not be empty.")
        timestamp = _format_time(now)
        payload_json = json.dumps(
            alert.to_dict(),
            ensure_ascii=True,
            sort_keys=True,
            default=str,
        )
        try:
            with self._connection(write=True) as conn:
                conn.execute(
                    """
                    INSERT INTO alert_deliveries (
                        fingerprint, sink, record_id, severity, priority,
                        first_seen_at, last_attempt_at, sent_at, error,
                        payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(fingerprint, sink, priority) DO UPDATE SET
                        record_id = excluded.record_id,
                        severity = excluded.severity,
                        last_attempt_at = excluded.last_attempt_at,
                        sent_at = COALESCE(
                            excluded.sent_at,
                            alert_deliveries.sent_at
                        ),
                        error = excluded.error,
                        payload_json = excluded.payload_json
                    """,
                    (
                        alert.fingerprint,
                        sink,
                        alert.record_id,
                        alert.severity,
                        alert.priority,
                        timestamp,
                        timestamp,
                        timestamp if sent else None,
                        error,
                        payload_json,
                    ),
                )
        except sqlite3.Error as exc:
            raise AlertError(
                "alert state database could not save delivery state."
            ) from exc

    def _record_condition(
        self,
        alert: Alert,
        priority: AlertPriority,
        now: datetime,
        *,
        suppressed_count: int,
        sent: bool,
        escalated: bool,
    ) -> None:
        if priority not in PRIORITY_RANK:
            raise ValueError("alert condition priority is invalid.")
        timestamp = _format_time(now)
        payload_json = json.dumps(
            alert.to_dict(),
            ensure_ascii=True,
            sort_keys=True,
            default=str,
        )
        try:
            with self._connection(write=True) as conn:
                conn.execute(
                    """
                    INSERT INTO alert_conditions (
                        fingerprint, first_seen_at, last_seen_at,
                        last_sent_at, last_priority, suppressed_count,
                        last_escalated_at, record_id, severity,
                        payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(fingerprint) DO UPDATE SET
                        last_seen_at = excluded.last_seen_at,
                        last_sent_at = COALESCE(
                            excluded.last_sent_at,
                            alert_conditions.last_sent_at
                        ),
                        last_priority = excluded.last_priority,
                        suppressed_count = excluded.suppressed_count,
                        last_escalated_at = COALESCE(
                            excluded.last_escalated_at,
                            alert_conditions.last_escalated_at
                        ),
                        record_id = excluded.record_id,
                        severity = excluded.severity,
                        payload_json = excluded.payload_json
                    """,
                    (
                        alert.fingerprint,
                        timestamp,
                        timestamp,
                        timestamp if sent else None,
                        priority,
                        suppressed_count,
                        timestamp if escalated else None,
                        alert.record_id,
                        alert.severity,
                        payload_json,
                    ),
                )
        except sqlite3.Error as exc:
            raise AlertError(
                "alert state database could not save condition state."
            ) from exc

    def ensure_schema(self) -> None:
        with self._connection(write=True):
            pass

    def _read_rows(
        self,
        query: str,
        params: tuple[object, ...],
        *,
        table: str = "alert_deliveries",
    ) -> list[sqlite3.Row]:
        if not self._has_table(table):
            return []
        try:
            with self._connection(write=False) as conn:
                return conn.execute(query, params).fetchall()
        except sqlite3.Error as exc:
            raise AlertError(
                "alert state database could not be read."
            ) from exc

    def _has_table(self, table: str) -> bool:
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
            raise AlertError(
                "alert state database could not be read."
            ) from exc
        return row is not None

    @contextmanager
    def _connection(self, *, write: bool) -> Iterator[sqlite3.Connection]:
        if write and str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
        except sqlite3.Error as exc:
            raise AlertError(
                "alert state database could not be opened."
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
            raise AlertError(
                "alert state database is unavailable."
            ) from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def _ensure_schema(
        self,
        conn: sqlite3.Connection,
        *,
        write: bool,
    ) -> None:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version not in (0, 1, SCHEMA_VERSION):
            raise AlertError(
                f"alert state schema version {version} is not supported."
            )
        if not write:
            if version == 0:
                raise AlertError("alert state schema is not initialized.")
            return
        columns = {
            str(row[1])
            for row in conn.execute("PRAGMA table_info(alert_deliveries)")
        }
        if version == 1 and columns and "priority" not in columns:
            conn.execute(
                "ALTER TABLE alert_deliveries "
                "RENAME TO alert_deliveries_v1"
            )
            conn.executescript(_SCHEMA)
            conn.execute(
                """
                INSERT INTO alert_deliveries (
                    fingerprint, sink, record_id, severity, priority,
                    first_seen_at, last_attempt_at, sent_at, error,
                    payload_json
                )
                SELECT
                    fingerprint, sink, record_id, severity, 'high',
                    first_seen_at, last_attempt_at, sent_at, error,
                    payload_json
                FROM alert_deliveries_v1
                """
            )
            conn.execute("DROP TABLE alert_deliveries_v1")
        else:
            conn.executescript(_SCHEMA)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alert_sent_at "
            "ON alert_deliveries(sent_at)"
        )
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _row_to_condition(row: sqlite3.Row) -> AlertCondition:
    priority = str(row["last_priority"])
    if priority not in PRIORITY_RANK:
        raise AlertError("alert condition priority is invalid.")
    severity = str(row["severity"])
    if severity not in ("low", "medium", "high"):
        raise AlertError("alert condition severity is invalid.")
    record_id = row["record_id"]
    return AlertCondition(
        fingerprint=str(row["fingerprint"]),
        first_seen_at=_parse_time(str(row["first_seen_at"])),
        last_seen_at=_parse_time(str(row["last_seen_at"])),
        last_sent_at=(
            _parse_time(str(row["last_sent_at"]))
            if row["last_sent_at"] is not None
            else None
        ),
        last_priority=priority,  # type: ignore[arg-type]
        suppressed_count=int(row["suppressed_count"]),
        last_escalated_at=(
            _parse_time(str(row["last_escalated_at"]))
            if row["last_escalated_at"] is not None
            else None
        ),
        severity=severity,  # type: ignore[arg-type]
        record_id=int(record_id) if record_id is not None else None,
    )


def _format_time(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


__all__ = [
    "AlertCondition",
    "AlertStateStore",
    "PendingDelivery",
    "SCHEMA_VERSION",
]
