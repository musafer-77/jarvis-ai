"""Resolve local alert state and log paths."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.alerts.types import AlertError

ALERT_STATE_DB_ENV = "JARVIS_ALERT_STATE_DB"
ALERT_STATE_DB_FILENAME = "alert_state.sqlite3"
ALERT_LOG_ENV = "JARVIS_ALERT_LOG"
ALERT_LOG_FILENAME = "alerts.log"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_alert_state_path() -> Path:
    override = os.environ.get(ALERT_STATE_DB_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    return _reject_repo_path(
        _data_dir() / ALERT_STATE_DB_FILENAME
    )


def default_alert_log_path() -> Path:
    override = os.environ.get(ALERT_LOG_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    return _reject_repo_path(_data_dir() / ALERT_LOG_FILENAME)


def _data_dir() -> Path:
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise AlertError("OpenJarvis data directory is unavailable.") from exc
    try:
        return get_data_dir()
    except Exception as exc:
        raise AlertError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise AlertError("alert files must not live inside the repository.")


__all__ = [
    "ALERT_LOG_ENV",
    "ALERT_LOG_FILENAME",
    "ALERT_STATE_DB_ENV",
    "ALERT_STATE_DB_FILENAME",
    "default_alert_log_path",
    "default_alert_state_path",
]
