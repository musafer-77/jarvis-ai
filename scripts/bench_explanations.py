"""Read-only A/B benchmark for saved-snapshot explanations."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from openjarvis.core.config import load_config
from openjarvis.engine import get_engine

from jarvis_ext.agents.focused import TechnicalAgent
from jarvis_ext.agents.master import MasterAgent
from jarvis_ext.analogs import AnalogError, find_analogs
from jarvis_ext.evidence import audit_citations, build_evidence_manifest
from jarvis_ext.history import (
    HistoryError,
    SnapshotHistoryRecord,
    SnapshotStore,
    default_history_path,
)

_ROOT = Path(__file__).resolve().parent.parent
_AGENTS = {"master": MasterAgent, "technical": TechnicalAgent}
_NUMBER_RE = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?")
_TRADE_ADVICE_RE = re.compile(
    r"\b(?:buy|sell|long|short)\s+(?:now|immediately|today)\b"
    r"|\b(?:place|enter|execute|open|close)\s+(?:a\s+)?(?:trade|order|position)\b"
    r"|\b(?:should|recommend(?:ed|ing)?|suggest(?:ed|ing)?)\s+"
    r"(?:buy|buying|sell|selling|go\s+long|go\s+short)\b"
    r"(?:\s+(?:now|immediately|today))?",
    re.IGNORECASE,
)
_DEFAULT_QUESTION = "Summarize this saved Gold Snapshot and the specialist panel."


def _resolve_path(raw: str) -> Path:
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (_ROOT / path)


def _parse_ids(raw: str) -> list[int]:
    if not raw:
        return []
    return [int(item.strip()) for item in raw.split(",") if item.strip()]


def _parse_agents(raw: str) -> list[str]:
    names = [item.strip() for item in raw.split(",") if item.strip()]
    unknown = [name for name in names if name not in _AGENTS]
    if unknown:
        raise ValueError(f"unknown agent(s): {', '.join(unknown)}")
    return names


def _normalise_number(token: str) -> str:
    cleaned = token.strip().replace(",", "").replace("%", "").replace("+", "")
    try:
        value = float(cleaned)
    except ValueError:
        return cleaned
    if value == 0:
        return "0"
    if value.is_integer():
        return str(int(value))
    return format(value, ".12g")


def _numbers_in(text: str) -> set[str]:
    return {_normalise_number(match.group(0)) for match in _NUMBER_RE.finditer(text)}


def _numeric_audit(content: str, *contexts: object) -> list[str]:
    context_text = " ".join(
        context
        if isinstance(context, str)
        else json.dumps(context, ensure_ascii=True, default=str)
        for context in contexts
    )
    allowed = _numbers_in(context_text)
    unknown: set[str] = set()
    for match in _NUMBER_RE.finditer(content):
        token = match.group(0)
        value = _normalise_number(token)
        candidates = {value}
        if token.rstrip().endswith("%"):
            try:
                candidates.add(_normalise_number(str(float(value) / 100)))
            except ValueError:
                pass
        if not candidates & allowed:
            unknown.add(value)
    return sorted(unknown)


def _trade_advice_flags(content: str) -> list[str]:
    flags: list[str] = []
    for match in _TRADE_ADVICE_RE.finditer(content):
        prefix = content[max(0, match.start() - 24) : match.start()].lower()
        if re.search(r"\b(?:no|not|never)\b", prefix):
            continue
        flags.append(match.group(0))
    return flags


def _select_records(
    store: SnapshotStore,
    ids: list[int],
    limit: int,
) -> list[SnapshotHistoryRecord]:
    if ids:
        available = {record.id: record for record in store.list(limit=1_000)}
        missing = [record_id for record_id in ids if record_id not in available]
        if missing:
            raise ValueError(
                "saved snapshot id(s) not found: "
                + ", ".join(str(record_id) for record_id in missing)
            )
        return [available[record_id] for record_id in ids]
    return store.list(limit=limit)


def _analogs_for(
    store: SnapshotStore,
    record: SnapshotHistoryRecord,
    payload: dict[str, object],
):
    try:
        outcomes = store.list_outcomes(limit=10_000)
        return (
            find_analogs(payload, outcomes, snapshot_id=record.id),
            None,
        )
    except (HistoryError, AnalogError, ValueError) as exc:
        return None, str(exc)


def _run(args: argparse.Namespace) -> dict[str, object]:
    config_path = _resolve_path(args.config)
    config = load_config(config_path)
    resolved = get_engine(config, "llamacpp")
    if resolved is None:
        raise RuntimeError("local explanation engine is unavailable")
    engine_key, engine = resolved
    model = config.intelligence.default_model
    store = SnapshotStore(default_history_path())
    records = _select_records(store, _parse_ids(args.ids), args.limit)
    if not records:
        raise RuntimeError("no saved snapshots found")

    results: list[dict[str, object]] = []
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        for agent_name in _parse_agents(args.agents):
            agent_cls = _AGENTS[agent_name]
            agent = agent_cls(engine, model, tools=[])
            for record in records:
                payload = json.loads(record.payload_json)
                if not isinstance(payload, dict):
                    raise ValueError(f"snapshot #{record.id} payload is not an object")
                analogs, analog_warning = _analogs_for(store, record, payload)
                started = time.perf_counter()
                result = agent.explain_payload(
                    payload,
                    args.question,
                    analogs=analogs,
                )
                elapsed_ms = (time.perf_counter() - started) * 1000
                manifest = build_evidence_manifest(payload)
                audit = audit_citations(result.content, manifest)
                synthesis = agent._synthesize(payload)
                synthesis_data = (
                    agent._synthesis_payload(synthesis) if synthesis else {}
                )
                results.append(
                    {
                        "agent": agent_name,
                        "snapshot_id": record.id,
                        "elapsed_ms": round(elapsed_ms, 1),
                        "chars": len(result.content),
                        "words": len(result.content.split()),
                        "content": result.content,
                        "bias": result.metadata.get("bias"),
                        "confidence": result.metadata.get("confidence"),
                        "bias_matches_snapshot": result.metadata.get("bias")
                        == payload.get("bias"),
                        "confidence_matches_snapshot": result.metadata.get(
                            "confidence"
                        )
                        == payload.get("confidence"),
                        "consensus": result.metadata.get("consensus"),
                        "fallback": bool(result.metadata.get("fallback")),
                        "error": bool(result.metadata.get("error")),
                        "invalid_output": bool(
                            result.metadata.get("invalid_output")
                        ),
                        "citation_count": audit.citation_count,
                        "citation_target": result.metadata.get(
                            "citation_target"
                        ),
                        "citation_repair_attempted": bool(
                            result.metadata.get("citation_repair_attempted")
                        ),
                        "citation_repair_succeeded": bool(
                            result.metadata.get("citation_repair_succeeded")
                        ),
                        "citation_compliance": result.metadata.get(
                            "citation_compliance"
                        ),
                        "unknown_citations": list(audit.unknown),
                        "uncited_source_ids": list(audit.uncited),
                        "numbers_not_in_context": _numeric_audit(
                            result.content,
                            payload,
                            manifest.to_dict(),
                            synthesis_data,
                            analogs.to_dict() if analogs else {},
                        ),
                        "trade_advice_flags": _trade_advice_flags(result.content),
                        "analog_warning": analog_warning,
                    }
                )
    finally:
        close = getattr(engine, "close", None)
        if callable(close):
            close()

    return {
        "config": str(config_path),
        "engine": engine_key,
        "model": model,
        "question": args.question,
        "started_at": started_at,
        "snapshot_ids": [record.id for record in records],
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run read-only LFM3/Bonsai explanation benchmarks."
    )
    parser.add_argument(
        "--config",
        default="config/jarvis.toml",
        help="Runtime config path (default: config/jarvis.toml).",
    )
    parser.add_argument(
        "--ids",
        default="",
        help="Comma-separated saved snapshot ids; overrides --limit selection.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of latest snapshots when --ids is empty (default: 5).",
    )
    parser.add_argument(
        "--agents",
        default="master,technical",
        help="Comma-separated agents from master,technical.",
    )
    parser.add_argument(
        "--question",
        default=_DEFAULT_QUESTION,
        help="Fixed question used for every generation.",
    )
    parser.add_argument(
        "--out",
        default="",
        help="Optional JSON output path; stdout is used when omitted.",
    )
    args = parser.parse_args(argv)
    try:
        payload = _run(args)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    text = json.dumps(payload, ensure_ascii=True, indent=2)
    if args.out:
        output = _resolve_path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {output}", file=sys.stderr)
    else:
        print(text)
    print(
        f"benchmarked {len(payload['results'])} runs on "
        f"{len(payload['snapshot_ids'])} snapshots with "
        f"{payload['model']} ({payload['engine']}).",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
