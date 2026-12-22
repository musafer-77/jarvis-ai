"""Atomic persistence for cached Fed market-path context."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from jarvis_ext.intel.errors import IntelCacheError
from jarvis_ext.intel.fed.types import (
    FED_MARKET_CACHE_VERSION,
    FedMarketPath,
    FedMarketPathCacheRecord,
)
from jarvis_ext.intel.paths import (
    default_fed_market_path_cache_path,
    reject_repo_path,
)
from jarvis_ext.intel.types import DataState


def save_fed_market_path(
    section: FedMarketPath,
    path: str | Path | None = None,
) -> Path:
    if not isinstance(section, FedMarketPath):
        raise IntelCacheError(
            "Fed market cache requires a FedMarketPath value."
        )
    if section.state is DataState.ERROR or section.state not in (
        DataState.OK,
        DataState.STALE,
    ):
        raise IntelCacheError(
            f"refusing to cache a {section.state.value} Fed market path."
        )
    target = _resolve_path(path)
    record = FedMarketPathCacheRecord(
        version=FED_MARKET_CACHE_VERSION,
        saved_at=_now(),
        market_path=section,
    )
    _write_json(target, record.to_dict())
    return target


def load_fed_market_path(
    path: str | Path | None = None,
) -> FedMarketPath | None:
    target = _resolve_path(path)
    raw = _read_json(target)
    if raw is None:
        return None
    try:
        return FedMarketPathCacheRecord.from_dict(raw).market_path
    except (TypeError, ValueError) as exc:
        raise IntelCacheError(f"Fed market cache is invalid: {exc}") from exc


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_fed_market_path_cache_path()
    if not str(path).strip():
        raise IntelCacheError("Fed market cache path must not be empty.")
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
        raise IntelCacheError(
            f"Fed market cache could not be written: {exc}"
        ) from exc


def _read_json(target: Path) -> object | None:
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IntelCacheError(
            f"Fed market cache could not be read: {exc}"
        ) from exc


__all__ = [
    "load_fed_market_path",
    "save_fed_market_path",
]
