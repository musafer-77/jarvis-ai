"""One-time purge of FRED-derived data from local JARVIS artifacts."""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from jarvis_ext.history.records import payload_sha256  # noqa: E402

_FRED_SOURCE = "fred_macro"
_FRED_FACTORS = frozenset({"us2y", "us10y"})
_FRED_PATTERN = re.compile(r"US2Y|US10Y|fred_macro|fredgraph|\bfred\b", re.IGNORECASE)
_LOG_SOURCE_ASSIGNMENT = re.compile(r"source\s*=\s*fred_macro", re.IGNORECASE)
_LOG_SOURCE_TOKEN_LEAD = re.compile(r"\bfred_macro\b\s*,\s*", re.IGNORECASE)
_LOG_SOURCE_TOKEN_TRAIL = re.compile(r",\s*\bfred_macro\b", re.IGNORECASE)
_DROP = object()


class PurgeError(RuntimeError):
    pass


def _strip_strings(value: Any) -> tuple[Any, int]:
    if isinstance(value, str):
        if _FRED_PATTERN.search(value):
            return _DROP, 1
        return value, 0
    if isinstance(value, list):
        items: list[Any] = []
        removed = 0
        for item in value:
            cleaned, count = _strip_strings(item)
            removed += count
            if cleaned is not _DROP:
                items.append(cleaned)
        return items, removed
    if isinstance(value, dict):
        mapping: dict[Any, Any] = {}
        removed = 0
        for key, item in value.items():
            if isinstance(key, str) and _FRED_PATTERN.search(key):
                removed += 1
                continue
            cleaned, count = _strip_strings(item)
            removed += count
            if cleaned is not _DROP:
                mapping[key] = cleaned
        return mapping, removed
    return value, 0


def _empty_stats() -> dict[str, int]:
    return {
        "macro_entries_removed": 0,
        "sources_removed": 0,
        "evidence_removed": 0,
        "strings_removed": 0,
    }


def scrub_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int]]:
    if not isinstance(payload, dict):
        raise PurgeError("Snapshot payload must be a JSON object.")
    stats = _empty_stats()
    working = json.loads(json.dumps(payload))

    macro = working.get("macro")
    if isinstance(macro, list):
        kept = [
            item
            for item in macro
            if not (
                isinstance(item, dict)
                and str(item.get("source", "")).strip().lower() == _FRED_SOURCE
            )
        ]
        stats["macro_entries_removed"] = len(macro) - len(kept)
        working["macro"] = kept

    sources = working.get("sources")
    if isinstance(sources, list):
        kept_sources = [
            item
            for item in sources
            if not (isinstance(item, str) and item.strip().lower() == _FRED_SOURCE)
        ]
        stats["sources_removed"] = len(sources) - len(kept_sources)
        working["sources"] = kept_sources

    evidence = working.get("evidence")
    if isinstance(evidence, list):
        kept_evidence = [
            item
            for item in evidence
            if not (
                isinstance(item, dict)
                and str(item.get("factor", "")).strip().lower() in _FRED_FACTORS
            )
        ]
        stats["evidence_removed"] = len(evidence) - len(kept_evidence)
        working["evidence"] = kept_evidence

    cleaned, removed = _strip_strings(working)
    if not isinstance(cleaned, dict):
        raise PurgeError("Scrubbed snapshot payload must be a JSON object.")
    stats["strings_removed"] = removed
    return cleaned, stats


def _serialize_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, default=str)


def _has_fred_reference(payload_json: str) -> bool:
    return bool(_FRED_PATTERN.search(payload_json))


def purge_history(db_path: str | Path, *, apply: bool) -> dict[str, int | str | bool]:
    path = Path(db_path)
    summary: dict[str, int | str | bool] = {
        "db": str(path),
        "present": path.exists(),
        "applied": False,
        "snapshots": 0,
        "snapshots_changed": 0,
        "outcomes_updated": 0,
        **_empty_stats(),
    }
    if not path.exists():
        return summary

    connection = sqlite3.connect(str(path), isolation_level=None)
    try:
        if apply:
            connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            "SELECT id, payload_sha256, payload_json FROM snapshots ORDER BY id"
        ).fetchall()
        summary["snapshots"] = len(rows)
        planned: list[tuple[int, str, str, str]] = []
        unchanged_hashes: set[str] = set()
        for snapshot_id, old_hash, payload_json in rows:
            payload = json.loads(payload_json)
            scrubbed, counts = scrub_payload(payload)
            new_json = _serialize_payload(scrubbed)
            if not _has_fred_reference(new_json):
                for key, value in counts.items():
                    summary[key] = int(summary[key]) + value
            if scrubbed == payload and not _has_fred_reference(payload_json):
                unchanged_hashes.add(old_hash)
                continue
            if scrubbed == payload:
                new_hash = old_hash
                new_json = payload_json
            else:
                new_hash = payload_sha256(new_json)
            planned.append((snapshot_id, old_hash, new_hash, new_json))

        seen_new: dict[str, int] = {}
        for snapshot_id, old_hash, new_hash, _ in planned:
            if new_hash in seen_new:
                raise PurgeError(
                    f"Purged payload hash collision between snapshots "
                    f"{seen_new[new_hash]} and {snapshot_id}."
                )
            if new_hash in unchanged_hashes and new_hash != old_hash:
                raise PurgeError(
                    f"Purged payload hash for snapshot {snapshot_id} "
                    "collides with an unchanged snapshot."
                )
            seen_new[new_hash] = snapshot_id

        summary["snapshots_changed"] = len(planned)
        if apply and planned:
            for snapshot_id, _old_hash, new_hash, new_json in planned:
                connection.execute(
                    "UPDATE snapshots SET payload_json = ?, payload_sha256 = ? "
                    "WHERE id = ?",
                    (new_json, new_hash, snapshot_id),
                )
                cursor = connection.execute(
                    "UPDATE snapshot_outcomes SET payload_sha256 = ? "
                    "WHERE snapshot_id = ?",
                    (new_hash, snapshot_id),
                )
                summary["outcomes_updated"] = int(
                    summary["outcomes_updated"]
                ) + int(cursor.rowcount)
        elif not apply:
            for snapshot_id, _old_hash, _new_hash, _new_json in planned:
                cursor = connection.execute(
                    "SELECT COUNT(*) FROM snapshot_outcomes WHERE snapshot_id = ?",
                    (snapshot_id,),
                )
                summary["outcomes_updated"] = int(
                    summary["outcomes_updated"]
                ) + int(cursor.fetchone()[0])
        if apply:
            connection.execute("COMMIT")
            summary["applied"] = True
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    return summary


def scrub_log_text(text: str) -> tuple[str, dict[str, int]]:
    kept: list[str] = []
    dropped = 0
    tokens_removed = 0
    for line in text.splitlines(keepends=True):
        if _LOG_SOURCE_ASSIGNMENT.search(line):
            dropped += 1
            continue
        cleaned = _LOG_SOURCE_TOKEN_LEAD.sub("", line)
        cleaned = _LOG_SOURCE_TOKEN_TRAIL.sub("", cleaned)
        if cleaned != line:
            tokens_removed += 1
        if _has_fred_reference(cleaned):
            dropped += 1
            continue
        kept.append(cleaned)
    return "".join(kept), {"dropped": dropped, "tokens_removed": tokens_removed}


def purge_log(log_path: str | Path, *, apply: bool) -> dict[str, int | str | bool]:
    path = Path(log_path)
    summary: dict[str, int | str | bool] = {
        "log": str(path),
        "present": path.exists(),
        "applied": False,
        "lines": 0,
        "lines_kept": 0,
        "dropped": 0,
        "tokens_removed": 0,
    }
    if not path.exists():
        return summary
    text = path.read_text(encoding="utf-8", errors="replace")
    cleaned, counts = scrub_log_text(text)
    summary["lines"] = len(text.splitlines())
    summary["lines_kept"] = len(cleaned.splitlines())
    summary["dropped"] = counts["dropped"]
    summary["tokens_removed"] = counts["tokens_removed"]
    if apply:
        _atomic_write_text(path, cleaned)
        summary["applied"] = True
    return summary


def _atomic_write_text(path: Path, text: str) -> None:
    descriptor, temp_name = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def default_log_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "JARVIS" / "scheduled-tasks.log"


def _render(summary: dict[str, Any]) -> str:
    mode = "apply" if summary.get("applied") else "dry-run"
    if "db" in summary:
        if not summary["present"]:
            return f"mode={mode} db={summary['db']} status=absent"
        return (
            f"mode={mode} db={summary['db']} snapshots={summary['snapshots']} "
            f"snapshots_changed={summary['snapshots_changed']} "
            f"outcomes_updated={summary['outcomes_updated']} "
            f"macro_entries_removed={summary['macro_entries_removed']} "
            f"sources_removed={summary['sources_removed']} "
            f"evidence_removed={summary['evidence_removed']} "
            f"strings_removed={summary['strings_removed']}"
        )
    if not summary["present"]:
        return f"mode={mode} log={summary['log']} status=absent"
    return (
        f"mode={mode} log={summary['log']} lines={summary['lines']} "
        f"lines_kept={summary['lines_kept']} dropped={summary['dropped']} "
        f"tokens_removed={summary['tokens_removed']}"
    )


def main(
    argv: list[str] | None = None,
    *,
    history_default: Callable[[], str | Path] | None = None,
    log_default: Callable[[], str | Path] | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description="Remove FRED-derived records from local JARVIS artifacts."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the purge; without this flag only reports planned changes.",
    )
    parser.add_argument("--history", help="Path to snapshot_history.sqlite3.")
    parser.add_argument("--log", help="Path to scheduled-tasks.log.")
    args = parser.parse_args(argv)

    if args.history:
        history_path: str | Path = args.history
    elif history_default is not None:
        history_path = history_default()
    else:
        from jarvis_ext.history import default_history_path

        history_path = default_history_path()

    log_path: str | Path
    if args.log:
        log_path = args.log
    elif log_default is not None:
        log_path = log_default()
    else:
        log_path = default_log_path()

    history_summary = purge_history(history_path, apply=args.apply)
    log_summary = purge_log(log_path, apply=args.apply)
    print(_render(history_summary))
    print(_render(log_summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
