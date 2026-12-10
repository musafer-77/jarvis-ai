"""Resolve the local cached master-explanation path."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.explanations.types import ExplanationCacheError

EXPLANATION_CACHE_ENV = "JARVIS_MASTER_EXPLANATION_PATH"
EXPLANATION_CACHE_FILENAME = "master_explanation.json"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_explanation_path() -> Path:
    override = os.environ.get(EXPLANATION_CACHE_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    return _reject_repo_path(_data_dir() / EXPLANATION_CACHE_FILENAME)


def _data_dir() -> Path:
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise ExplanationCacheError(
            "OpenJarvis data directory is unavailable."
        ) from exc
    try:
        return get_data_dir()
    except Exception as exc:
        raise ExplanationCacheError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise ExplanationCacheError(
        "explanation cache must not live inside the repository."
    )


__all__ = [
    "EXPLANATION_CACHE_ENV",
    "EXPLANATION_CACHE_FILENAME",
    "default_explanation_path",
]
