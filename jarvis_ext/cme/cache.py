"""Atomic persistence for cached CME market context."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from jarvis_ext.cme.errors import CmeCacheError
from jarvis_ext.cme.paths import (
    default_cme_cache_path,
    reject_repo_path,
)
from jarvis_ext.cme.types import (
    CME_CACHE_VERSION,
    CmeCacheRecord,
    CmeContext,
)
from jarvis_ext.intel.types import DataState


def save_cme_context(
    context: CmeContext,
    path: str | Path | None = None,
) -> Path:
    if not isinstance(context, CmeContext):
        raise CmeCacheError("CME cache requires a CmeContext value.")
    if context.state not in (DataState.OK, DataState.STALE):
        raise CmeCacheError(
            f"refusing to cache a {context.state.value} CME context."
        )
    target = _resolve_path(path)
    stamp = _now()
    saved = replace(context, saved_at=stamp)
    record = CmeCacheRecord(
        version=CME_CACHE_VERSION,
        saved_at=stamp,
        context=saved,
    )
    _write_json(target, record.to_dict())
    return target


def load_cme_context(
    path: str | Path | None = None,
) -> CmeContext | None:
    target = _resolve_path(path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        record = CmeCacheRecord.from_dict(raw)
    except (TypeError, ValueError) as exc:
        raise CmeCacheError(f"CME cache is invalid: {exc}") from exc
    context = record.context
    if context.saved_at != record.saved_at:
        raise CmeCacheError(
            "CME cache is invalid: saved_at does not match context."
        )
    return context


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_cme_cache_path()
    if not str(path).strip():
        raise CmeCacheError("CME cache path must not be empty.")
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
        raise CmeCacheError(
            f"CME cache could not be written: {exc}"
        ) from exc


def _read_json(target: Path) -> object | None:
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CmeCacheError(
            f"CME cache could not be read: {exc}"
        ) from exc


__all__ = [
    "load_cme_context",
    "save_cme_context",
]
