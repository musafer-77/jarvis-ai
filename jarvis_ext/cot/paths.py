"""Resolve the local cached COT context path."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.cot.types import CotCacheError

COT_CACHE_ENV = "JARVIS_COT_CACHE_PATH"
COT_CACHE_FILENAME = "cot_context.json"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_cot_cache_path() -> Path:
    override = os.environ.get(COT_CACHE_ENV)
    if override:
        return _reject_repo_path(Path(override).expanduser())
    return _reject_repo_path(_data_dir() / COT_CACHE_FILENAME)


def _data_dir() -> Path:
    try:
        from openjarvis.core.paths import get_data_dir
    except Exception as exc:
        raise CotCacheError(
            "OpenJarvis data directory is unavailable."
        ) from exc
    try:
        return get_data_dir()
    except Exception as exc:
        raise CotCacheError(
            "OpenJarvis data directory is invalid or inside the source tree."
        ) from exc


def _reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise CotCacheError("COT cache must not live inside the repository.")


__all__ = [
    "COT_CACHE_ENV",
    "COT_CACHE_FILENAME",
    "default_cot_cache_path",
]
