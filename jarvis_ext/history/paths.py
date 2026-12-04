"""Resolve the local snapshot history database path."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.history.types import HistoryError

HISTORY_DB_ENV = "JARVIS_SNAPSHOT_DB"
HISTORY_DB_FILENAME = "snapshot_history.sqlite3"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_history_path() -> Path:
    override = os.environ.get(HISTORY_DB_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise HistoryError("OpenJarvis data directory is unavailable.") from exc
    try:
        return _reject_repo_path(get_data_dir() / HISTORY_DB_FILENAME)
    except HistoryError:
        raise
    except Exception as exc:
        raise HistoryError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise HistoryError(
        "snapshot history database must not live inside the repository."
    )


__all__ = [
    "HISTORY_DB_ENV",
    "HISTORY_DB_FILENAME",
    "default_history_path",
]
