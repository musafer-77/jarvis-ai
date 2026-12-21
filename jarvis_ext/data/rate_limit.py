"""Cross-process rolling-window rate limiting backed by SQLite."""

from __future__ import annotations

import math
import os
import sqlite3
import time
from pathlib import Path
from typing import Callable, Protocol

from jarvis_ext import db

TWELVE_DATA_RATE_LIMIT_DB_ENV = "JARVIS_TWELVE_DATA_RATE_LIMIT_DB"
TWELVE_DATA_RATE_LIMIT_DB_FILENAME = "twelve_data_rate_limit.sqlite3"
TWELVE_DATA_LIMIT = 8
TWELVE_DATA_WINDOW_SECONDS = 60.5
SCHEMA_VERSION = 1
_REPO_ROOT = Path(__file__).resolve().parents[2]

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS rate_limit_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acquired_at REAL NOT NULL,
        cost INTEGER NOT NULL CHECK(cost > 0)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_rate_limit_events_acquired_at "
    "ON rate_limit_events(acquired_at)",
)


class RateLimitError(RuntimeError):
    """Raised when shared rate-limit state cannot be updated safely."""


class RateLimiter(Protocol):
    def acquire(self, cost: int = 1) -> None: ...


def default_twelve_data_rate_limit_path() -> Path:
    override = os.environ.get(TWELVE_DATA_RATE_LIMIT_DB_ENV, "").strip()
    if override:
        if override == ":memory:":
            raise RateLimitError("rate limiter database must be a file path.")
        try:
            return _resolved_file_path(Path(override).expanduser())
        except RateLimitError:
            raise
        except Exception as exc:
            raise RateLimitError(
                "rate limiter database path is invalid."
            ) from exc
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise RateLimitError(
            "OpenJarvis data directory is unavailable."
        ) from exc
    try:
        return _resolved_file_path(
            get_data_dir() / TWELVE_DATA_RATE_LIMIT_DB_FILENAME
        )
    except RateLimitError:
        raise
    except Exception as exc:
        raise RateLimitError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def default_twelve_data_limiter() -> "SqliteRollingRateLimiter":
    return SqliteRollingRateLimiter(
        default_twelve_data_rate_limit_path(),
        limit=TWELVE_DATA_LIMIT,
        window_seconds=TWELVE_DATA_WINDOW_SECONDS,
    )


class SqliteRollingRateLimiter:
    """Reserve costs against a shared rolling window in SQLite."""

    def __init__(
        self,
        path: str | Path,
        *,
        limit: int = TWELVE_DATA_LIMIT,
        window_seconds: float = TWELVE_DATA_WINDOW_SECONDS,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("rate limit must be a positive integer.")
        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, (int, float))
            or not math.isfinite(window_seconds)
            or window_seconds <= 0
        ):
            raise ValueError(
                "rate limit window must be a positive finite number."
            )
        if str(path) == ":memory:":
            raise ValueError("rate limiter database must be a file path.")
        self.path = _resolved_file_path(Path(path))
        self.limit = limit
        self.window_seconds = float(window_seconds)
        self._clock = clock or time.time
        self._sleep = sleep or time.sleep

    def acquire(self, cost: int = 1) -> None:
        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
            raise ValueError("rate limit cost must be a positive integer.")
        if cost > self.limit:
            raise ValueError(
                "rate limit cost must not exceed the window limit."
            )
        while True:
            wait = self._reserve(cost)
            if wait is None:
                return
            self._sleep(max(wait, 0.001))

    def _reserve(self, cost: int) -> float | None:
        def operation(conn: sqlite3.Connection) -> float | None:
            now = float(self._clock())
            cutoff = now - self.window_seconds
            conn.execute(
                "DELETE FROM rate_limit_events WHERE acquired_at <= ?",
                (cutoff,),
            )
            row = conn.execute(
                "SELECT COALESCE(SUM(cost), 0), MIN(acquired_at) "
                "FROM rate_limit_events"
            ).fetchone()
            used = int(row[0])
            if used + cost <= self.limit:
                conn.execute(
                    "INSERT INTO rate_limit_events (acquired_at, cost) "
                    "VALUES (?, ?)",
                    (now, cost),
                )
                return None
            oldest = float(row[1])
            return oldest + self.window_seconds - now

        try:
            return db.run_write(
                self.path,
                operation,
                prepare=self._ensure_schema,
            )
        except db.DatabaseOpenError as exc:
            raise RateLimitError(
                "rate limiter database could not be opened."
            ) from exc
        except db.DatabaseBusy as exc:
            raise RateLimitError(
                "rate limiter database stayed locked after retries."
            ) from exc
        except sqlite3.Error as exc:
            raise RateLimitError(
                "rate limiter database could not record a request."
            ) from exc

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version not in (0, SCHEMA_VERSION):
            raise RateLimitError(
                f"rate limiter schema version {version} is not supported."
            )
        if version == 0:
            existing = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone()
            if existing is not None:
                raise RateLimitError(
                    "rate limiter database contains existing tables "
                    "without a supported schema."
                )
        for statement in _SCHEMA:
            conn.execute(statement)
        if version < SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _resolved_file_path(path: Path) -> Path:
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise RateLimitError("rate limiter database path is invalid.") from exc
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise RateLimitError(
        "rate limiter database must not live inside the repository."
    )


__all__ = [
    "RateLimitError",
    "RateLimiter",
    "SCHEMA_VERSION",
    "SqliteRollingRateLimiter",
    "TWELVE_DATA_LIMIT",
    "TWELVE_DATA_RATE_LIMIT_DB_ENV",
    "TWELVE_DATA_RATE_LIMIT_DB_FILENAME",
    "TWELVE_DATA_WINDOW_SECONDS",
    "default_twelve_data_limiter",
    "default_twelve_data_rate_limit_path",
]
