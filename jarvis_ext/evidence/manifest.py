"""Build a deterministic evidence manifest from a saved Gold Snapshot."""

from __future__ import annotations

import re
from typing import Any, Mapping

from jarvis_ext.evidence.types import (
    CitationAudit,
    EvidenceError,
    EvidenceManifest,
    EvidenceSource,
)

MAX_SOURCES = 40
MAX_DETAIL_CHARS = 320
_CITATION = re.compile(r"\[([Ss]\d+(?:\s*,\s*[Ss]\d+)*)\]")
_SOURCE_ID = re.compile(r"^S[1-9][0-9]*$")


def build_evidence_manifest(payload: Mapping[str, Any]) -> EvidenceManifest:
    if not isinstance(payload, Mapping):
        raise EvidenceError("snapshot payload must be an object.")
    sources: list[EvidenceSource] = []
    warnings: list[str] = []
    truncated = False

    def add(
        label: str,
        detail: object,
        source: str,
        stance: object = None,
    ) -> None:
        nonlocal truncated
        if len(sources) >= MAX_SOURCES:
            truncated = True
            return
        text = _text(detail)
        if not text:
            return
        if len(text) > MAX_DETAIL_CHARS:
            text = text[: MAX_DETAIL_CHARS - 3].rstrip() + "..."
        sources.append(
            EvidenceSource(
                id=f"S{len(sources) + 1}",
                label=_text(label, "Evidence") or "Evidence",
                detail=text,
                source=_text(source, "snapshot") or "snapshot",
                stance=(
                    _text(stance)
                    if isinstance(stance, str) and stance.strip()
                    else None
                ),
            )
        )

    for index, item in enumerate(_items(payload.get("evidence"))):
        if isinstance(item, Mapping):
            add(
                _text(item.get("factor"), "Evidence") or "Evidence",
                item.get("detail"),
                f"evidence[{index}]",
                item.get("stance"),
            )

    technical = _obj(payload.get("technical"))
    if technical:
        parts: list[str] = []
        close = _num(technical.get("close"))
        change = _pct(technical.get("change_pct"))
        if close:
            parts.append(f"Close {close}" + (f" ({change})" if change else ""))
        for key, label in (
            ("trend", "trend"),
            ("momentum", "momentum"),
            ("regime", "regime"),
            ("volatility", "volatility"),
            ("trend_strength", "trend strength"),
        ):
            value = _text(technical.get(key))
            if value:
                parts.append(f"{label} {value}")
        indicators = _obj(technical.get("indicators"))
        for key, label in (
            ("rsi", "RSI"),
            ("adx", "ADX"),
            ("atr_pct", "ATR %"),
            ("support", "support"),
            ("resistance", "resistance"),
        ):
            value = _num(indicators.get(key))
            if value:
                parts.append(f"{label} {value}")
        if parts:
            add("Technical snapshot", "; ".join(parts) + ".", "technical")

    for index, item in enumerate(_items(payload.get("macro"))):
        if not isinstance(item, Mapping):
            continue
        key = _text(item.get("key"), f"Macro {index + 1}") or "Macro"
        parts = []
        price = _num(item.get("price"))
        if price:
            parts.append(f"Price {price}")
        percent = _pct(item.get("percent_change"))
        if percent:
            parts.append(f"change {percent}")
        basis = _num(item.get("change_bps"))
        if basis:
            parts.append(f"change {basis} bps")
        as_of = _text(item.get("as_of"))
        if as_of:
            parts.append(f"as of {as_of}")
        add(key, "; ".join(parts) + "." if parts else "", f"macro[{index}]")

    event_risk = _obj(payload.get("event_risk"))
    if event_risk:
        level = _text(event_risk.get("level"), "unknown") or "unknown"
        blackout = "active" if event_risk.get("blackout") else "inactive"
        summary = _text(event_risk.get("summary"))
        parts = [f"Level {level}", f"blackout {blackout}"]
        if summary:
            parts.append(summary)
        events = _items(event_risk.get("events"))
        for event in events[:3]:
            if isinstance(event, Mapping):
                title = _text(event.get("title"), "event") or "event"
                when = _text(event.get("scheduled_at"))
                impact = _text(event.get("impact"))
                detail = title
                if when:
                    detail += f" at {when}"
                if impact:
                    detail += f" ({impact})"
                parts.append(detail)
        add("Event risk", "; ".join(parts) + ".", "event_risk")

    for key, label in (
        ("weekly_context", "Weekly context"),
        ("four_hour_context", "4H context"),
    ):
        context = _obj(payload.get(key))
        if not context:
            continue
        analysis = _obj(context.get("analysis"))
        parts = []
        alignment = _text(context.get("alignment"))
        if alignment:
            parts.append(f"Alignment {alignment}")
        trend = _text(analysis.get("trend"))
        if trend:
            parts.append(f"trend {trend}")
        momentum = _text(analysis.get("momentum"))
        if momentum:
            parts.append(f"momentum {momentum}")
        if parts:
            add(label, "; ".join(parts) + ".", key)

    news = _obj(payload.get("news_context"))
    if news:
        coverage_parts: list[str] = []
        for entry in _items(news.get("category_coverage")):
            if not isinstance(entry, Mapping):
                continue
            category = _text(entry.get("category"), "category")
            headline_count = _text(entry.get("headline_count"))
            source_names = _text_list(entry.get("sources"))
            if not source_names or not headline_count:
                continue
            official = (
                " official" if entry.get("official_source") is True else ""
            )
            coverage_parts.append(
                f"{category}: {len(source_names)} source(s), "
                f"{headline_count} headline(s){official}"
            )
        if coverage_parts:
            add(
                "News coverage",
                "; ".join(coverage_parts),
                "news_context.category_coverage",
            )
        for index, item in enumerate(_items(news.get("items"))):
            if not isinstance(item, Mapping):
                continue
            title = _text(item.get("title"), "Headline") or "Headline"
            source_names = _text_list(item.get("sources"))
            if not source_names:
                source = _text(item.get("source"))
                if source:
                    source_names = [source]
            published = _text(item.get("published_at"))
            parts = [title]
            if source_names:
                parts.append("; ".join(source_names))
            if published:
                parts.append(published)
            add(
                "Headline",
                " - ".join(parts),
                f"news_context.items[{index}]",
            )

    surprises = _obj(payload.get("surprise_context"))
    if surprises:
        for index, item in enumerate(_items(surprises.get("events"))):
            if not isinstance(item, Mapping):
                continue
            event = _obj(item.get("event"))
            title = _text(event.get("title"), "Release") or "Release"
            direction = _text(item.get("direction"), "unknown") or "unknown"
            actual = _text(event.get("actual"))
            forecast = _text(event.get("forecast"))
            parts = [f"{title} surprise {direction}"]
            if actual:
                parts.append(f"actual {actual}")
            if forecast:
                parts.append(f"forecast {forecast}")
            add("Release surprise", "; ".join(parts) + ".", f"surprise_context.events[{index}]")

    quality = _obj(payload.get("quality"))
    missing = _text_list(payload.get("missing"))
    quality_warnings = _text_list(quality.get("warnings"))
    issues = missing + quality_warnings
    if issues:
        add("Data limits", "; ".join(issues[:6]), "missing+quality.warnings")

    if truncated:
        warnings.append(
            f"Evidence manifest stopped at {MAX_SOURCES} sources; additional "
            "snapshot fields were not included."
        )
    return EvidenceManifest(tuple(sources), tuple(warnings))


def audit_citations(
    content: str,
    manifest: EvidenceManifest,
) -> CitationAudit:
    if not isinstance(content, str):
        raise EvidenceError("explanation content must be text.")
    if not isinstance(manifest, EvidenceManifest):
        raise EvidenceError("citation audit requires an EvidenceManifest.")
    seen: list[str] = []
    count = 0
    for match in _CITATION.finditer(content):
        for part in match.group(1).split(","):
            source_id = part.strip().upper()
            if not _SOURCE_ID.fullmatch(source_id):
                continue
            count += 1
            if source_id not in seen:
                seen.append(source_id)
    known = {source.id for source in manifest.sources}
    cited = tuple(sorted(seen, key=_source_rank))
    unknown = tuple(
        source_id for source_id in cited if source_id not in known
    )
    uncited = tuple(
        sorted((known - set(cited)), key=_source_rank)
    )
    return CitationAudit(
        cited=cited,
        unknown=unknown,
        uncited=uncited,
        citation_count=count,
    )


def _source_rank(source_id: str) -> int:
    return int(source_id[1:])


def _obj(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _items(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: object, default: str = "") -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return default


def _text_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _num(value: object, digits: int = 2) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:,.{digits}f}"
    return ""


def _pct(value: object, digits: int = 2) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:+.{digits}f}%"
    return ""


__all__ = ["MAX_DETAIL_CHARS", "MAX_SOURCES", "audit_citations", "build_evidence_manifest"]
