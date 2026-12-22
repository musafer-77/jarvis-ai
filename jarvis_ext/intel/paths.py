"""Resolve local cache paths for gold intelligence."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.intel.errors import IntelCacheError

INTEL_CACHE_DIR_ENV = "JARVIS_INTEL_CACHE_DIR"
CB_RESERVES_CACHE_FILENAME = "cb_reserves.json"
CROSS_CURRENCY_CACHE_FILENAME = "cross_currency.json"
DRIVERS_CACHE_FILENAME = "drivers.json"
FED_MARKET_PATH_CACHE_FILENAME = "fed_market_path.json"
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
    return _default_cache_path(CB_RESERVES_CACHE_FILENAME, cache_dir)


def default_cross_currency_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    return _default_cache_path(CROSS_CURRENCY_CACHE_FILENAME, cache_dir)


def default_drivers_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    return _default_cache_path(DRIVERS_CACHE_FILENAME, cache_dir)


def default_fed_market_path_cache_path(
    cache_dir: str | Path | None = None,
) -> Path:
    return _default_cache_path(FED_MARKET_PATH_CACHE_FILENAME, cache_dir)


def _default_cache_path(
    filename: str,
    cache_dir: str | Path | None,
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
            return default_intel_cache_dir() / filename
    return reject_repo_path(directory).resolve() / filename


def reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise IntelCacheError("Intel cache must not live inside the repository.")


__all__ = [
    "CB_RESERVES_CACHE_FILENAME",
    "CROSS_CURRENCY_CACHE_FILENAME",
    "DRIVERS_CACHE_FILENAME",
    "FED_MARKET_PATH_CACHE_FILENAME",
    "INTEL_CACHE_DIR_ENV",
    "default_cb_reserves_cache_path",
    "default_cross_currency_cache_path",
    "default_drivers_cache_path",
    "default_fed_market_path_cache_path",
    "default_intel_cache_dir",
    "reject_repo_path",
]
