"""Atomic persistence for cached daily OHLC context."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from jarvis_ext.intel.types import DataState
from jarvis_ext.ohlc.errors import OhlcCacheError
from jarvis_ext.ohlc.paths import (
    default_ohlc_cache_path,
    reject_repo_path,
)
from jarvis_ext.ohlc.types import (
    OHLC_CACHE_VERSION,
    OHLC_MAX_OUTPUTSIZE,
    OhlcCacheRecord,
    OhlcContext,
)


def save_ohlc_context(
    context: OhlcContext,
    path: str | Path | None = None,
) -> Path:
    if not isinstance(context, OhlcContext):
        raise OhlcCacheError("OHLC cache requires an OhlcContext value.")
    if context.state not in (DataState.OK, DataState.STALE):
        raise OhlcCacheError(
            f"refusing to cache a {context.state.value} OHLC context."
        )
    target = _resolve_path(path)
    stamp = _now()
    saved = replace(context, saved_at=stamp)
    record = OhlcCacheRecord(
        version=OHLC_CACHE_VERSION,
        saved_at=stamp,
        context=saved,
    )
    _write_json(target, record.to_dict())
    return target


def load_ohlc_context(
    path: str | Path | None = None,
    *,
    max_bars: int = OHLC_MAX_OUTPUTSIZE,
) -> OhlcContext | None:
    if (
        isinstance(max_bars, bool)
        or not isinstance(max_bars, int)
        or not 1 <= max_bars <= OHLC_MAX_OUTPUTSIZE
    ):
        raise OhlcCacheError(
            f"OHLC cache outputsize must be between 1 and "
            f"{OHLC_MAX_OUTPUTSIZE}."
        )
    target = _resolve_path(path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        record = OhlcCacheRecord.from_dict(raw)
    except (TypeError, ValueError) as exc:
        raise OhlcCacheError(f"OHLC cache is invalid: {exc}") from exc
    context = record.context
    if context.saved_at != record.saved_at:
        raise OhlcCacheError(
            "OHLC cache is invalid: saved_at does not match context."
        )
    if len(context.bars) > max_bars:
        raise OhlcCacheError(
            f"OHLC cache is invalid: daily OHLC returned "
            f"{len(context.bars)} bars; limit is {max_bars}."
        )
    return context


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_ohlc_cache_path()
    if not str(path).strip():
        raise OhlcCacheError("OHLC cache path must not be empty.")
    return reject_repo_path(Path(path).expanduser())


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
        raise OhlcCacheError(
            f"OHLC cache could not be written: {exc}"
        ) from exc


def _read_json(target: Path) -> object | None:
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OhlcCacheError(
            f"OHLC cache could not be read: {exc}"
        ) from exc


__all__ = [
    "load_ohlc_context",
    "save_ohlc_context",
]
