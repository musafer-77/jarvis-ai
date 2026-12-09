"""Local task-health and launcher-activity probes."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Iterable

from jarvis_ext.ui.types import ActivityEntry, TaskHealth

TASK_NAMES: tuple[str, ...] = (
    "JARVIS Gold Monitor",
    "JARVIS Gold Outcome Review",
)
TASK_LOG_ENV = "JARVIS_TASK_LOG"
_TASK_CACHE_SECONDS = 30.0
_TASK_CACHE: dict[tuple[str, ...], tuple[float, tuple[TaskHealth, ...]]] = {}
_TASK_CACHE_LOCK = threading.Lock()
_ACTIVITY_PREFIX = "--- "


def default_task_log_path() -> Path | None:
    override = os.environ.get(TASK_LOG_ENV)
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP")
    if not base:
        return None
    return Path(base) / "JARVIS" / "scheduled-tasks.log"


def load_task_health(
    names: Iterable[str] = TASK_NAMES,
    *,
    timeout: float = 5.0,
) -> tuple[TaskHealth, ...]:
    resolved = tuple(names)
    now = time.monotonic()
    with _TASK_CACHE_LOCK:
        cached = _TASK_CACHE.get(resolved)
        if cached is not None and now - cached[0] < _TASK_CACHE_SECONDS:
            return cached[1]

    tasks = _query_task_health(resolved, timeout=timeout)
    with _TASK_CACHE_LOCK:
        _TASK_CACHE[resolved] = (time.monotonic(), tasks)
    return tasks


def _query_task_health(
    names: tuple[str, ...],
    *,
    timeout: float,
) -> tuple[TaskHealth, ...]:
    if os.name != "nt":
        return tuple(
            TaskHealth(
                name=name,
                error="Task Scheduler is only available on Windows.",
            )
            for name in names
        )
    script = _task_query_script(names)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=flags,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return _unavailable(names, f"{type(exc).__name__}: {exc}")
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        return _unavailable(
            names,
            detail or f"task query exited with {completed.returncode}.",
        )
    text = completed.stdout.lstrip("\ufeff").strip()
    if not text:
        return _unavailable(names, "task query returned no data.")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        return _unavailable(names, f"task query returned invalid JSON: {exc}.")
    items = raw if isinstance(raw, list) else [raw]
    by_name = {
        str(item.get("name")): item
        for item in items
        if isinstance(item, dict) and item.get("name")
    }
    return tuple(
        _task_from_item(name, by_name.get(name)) for name in names
    )


def _task_query_script(names: tuple[str, ...]) -> str:
    quoted = ", ".join(
        "'" + name.replace("'", "''") + "'" for name in names
    )
    return (
        f"$names = @({quoted}); "
        "$out = $names | ForEach-Object { "
        "$i = Get-ScheduledTaskInfo -TaskName $_ "
        "-ErrorAction SilentlyContinue; "
        "if ($i) { [pscustomobject]@{ "
        "name = $_; "
        "last_run = if ($i.LastRunTime) { "
        "$i.LastRunTime.ToString('o') } else { $null }; "
        "last_result = $i.LastTaskResult; "
        "next_run = if ($i.NextRunTime) { "
        "$i.NextRunTime.ToString('o') } else { $null }; "
        "missed = $i.NumberOfMissedRuns "
        "} } }; "
        "$out | ConvertTo-Json -Compress"
    )


def _task_from_item(
    name: str,
    item: object,
) -> TaskHealth:
    if not isinstance(item, dict):
        return TaskHealth(name=name, error="Task not found or unreadable.")
    last_result = item.get("last_result")
    missed = item.get("missed")
    return TaskHealth(
        name=name,
        last_run_at=_optional_text(item.get("last_run")),
        last_result=(
            last_result
            if isinstance(last_result, int) and not isinstance(last_result, bool)
            else None
        ),
        next_run_at=_optional_text(item.get("next_run")),
        missed_runs=(
            missed
            if isinstance(missed, int) and not isinstance(missed, bool)
            else None
        ),
    )


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _unavailable(
    names: tuple[str, ...],
    detail: str,
) -> tuple[TaskHealth, ...]:
    error = detail.strip() or "task health is unavailable."
    return tuple(TaskHealth(name=name, error=error) for name in names)


def read_activity(
    path: Path | None = None,
    *,
    limit: int = 8,
) -> tuple[ActivityEntry, ...]:
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("activity limit must be a positive integer.")
    log_path = path if path is not None else default_task_log_path()
    if log_path is None or not log_path.exists():
        return ()
    try:
        with log_path.open("r", encoding="utf-8", errors="replace") as handle:
            tail = deque(handle, maxlen=4000)
    except OSError:
        return ()
    entries: list[ActivityEntry] = []
    for line in tail:
        text = line.strip()
        if not text.startswith(_ACTIVITY_PREFIX) or not text.endswith("---"):
            continue
        body = text[len(_ACTIVITY_PREFIX) : -3].strip()
        at, _, command = body.partition(" ")
        if not at or not command:
            continue
        entries.append(ActivityEntry(at=at, command=command))
    return tuple(entries[-limit:])


__all__ = [
    "TASK_LOG_ENV",
    "TASK_NAMES",
    "default_task_log_path",
    "load_task_health",
    "read_activity",
]
