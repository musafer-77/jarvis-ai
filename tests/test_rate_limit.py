from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from jarvis_ext.data.rate_limit import (
    TWELVE_DATA_RATE_LIMIT_DB_ENV,
    TWELVE_DATA_RATE_LIMIT_DB_FILENAME,
    RateLimitError,
    SqliteRollingRateLimiter,
    default_twelve_data_rate_limit_path,
)


class _Clock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _rows(path: Path) -> list[tuple[float, int]]:
    with sqlite3.connect(str(path)) as conn:
        return [
            (float(row[0]), int(row[1]))
            for row in conn.execute(
                "SELECT acquired_at, cost FROM rate_limit_events "
                "ORDER BY acquired_at"
            )
        ]


def test_allows_requests_within_limit(tmp_path: Path) -> None:
    clock = _Clock()
    limiter = SqliteRollingRateLimiter(
        tmp_path / "limit.sqlite3",
        limit=3,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )

    for _ in range(3):
        limiter.acquire()

    assert clock.sleeps == []
    assert _rows(tmp_path / "limit.sqlite3") == [
        (1000.0, 1),
        (1000.0, 1),
        (1000.0, 1),
    ]


def test_waits_until_oldest_reservation_expires(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    clock = _Clock(1000.0)
    limiter = SqliteRollingRateLimiter(
        path,
        limit=2,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    limiter.acquire()
    clock.now = 1001.0
    limiter.acquire()

    limiter.acquire()

    assert clock.sleeps == [pytest.approx(59.5)]
    assert clock.now == pytest.approx(1060.5)
    assert _rows(path) == [
        (pytest.approx(1001.0), 1),
        (pytest.approx(1060.5), 1),
    ]


def test_expired_entries_are_pruned(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    clock = _Clock(1000.0)
    limiter = SqliteRollingRateLimiter(
        path,
        limit=1,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    limiter.acquire()
    clock.now = 1061.0

    limiter.acquire()

    assert clock.sleeps == []
    assert _rows(path) == [(1061.0, 1)]


def test_cost_reservation_blocks_until_window(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    clock = _Clock(1000.0)
    limiter = SqliteRollingRateLimiter(
        path,
        limit=4,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    limiter.acquire(3)
    clock.now = 1030.0

    limiter.acquire(2)

    assert clock.sleeps == [pytest.approx(30.5)]
    assert _rows(path) == [(pytest.approx(1060.5), 2)]


def test_cost_above_limit_is_rejected(tmp_path: Path) -> None:
    limiter = SqliteRollingRateLimiter(
        tmp_path / "limit.sqlite3",
        limit=2,
        window_seconds=60.5,
    )
    with pytest.raises(ValueError, match="must not exceed"):
        limiter.acquire(3)
    with pytest.raises(ValueError, match="positive integer"):
        limiter.acquire(0)


def test_invalid_configuration_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    with pytest.raises(ValueError, match="positive integer"):
        SqliteRollingRateLimiter(path, limit=0)
    with pytest.raises(ValueError, match="positive finite"):
        SqliteRollingRateLimiter(path, window_seconds=0)
    with pytest.raises(ValueError, match="positive finite"):
        SqliteRollingRateLimiter(path, window_seconds=float("inf"))
    with pytest.raises(ValueError, match="positive finite"):
        SqliteRollingRateLimiter(path, window_seconds=float("nan"))
    with pytest.raises(ValueError, match="file path"):
        SqliteRollingRateLimiter(":memory:")


def test_separate_instances_share_state(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    clock = _Clock(1000.0)
    first = SqliteRollingRateLimiter(
        path,
        limit=2,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    second = SqliteRollingRateLimiter(
        path,
        limit=2,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    first.acquire()
    first.acquire()

    second.acquire()

    assert clock.sleeps == [pytest.approx(60.5)]
    assert _rows(path) == [(pytest.approx(1060.5), 1)]


def test_requests_share_state_across_processes(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    clock = _Clock(1000.0)
    limiter = SqliteRollingRateLimiter(
        path,
        limit=2,
        window_seconds=60.5,
        clock=clock,
        sleep=clock.sleep,
    )
    limiter.acquire()
    limiter.acquire()

    script = (
        "clock = {'now': 1000.0}\n"
        "def now():\n"
        "    return clock['now']\n"
        "def sleep(seconds):\n"
        "    clock['now'] += seconds\n"
        "from jarvis_ext.data.rate_limit import SqliteRollingRateLimiter\n"
        f"SqliteRollingRateLimiter({str(path)!r}, limit=2, "
        "window_seconds=60.5, clock=now, sleep=sleep).acquire()\n"
        "print(clock['now'])\n"
    )
    env = os.environ.copy()
    root = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(root), env.get("PYTHONPATH", "")) if part
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        check=True,
        timeout=20,
        capture_output=True,
        text=True,
    )

    assert result.stdout.strip() == "1060.5"
    assert _rows(path) == [(pytest.approx(1060.5), 1)]


def test_unopenable_database_raises_rate_limit_error(tmp_path: Path) -> None:
    path = tmp_path / "directory.sqlite3"
    path.mkdir()
    limiter = SqliteRollingRateLimiter(path)

    with pytest.raises(RateLimitError):
        limiter.acquire()


def test_schema_version_mismatch_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    with sqlite3.connect(str(path)) as conn:
        conn.execute("PRAGMA user_version = 99")
    limiter = SqliteRollingRateLimiter(path)

    with pytest.raises(RateLimitError, match="schema version 99"):
        limiter.acquire()


def test_existing_unrelated_database_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "limit.sqlite3"
    with sqlite3.connect(str(path)) as conn:
        conn.execute("CREATE TABLE unrelated (id INTEGER)")
    limiter = SqliteRollingRateLimiter(path)

    with pytest.raises(RateLimitError, match="existing tables"):
        limiter.acquire()

    with sqlite3.connect(str(path)) as conn:
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        ]
    assert tables == ["unrelated"]


def test_constructor_rejects_repository_path() -> None:
    root = Path(__file__).resolve().parents[1]

    with pytest.raises(RateLimitError, match="inside the repository"):
        SqliteRollingRateLimiter(root / "rate-limit.sqlite3")


def test_default_path_uses_override(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    override = tmp_path / "custom-limiter.sqlite3"
    monkeypatch.setenv(TWELVE_DATA_RATE_LIMIT_DB_ENV, str(override))

    assert default_twelve_data_rate_limit_path() == override.resolve()


def test_default_path_uses_openjarvis_data_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from openjarvis.core import paths as openjarvis_paths

    monkeypatch.delenv(TWELVE_DATA_RATE_LIMIT_DB_ENV, raising=False)
    monkeypatch.setattr(openjarvis_paths, "get_data_dir", lambda: tmp_path)

    assert default_twelve_data_rate_limit_path() == (
        tmp_path / TWELVE_DATA_RATE_LIMIT_DB_FILENAME
    ).resolve()


def test_default_path_rejects_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv(
        TWELVE_DATA_RATE_LIMIT_DB_ENV,
        str(root / "rate-limit.sqlite3"),
    )

    with pytest.raises(RateLimitError, match="inside the repository"):
        default_twelve_data_rate_limit_path()


def test_default_path_rejects_memory_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(TWELVE_DATA_RATE_LIMIT_DB_ENV, ":memory:")

    with pytest.raises(RateLimitError, match="file path"):
        default_twelve_data_rate_limit_path()
