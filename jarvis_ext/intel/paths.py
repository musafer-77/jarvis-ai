"""Resolve local cache paths for gold intelligence."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.intel.errors import IntelCacheError

INTEL_CACHE_DIR_ENV = "JARVIS_INTEL_CACHE_DIR"
CB_RESERVES_CACHE_FILENAME = "cb_reserves.json"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_intel_cache_dir() -> Path:
    override = os.environ.get(INTEL_CACHE_DIR_ENV, "").strip()
    if override:
        return reject_repo_path(Path(override).expanduser())
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) if base else Path.home() / ".local" / "share"
    return reject_repo_path(root / "JARVIS" / "intel")


def default_cb_reserves_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    if cache_dir is not None:
        text = str(cache_dir).strip()
        if not text:
            raise IntelCacheError("Intel cache directory must not be empty.")
        directory = Path(text).expanduser()
    else:
        override = os.environ.get(INTEL_CACHE_DIR_ENV, "").strip()
        if override:
            directory = Path(override).expanduser()
        else:
            return default_intel_cache_dir() / CB_RESERVES_CACHE_FILENAME
    return (
        reject_repo_path(directory).resolve()
        / CB_RESERVES_CACHE_FILENAME
    )


def reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise IntelCacheError("Intel cache must not live inside the repository.")


__all__ = [
    "CB_RESERVES_CACHE_FILENAME",
    "INTEL_CACHE_DIR_ENV",
    "default_cb_reserves_cache_path",
    "default_intel_cache_dir",
    "reject_repo_path",
]
