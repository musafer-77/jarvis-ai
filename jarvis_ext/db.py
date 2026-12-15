"""Shared SQLite connections and bounded write retries for local stores."""

from __future__ import annotations

import random
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator, TypeVar

BUSY_TIMEOUT_MS = 10_000
WRITE_ATTEMPTS = 3
RETRY_BASE_SECONDS = 0.2
MAX_JITTER_SECONDS = 0.05
_LOCK_TOKENS = ("locked", "busy")

T = TypeVar("T")


class DatabaseOpenError(RuntimeError):
    """The database file could not be opened."""


class DatabaseBusy(RuntimeError):
    """Every write attempt timed out waiting for the write lock."""


def is_busy_error(exc: BaseException) -> bool:
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    text = str(exc).lower()
    return any(token in text for token in _LOCK_TOKENS)


@contextmanager
def connection(path: Path, *, write: bool) -> Iterator[sqlite3.Connection]:
    if write and str(path) != ":memory:":
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise DatabaseOpenError("database directory is unavailable") from exc
    try:
        conn = sqlite3.connect(str(path), timeout=BUSY_TIMEOUT_MS / 1000)
    except sqlite3.Error as exc:
        raise DatabaseOpenError("database could not be opened") from exc
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None
    try:
        conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        if write:
            if str(path) != ":memory:":
                conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        if write:
            conn.execute("COMMIT")
    except Exception:
        if write and conn.in_transaction:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
        raise
    finally:
        conn.close()


def run_write(
    path: Path,
    operation: Callable[[sqlite3.Connection], T],
    *,
    prepare: Callable[[sqlite3.Connection], None] | None = None,
    attempts: int | None = None,
) -> T:
    limit = attempts if attempts is not None else WRITE_ATTEMPTS
    last: sqlite3.OperationalError | None = None
    for attempt in range(1, limit + 1):
        try:
            with connection(path, write=True) as conn:
                if prepare is not None:
                    prepare(conn)
                return operation(conn)
        except sqlite3.OperationalError as exc:
            if not is_busy_error(exc):
                raise
            last = exc
            if attempt < limit:
                delay = (RETRY_BASE_SECONDS * attempt) + random.uniform(
                    0.0, MAX_JITTER_SECONDS
                )
                time.sleep(delay)
    raise DatabaseBusy(
        "database write lock was not released after retries"
    ) from last


__all__ = [
    "BUSY_TIMEOUT_MS",
    "DatabaseBusy",
    "DatabaseOpenError",
    "MAX_JITTER_SECONDS",
    "RETRY_BASE_SECONDS",
    "WRITE_ATTEMPTS",
    "connection",
    "is_busy_error",
    "run_write",
]
