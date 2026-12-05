"""SQLite-backed alert delivery state."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from jarvis_ext.alerts.types import Alert, AlertError

SCHEMA_VERSION = 1
_SCHEMA = """
CREATE TABLE IF NOT EXISTS alert_deliveries (
    fingerprint     TEXT NOT NULL,
    sink            TEXT NOT NULL,
    record_id       INTEGER,
    severity        TEXT NOT NULL,
    first_seen_at   TEXT NOT NULL,
    last_attempt_at TEXT NOT NULL,
    sent_at         TEXT,
    error           TEXT,
    payload_json    TEXT NOT NULL,
    PRIMARY KEY (fingerprint, sink)
)
"""


@dataclass(frozen=True, slots=True)
class PendingDelivery:
    alert: Alert
    sink: str
    error: str | None


class AlertStateStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def last_sent_at(self, fingerprint: str) -> datetime | None:
        rows = self._read_rows(
            "SELECT MAX(sent_at) FROM alert_deliveries "
            "WHERE fingerprint = ? AND sent_at IS NOT NULL",
            (fingerprint,),
        )
        if not rows or rows[0][0] is None:
            return None
        return _parse_time(str(rows[0][0]))

    def is_sent(self, fingerprint: str, sink: str) -> bool:
        rows = self._read_rows(
            "SELECT 1 FROM alert_deliveries "
            "WHERE fingerprint = ? AND sink = ? AND sent_at IS NOT NULL",
            (fingerprint, sink),
        )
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
                        fingerprint, sink, record_id, severity,
                        first_seen_at, last_attempt_at, sent_at, error,
                        payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(fingerprint, sink) DO UPDATE SET
                        record_id = excluded.record_id,
                        severity = excluded.severity,
                        last_attempt_at = excluded.last_attempt_at,
                        sent_at = COALESCE(
                            alert_deliveries.sent_at,
                            excluded.sent_at
                        ),
                        error = excluded.error,
                        payload_json = excluded.payload_json
                    """,
                    (
                        alert.fingerprint,
                        sink,
                        alert.record_id,
                        alert.severity,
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
            raise AlertError(
                "alert state database could not be read."
            ) from exc

    def _has_table(self) -> bool:
        if str(self.path) == ":memory:" or not self.path.exists():
            return False
        try:
            conn = sqlite3.connect(str(self.path), timeout=5.0)
            try:
                row = conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'alert_deliveries'"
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
        if version not in (0, SCHEMA_VERSION):
            raise AlertError(
                f"alert state schema version {version} is not supported."
            )
        if not write:
            if version != SCHEMA_VERSION:
                raise AlertError("alert state schema is not initialized.")
            return
        conn.execute(_SCHEMA)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alert_sent_at "
            "ON alert_deliveries(sent_at)"
        )
        if version == 0:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _format_time(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


__all__ = ["AlertStateStore", "PendingDelivery", "SCHEMA_VERSION"]
