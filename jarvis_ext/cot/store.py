"""Atomic persistence for the local CFTC COT context."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from jarvis_ext.cot.paths import default_cot_cache_path
from jarvis_ext.cot.types import (
    COT_CACHE_VERSION,
    CotCacheError,
    CotCacheRecord,
    CotContext,
)


def save_cot_context(
    context: CotContext,
    path: str | Path | None = None,
) -> Path:
    target = _resolve_path(path)
    record = CotCacheRecord(
        version=COT_CACHE_VERSION,
        saved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        context=context,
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
        raise CotCacheError(f"COT cache could not be written: {exc}") from exc
    return target


def load_cot_cache(
    path: str | Path | None = None,
) -> CotCacheRecord | None:
    target = _resolve_path(path)
    if not target.exists():
        return None
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CotCacheError(f"COT cache could not be read: {exc}") from exc
    try:
        return CotCacheRecord.from_dict(value)
    except (TypeError, ValueError) as exc:
        raise CotCacheError(f"COT cache is invalid: {exc}") from exc


def load_cot_context(
    path: str | Path | None = None,
) -> CotContext | None:
    record = load_cot_cache(path)
    return record.context if record is not None else None


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_cot_cache_path()
    return Path(path).expanduser().resolve()


__all__ = [
    "load_cot_cache",
    "load_cot_context",
    "save_cot_context",
]
