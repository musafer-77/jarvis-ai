"""Atomic persistence for cached gold intelligence context."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from jarvis_ext.intel.errors import IntelCacheError
from jarvis_ext.intel.paths import (
    default_cb_reserves_cache_path,
    default_cross_currency_cache_path,
    default_drivers_cache_path,
    reject_repo_path,
)
from jarvis_ext.intel.types import (
    INTEL_CACHE_VERSION,
    CbReserves,
    CrossCurrencyCacheRecord,
    CrossCurrencyGold,
    DataState,
    DriversCacheRecord,
    GoldDriver,
    IntelCacheRecord,
)

_CB_SAVABLE_STATES = (
    DataState.OK,
    DataState.STALE,
    DataState.INSUFFICIENT_HISTORY,
)
_CROSS_SAVABLE_STATES = (
    DataState.OK,
    DataState.STALE,
    DataState.MISSING,
    DataState.INSUFFICIENT_HISTORY,
)
_DRIVER_SAVABLE_STATES = (
    DataState.OK,
    DataState.STALE,
    DataState.INSUFFICIENT_HISTORY,
)


def save_cb_reserves(
    section: CbReserves,
    path: str | Path | None = None,
) -> Path:
    if not isinstance(section, CbReserves):
        raise IntelCacheError("CB reserves cache requires a CbReserves value.")
    if section.state not in _CB_SAVABLE_STATES:
        raise IntelCacheError(
            f"refusing to cache a {section.state.value} CB reserves section."
        )
    target = _resolve_path(path, default_cb_reserves_cache_path)
    record = IntelCacheRecord(
        version=INTEL_CACHE_VERSION,
        saved_at=_now(),
        cb_reserves=section,
    )
    _write_json(target, record.to_dict())
    return target


def save_cross_currency(
    section: tuple[CrossCurrencyGold, ...],
    path: str | Path | None = None,
) -> Path:
    if not isinstance(section, tuple) or not section:
        raise IntelCacheError(
            "Cross-currency cache requires at least one entry."
        )
    if any(not isinstance(item, CrossCurrencyGold) for item in section):
        raise IntelCacheError(
            "Cross-currency cache requires CrossCurrencyGold values."
        )
    blocking = [
        item.currency
        for item in section
        if item.state not in _CROSS_SAVABLE_STATES
    ]
    if blocking:
        raise IntelCacheError(
            "refusing to cache error cross-currency entries: "
            + ", ".join(blocking)
        )
    target = _resolve_path(path, default_cross_currency_cache_path)
    record = CrossCurrencyCacheRecord(
        version=INTEL_CACHE_VERSION,
        saved_at=_now(),
        cross_currency=section,
    )
    _write_json(target, record.to_dict())
    return target


def save_drivers(
    section: tuple[GoldDriver, ...],
    path: str | Path | None = None,
) -> Path:
    if not isinstance(section, tuple) or not section:
        raise IntelCacheError("Drivers cache requires at least one entry.")
    if any(not isinstance(item, GoldDriver) for item in section):
        raise IntelCacheError("Drivers cache requires GoldDriver values.")
    blocking = [
        item.symbol
        for item in section
        if item.state not in _DRIVER_SAVABLE_STATES
    ]
    if blocking:
        raise IntelCacheError(
            "refusing to cache non-savable drivers: "
            + ", ".join(blocking)
        )
    target = _resolve_path(path, default_drivers_cache_path)
    record = DriversCacheRecord(
        version=INTEL_CACHE_VERSION,
        saved_at=_now(),
        drivers=section,
    )
    _write_json(target, record.to_dict())
    return target


def load_intel_cache(
    path: str | Path | None = None,
) -> IntelCacheRecord | None:
    target = _resolve_path(path, default_cb_reserves_cache_path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        return IntelCacheRecord.from_dict(raw)
    except (TypeError, ValueError) as exc:
        raise IntelCacheError(f"Intel cache is invalid: {exc}") from exc


def load_cb_reserves(
    path: str | Path | None = None,
) -> CbReserves | None:
    record = load_intel_cache(path)
    return record.cb_reserves if record is not None else None


def load_cross_currency(
    path: str | Path | None = None,
) -> tuple[CrossCurrencyGold, ...] | None:
    target = _resolve_path(path, default_cross_currency_cache_path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        return CrossCurrencyCacheRecord.from_dict(raw).cross_currency
    except (TypeError, ValueError) as exc:
        raise IntelCacheError(
            f"Cross-currency cache is invalid: {exc}"
        ) from exc


def load_drivers(
    path: str | Path | None = None,
) -> tuple[GoldDriver, ...] | None:
    target = _resolve_path(path, default_drivers_cache_path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        return DriversCacheRecord.from_dict(raw).drivers
    except (TypeError, ValueError) as exc:
        raise IntelCacheError(f"Drivers cache is invalid: {exc}") from exc


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write_json(target: Path, payload: dict[str, object]) -> None:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(
            payload,
            ensure_ascii=True,
            indent=2,
            sort_keys=True,
        )
        descriptor, temporary = tempfile.mkstemp(
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(
                descriptor,
                "w",
                encoding="utf-8",
                newline="\n",
            ) as handle:
                handle.write(text + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    except OSError as exc:
        raise IntelCacheError(
            f"Intel cache could not be written: {exc}"
        ) from exc


def _read_json(target: Path) -> object | None:
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IntelCacheError(f"Intel cache could not be read: {exc}") from exc


def _resolve_path(
    path: str | Path | None,
    default_factory: Callable[[], Path],
) -> Path:
    if path is None:
        return default_factory()
    if not str(path).strip():
        raise IntelCacheError("Intel cache path must not be empty.")
    return reject_repo_path(Path(path).expanduser())


__all__ = [
    "load_cb_reserves",
    "load_cross_currency",
    "load_drivers",
    "load_intel_cache",
    "save_cb_reserves",
    "save_cross_currency",
    "save_drivers",
]
