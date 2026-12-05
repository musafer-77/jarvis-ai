"""Resolve the local adaptive-monitor state database path."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.monitor.errors import MonitorError

MONITOR_STATE_DB_ENV = "JARVIS_MONITOR_STATE_DB"
MONITOR_STATE_DB_FILENAME = "monitor_state.sqlite3"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_monitor_state_path() -> Path:
    override = os.environ.get(MONITOR_STATE_DB_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise MonitorError("OpenJarvis data directory is unavailable.") from exc
    try:
        return _reject_repo_path(get_data_dir() / MONITOR_STATE_DB_FILENAME)
    except MonitorError:
        raise
    except Exception as exc:
        raise MonitorError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise MonitorError(
        "monitor state database must not live inside the repository."
    )


__all__ = [
    "MONITOR_STATE_DB_ENV",
    "MONITOR_STATE_DB_FILENAME",
    "default_monitor_state_path",
]
