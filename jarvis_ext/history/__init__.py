"""Local snapshot history and deterministic change detection."""

from __future__ import annotations

from jarvis_ext.history.changes import compare_snapshots, detect_changes
from jarvis_ext.history.paths import (
    HISTORY_DB_ENV,
    HISTORY_DB_FILENAME,
    default_history_path,
)
from jarvis_ext.history.records import (
    payload_sha256,
    record_from_snapshot,
    snapshot_payload_json,
)
from jarvis_ext.history.store import SCHEMA_VERSION, SnapshotStore
from jarvis_ext.history.types import (
    DEFAULT_RETENTION,
    ChangeSeverity,
    HistoryError,
    HistoryParameters,
    OutcomeStatus,
    SnapshotChange,
    SnapshotComparison,
    SnapshotHistoryRecord,
    SnapshotOutcome,
)

__all__ = [
    "DEFAULT_RETENTION",
    "HISTORY_DB_ENV",
    "HISTORY_DB_FILENAME",
    "SCHEMA_VERSION",
    "ChangeSeverity",
    "HistoryError",
    "HistoryParameters",
    "OutcomeStatus",
    "SnapshotChange",
    "SnapshotComparison",
    "SnapshotHistoryRecord",
    "SnapshotOutcome",
    "SnapshotStore",
    "compare_snapshots",
    "default_history_path",
    "detect_changes",
    "payload_sha256",
    "record_from_snapshot",
    "snapshot_payload_json",
]
