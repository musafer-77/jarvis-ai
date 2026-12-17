"""Local path validation shared by companion stores."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_ext.companion.errors import CompanionError

_REPO_ROOT = Path(__file__).resolve().parents[2]


def reject_repo_path(path: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(_REPO_ROOT)
    except ValueError:
        return resolved
    raise CompanionError(
        "companion database must not live inside the repository."
    )


def validate_db_path(path: str | Path) -> Path:
    raw = Path(path)
    if str(raw) == ":memory:":
        raise CompanionError(
            "companion database must be a file path, not :memory:."
        )
    return reject_repo_path(raw)


def resolve_local_db_path(
    configured: str | Path | None,
    *,
    env_var: str,
    filename: str,
    empty_message: str,
) -> Path:
    if configured is not None:
        text = str(configured).strip()
        if not text:
            raise CompanionError(empty_message)
        return validate_db_path(Path(text).expanduser())
    override = os.environ.get(env_var, "").strip()
    if override:
        return validate_db_path(Path(override).expanduser())
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) if base else Path.home() / ".local" / "share"
    return validate_db_path(root / "JARVIS" / filename)


__all__ = [
    "reject_repo_path",
    "resolve_local_db_path",
    "validate_db_path",
]
