"""Resolve the local snapshot history database path."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.history.types import HistoryError

HISTORY_DB_ENV = "JARVIS_SNAPSHOT_DB"
HISTORY_DB_FILENAME = "snapshot_history.sqlite3"


def default_history_path() -> Path:
    override = os.environ.get(HISTORY_DB_ENV)
    if override:
        return Path(override).expanduser()
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise HistoryError("OpenJarvis data directory is unavailable.") from exc
    try:
        return get_data_dir() / HISTORY_DB_FILENAME
    except Exception as exc:
        raise HistoryError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


__all__ = [
    "HISTORY_DB_ENV",
    "HISTORY_DB_FILENAME",
    "default_history_path",
]
