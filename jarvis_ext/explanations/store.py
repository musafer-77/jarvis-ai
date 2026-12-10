"""Atomic persistence for one cached master explanation."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from jarvis_ext.explanations.paths import default_explanation_path
from jarvis_ext.explanations.types import (
    ExplanationCacheError,
    ExplanationRecord,
)


def save_explanation(
    record: ExplanationRecord,
    path: str | Path | None = None,
) -> Path:
    target = _resolve_path(path)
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
        raise ExplanationCacheError(
            f"explanation cache could not be written: {exc}"
        ) from exc
    return target


def load_explanation(
    path: str | Path | None = None,
) -> ExplanationRecord | None:
    target = _resolve_path(path)
    if not target.exists():
        return None
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExplanationCacheError(
            f"explanation cache could not be read: {exc}"
        ) from exc
    try:
        if not isinstance(value, dict):
            raise ValueError("explanation cache must contain a JSON object.")
        return ExplanationRecord.from_dict(value)
    except (TypeError, ValueError) as exc:
        raise ExplanationCacheError(
            f"explanation cache is invalid: {exc}"
        ) from exc


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        return default_explanation_path()
    return Path(path).expanduser().resolve()


__all__ = ["load_explanation", "save_explanation"]
