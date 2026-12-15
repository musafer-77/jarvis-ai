from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext import db
from jarvis_ext.alerts import Alert, AlertError, AlertStateStore
from jarvis_ext.history import HistoryError, SnapshotHistoryRecord, SnapshotStore
from jarvis_ext.monitor.errors import MonitorError
from jarvis_ext.monitor.state import MonitorStateStore


def _record(**overrides: object) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": None,
        "recorded_at": "2026-12-03T00:00:00+00:00",
        "generated_at": "2026-12-03T00:00:00+00:00",
        "rules_version": "gold_snapshot_v5",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "trending_up",
        "close": 2500.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 1,
        "reaction_events": 1,
        "payload_sha256": "hash",
        "payload_json": "{}",
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


class _LockHolder:
    def __init__(self, path: Path) -> None:
        self._conn = sqlite3.connect(
            str(path), timeout=5.0, check_same_thread=False
        )
        self._conn.isolation_level = None
        self._conn.execute("BEGIN IMMEDIATE")

    def release(self) -> None:
        if self._conn is None:
            return
        try:
            self._conn.execute("COMMIT")
        except sqlite3.Error:
            pass
        finally:
            self._conn.close()
            self._conn = None


def _hold_for(path: Path, seconds: float) -> tuple[_LockHolder, threading.Timer]:
    holder = _LockHolder(path)
    timer = threading.Timer(seconds, holder.release)
    timer.start()
    return holder, timer


def test_write_connection_enables_wal_and_busy_timeout(tmp_path) -> None:
    path = tmp_path / "state.sqlite3"

    with db.connection(path, write=True) as conn:
        timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]

    assert timeout == db.BUSY_TIMEOUT_MS
    assert str(journal).lower() == "wal"
    assert path.exists()


def test_memory_connection_skips_wal(tmp_path) -> None:
    with db.connection(Path(":memory:"), write=True) as conn:
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]

    assert str(journal).lower() == "memory"


def test_save_waits_for_short_lock(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save(_record(payload_sha256="seed"))
    holder, timer = _hold_for(path, 0.8)

    try:
        started = time.monotonic()
        record, created = store.save(_record(payload_sha256="second"))
        elapsed = time.monotonic() - started
    finally:
        timer.join()
        holder.release()

    assert created is True
    assert record.id == 2
    assert elapsed >= 0.5
    assert store.count() == 2


def test_save_fails_cleanly_when_lock_outlasts_retries(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(db, "BUSY_TIMEOUT_MS", 100)
    monkeypatch.setattr(db, "WRITE_ATTEMPTS", 3)
    monkeypatch.setattr(db, "RETRY_BASE_SECONDS", 0.05)
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    holder = _LockHolder(path)

    try:
        with pytest.raises(HistoryError, match="locked"):
            store.save(_record(payload_sha256="blocked"))
    finally:
        holder.release()

    assert store.count() == 0
    _, created = store.save(_record(payload_sha256="after"))
    assert created is True


def test_concurrent_writers_both_persist(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    store.save(_record(payload_sha256="seed"))
    created: list[bool] = []
    failures: list[BaseException] = []

    def write(index: int) -> None:
        try:
            _, was_created = store.save(_record(payload_sha256=f"writer-{index}"))
            created.append(was_created)
        except BaseException as exc:
            failures.append(exc)

    threads = [
        threading.Thread(target=write, args=(index,)) for index in (1, 2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert created == [True, True]
    assert store.count() == 3


def test_monitor_write_waits_for_short_lock(tmp_path) -> None:
    path = tmp_path / "monitor.sqlite3"
    store = MonitorStateStore(path)
    first = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)
    second = datetime(2026, 12, 15, 4, 15, tzinfo=timezone.utc)
    store.record_success(first, "seed", 2)
    holder, timer = _hold_for(path, 0.8)

    try:
        state = store.record_success(second, "poll", 3)
    finally:
        timer.join()
        holder.release()

    assert state.runs_today == 2
    assert state.credits_today == 5


def test_monitor_write_reports_busy_after_retries(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(db, "BUSY_TIMEOUT_MS", 100)
    monkeypatch.setattr(db, "WRITE_ATTEMPTS", 2)
    monkeypatch.setattr(db, "RETRY_BASE_SECONDS", 0.05)
    path = tmp_path / "monitor.sqlite3"
    store = MonitorStateStore(path)
    holder = _LockHolder(path)

    try:
        with pytest.raises(MonitorError, match="locked"):
            store.record_success(
                datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc),
                "poll",
                2,
            )
    finally:
        holder.release()

def _alert() -> Alert:
    return Alert(
        fingerprint="fingerprint",
        severity="high",
        title="Gold Snapshot HIGH alert: BUY BIAS",
        body="body",
        record_id=1,
        generated_at="2026-12-15T00:00:00+00:00",
    )


def test_alert_delivery_waits_for_short_lock(tmp_path) -> None:
    path = tmp_path / "alerts.sqlite3"
    store = AlertStateStore(path)
    store.ensure_schema()
    holder, timer = _hold_for(path, 0.8)
    now = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)

    try:
        started = time.monotonic()
        store.mark_sent(_alert(), "log", now)
        elapsed = time.monotonic() - started
    finally:
        timer.join()
        holder.release()

    assert elapsed >= 0.5
    assert store.pending_count() == 0
    assert store.latest_sent_at() == now


def test_alert_condition_write_fails_cleanly_when_lock_outlasts_retries(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(db, "BUSY_TIMEOUT_MS", 100)
    monkeypatch.setattr(db, "WRITE_ATTEMPTS", 3)
    monkeypatch.setattr(db, "RETRY_BASE_SECONDS", 0.05)
    path = tmp_path / "alerts.sqlite3"
    store = AlertStateStore(path)
    store.ensure_schema()
    holder = _LockHolder(path)
    now = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)

    try:
        with pytest.raises(AlertError, match="locked"):
            store.record_sent(_alert(), "high", now)
    finally:
        holder.release()

    assert store.condition_count() == 0
    store.record_sent(_alert(), "high", now)
    assert store.condition_count() == 1


def test_alert_ensure_schema_waits_for_short_lock(tmp_path) -> None:
    path = tmp_path / "alerts.sqlite3"
    store = AlertStateStore(path)
    store.ensure_schema()
    holder, timer = _hold_for(path, 0.8)

    try:
        started = time.monotonic()
        store.ensure_schema()
        elapsed = time.monotonic() - started
    finally:
        timer.join()
        holder.release()

    assert elapsed >= 0.5
    assert store.condition_count() == 0
