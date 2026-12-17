"""Atomic persistence for cached gold intelligence context."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from jarvis_ext.intel.errors import IntelCacheError
from jarvis_ext.intel.paths import (
    default_cb_reserves_cache_path,
    reject_repo_path,
)
from jarvis_ext.intel.types import (
    INTEL_CACHE_VERSION,
    CbReserves,
    DataState,
    IntelCacheRecord,
)

_SAVABLE_STATES = (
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
    if section.state not in _SAVABLE_STATES:
        raise IntelCacheError(
            f"refusing to cache a {section.state.value} CB reserves section."
        )
    target = _resolve_path(path)
    record = IntelCacheRecord(
        version=INTEL_CACHE_VERSION,
        saved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        cb_reserves=section,
    )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(
            record.to_dict(),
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
    return target


def load_intel_cache(
    path: str | Path | None = None,
) -> IntelCacheRecord | None:
    target = _resolve_path(path)
    if not target.exists():
        return None
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IntelCacheError(f"Intel cache could not be read: {exc}") from exc
    try:
        return IntelCacheRecord.from_dict(value)
    except (TypeError, ValueError) as exc:
        raise IntelCacheError(f"Intel cache is invalid: {exc}") from exc


def load_cb_reserves(
    path: str | Path | None = None,
) -> CbReserves | None:
    record = load_intel_cache(path)
    return record.cb_reserves if record is not None else None


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_cb_reserves_cache_path()
    if not str(path).strip():
        raise IntelCacheError("Intel cache path must not be empty.")
    return reject_repo_path(Path(path).expanduser())


__all__ = [
    "load_cb_reserves",
    "load_intel_cache",
    "save_cb_reserves",
]
