"""Resolve the local cache path for read-only daily OHLC context."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.ohlc.errors import OhlcCacheError

OHLC_CACHE_DIR_ENV = "JARVIS_OHLC_CACHE_DIR"
OHLC_CACHE_FILENAME = "ohlc_daily.json"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def default_ohlc_cache_dir() -> Path:
    override = os.environ.get(OHLC_CACHE_DIR_ENV, "").strip()
    if override:
        return reject_repo_path(Path(override).expanduser())
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) if base else Path.home() / ".local" / "share"
    return reject_repo_path(root / "JARVIS")


def default_ohlc_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    if cache_dir is not None:
        text = str(cache_dir).strip()
        if not text:
            raise OhlcCacheError("OHLC cache directory must not be empty.")
        directory = reject_repo_path(Path(text).expanduser())
        return directory.resolve() / OHLC_CACHE_FILENAME
    return default_ohlc_cache_dir() / OHLC_CACHE_FILENAME


def reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise OhlcCacheError("OHLC cache must not live inside the repository.")


__all__ = [
    "OHLC_CACHE_DIR_ENV",
    "OHLC_CACHE_FILENAME",
    "default_ohlc_cache_dir",
    "default_ohlc_cache_path",
    "reject_repo_path",
]
