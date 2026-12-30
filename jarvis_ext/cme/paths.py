"""Resolve the local cache path for read-only CME market context."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.cme.errors import CmeCacheError

CME_CACHE_DIR_ENV = "JARVIS_CME_CACHE_DIR"
CME_CACHE_FILENAME = "cme_context.json"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_cme_cache_dir() -> Path:
    override = os.environ.get(CME_CACHE_DIR_ENV, "").strip()
    if override:
        return reject_repo_path(Path(override).expanduser())
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) if base else Path.home() / ".local" / "share"
    return reject_repo_path(root / "JARVIS")


def default_cme_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    if cache_dir is not None:
        text = str(cache_dir).strip()
        if not text:
            raise CmeCacheError("CME cache directory must not be empty.")
        directory = reject_repo_path(Path(text).expanduser())
        return directory.resolve() / CME_CACHE_FILENAME
    return default_cme_cache_dir() / CME_CACHE_FILENAME


def reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise CmeCacheError("CME cache must not live inside the repository.")


__all__ = [
    "CME_CACHE_DIR_ENV",
    "CME_CACHE_FILENAME",
    "default_cme_cache_dir",
    "default_cme_cache_path",
    "reject_repo_path",
]
