"""Prompt-safe rendering of snapshot and evidence context."""

from __future__ import annotations

import json
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from jarvis_ext.evidence import MAX_DETAIL_CHARS, EvidenceManifest
from jarvis_ext.security.untrusted import (
    DEFAULT_UNTRUSTED_LIMIT,
    wrap_untrusted,
)

_NEWS_TITLE_LIMIT = 300
_NEWS_SUMMARY_LIMIT = 500
_EVENT_FIELDS = (
    ("title", "event title"),
    ("currency", "event currency"),
    ("impact", "event impact"),
    ("scheduled_at", "event time"),
    ("scheduled_date", "event date"),
    ("forecast", "event value"),
    ("previous", "event value"),
    ("actual", "event value"),
    ("status", "event status"),
    ("confidence", "event confidence"),
    ("source", "event source"),
    ("source_url", "event URL"),
    ("event_id", "event identifier"),
)
_RELEASE_FIELDS = (
    ("title", "release title"),
    ("currency", "release currency"),
    ("impact", "release impact"),
    ("scheduled_at", "release time"),
    ("unit", "release unit"),
    ("multiplier", "release multiplier"),
    ("time_mode", "release time mode"),
    ("source", "release source"),
    ("source_url", "release URL"),
    ("event_id", "release identifier"),
)
_DERIVED_TEXT_FIELDS = ("why", "matters")
_DERIVED_LIST_FIELDS = ("supports", "watch_next")


def build_prompt_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deep-copied snapshot payload with external text wrapped."""
    if not isinstance(payload, Mapping):
        raise TypeError("prompt payload expects a mapping.")
    prompt = deepcopy(dict(payload))
    _wrap_news(prompt)
    _wrap_event_risk(prompt)
    _wrap_surprises(prompt)
    _wrap_derived(prompt)
    return prompt


def build_prompt_manifest(manifest: EvidenceManifest) -> dict[str, Any]:
    """Return prompt JSON data for an evidence manifest without changing ids."""
    if not isinstance(manifest, EvidenceManifest):
        raise TypeError("prompt manifest expects an EvidenceManifest.")
    data = manifest.to_dict()
    for source in data["sources"]:
        if not isinstance(source, dict):
            continue
        _wrap_key(
            source,
            "detail",
            label="evidence detail",
            limit=MAX_DETAIL_CHARS,
            source=source.get("source"),
        )
    return data


def prompt_json(value: Any) -> str:
    """Serialize prompt context with the existing compact JSON convention."""
    return json.dumps(
        value,
        ensure_ascii=True,
        separators=(",", ":"),
        default=str,
    )


def _wrap_news(prompt: dict[str, Any]) -> None:
    news = prompt.get("news_context")
    if not isinstance(news, dict):
        return
    items = news.get("items")
    if isinstance(items, (list, tuple)):
        for item in items:
            if not isinstance(item, dict):
                continue
            source = _first_text(item, "url")
            _wrap_key(
                item,
                "title",
                label="news headline",
                limit=_NEWS_TITLE_LIMIT,
                source=source,
            )
            _wrap_key(
                item,
                "summary",
                label="news summary",
                limit=_NEWS_SUMMARY_LIMIT,
                source=source,
            )
            for key, label in (
                ("url", "news URL"),
                ("item_id", "news identifier"),
                ("source", "news source"),
            ):
                _wrap_key(
                    item,
                    key,
                    label=label,
                    limit=DEFAULT_UNTRUSTED_LIMIT,
                )
            if "sources" in item:
                item["sources"] = _wrap_source_list(item.get("sources"))
    coverage = news.get("category_coverage")
    if isinstance(coverage, (list, tuple)):
        for entry in coverage:
            if isinstance(entry, dict) and "sources" in entry:
                entry["sources"] = _wrap_source_list(entry.get("sources"))


def _wrap_sequence(
    value: Any,
    *,
    label: str,
    limit: int,
    source: Any = None,
) -> Any:
    if not isinstance(value, (list, tuple)):
        return value
    return [
        _wrap_field(
            item,
            label=label,
            limit=limit,
            source=source,
        )
        for item in value
    ]


def _wrap_source_list(value: Any) -> Any:
    return _wrap_sequence(
        value,
        label="news source",
        limit=DEFAULT_UNTRUSTED_LIMIT,
    )


def _wrap_event_risk(prompt: dict[str, Any]) -> None:
    risk = prompt.get("event_risk")
    if not isinstance(risk, dict):
        return
    _wrap_key(
        risk,
        "summary",
        label="event summary",
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="event_risk",
    )
    if "warnings" in risk:
        risk["warnings"] = _wrap_sequence(
            risk.get("warnings"),
            label="event warning",
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source="event_risk.warnings",
        )
    events = risk.get("events")
    if isinstance(events, (list, tuple)):
        for event in events:
            if isinstance(event, dict):
                _wrap_external_fields(event, _EVENT_FIELDS)


def _wrap_surprises(prompt: dict[str, Any]) -> None:
    surprises = prompt.get("surprise_context")
    if not isinstance(surprises, dict):
        return
    _wrap_key(
        surprises,
        "summary",
        label="release summary",
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="surprise_context",
    )
    if "warnings" in surprises:
        surprises["warnings"] = _wrap_sequence(
            surprises.get("warnings"),
            label="release warning",
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source="surprise_context.warnings",
        )
    events = surprises.get("events")
    if isinstance(events, (list, tuple)):
        for surprise in events:
            if not isinstance(surprise, dict):
                continue
            _wrap_key(
                surprise,
                "note",
                label="release note",
                limit=DEFAULT_UNTRUSTED_LIMIT,
                source="surprise_context",
            )
            event = surprise.get("event")
            if isinstance(event, dict):
                _wrap_external_fields(event, _RELEASE_FIELDS)
            reaction = surprise.get("reaction")
            if isinstance(reaction, dict):
                _wrap_key(
                    reaction,
                    "note",
                    label="release reaction",
                    limit=DEFAULT_UNTRUSTED_LIMIT,
                    source="surprise_context",
                )
                points = reaction.get("points")
                if isinstance(points, (list, tuple)):
                    for point in points:
                        if isinstance(point, dict):
                            _wrap_key(
                                point,
                                "note",
                                label="release reaction",
                                limit=DEFAULT_UNTRUSTED_LIMIT,
                                source="surprise_context",
                            )


def _wrap_external_fields(
    event: dict[str, Any],
    fields: tuple[tuple[str, str], ...],
) -> None:
    source = _first_text(event, "source_url", "source")
    for key, label in fields:
        field_source = None if key in ("source", "source_url") else source
        _wrap_key(
            event,
            key,
            label=label,
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source=field_source,
        )


def _wrap_derived(prompt: dict[str, Any]) -> None:
    _wrap_key(
        prompt,
        "decision_reason",
        label="event-derived context",
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="snapshot",
    )
    _wrap_list(prompt, "confidence_reasons", label="event-derived context")
    explanation = prompt.get("explanation")
    if not isinstance(explanation, dict):
        return
    for key in _DERIVED_TEXT_FIELDS:
        _wrap_key(
            explanation,
            key,
            label="event-derived context",
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source="snapshot",
        )
    for key in _DERIVED_LIST_FIELDS:
        _wrap_list(explanation, key, label="event-derived context")


def _wrap_key(
    target: dict[str, Any],
    key: str,
    *,
    label: str,
    limit: int,
    source: Any = None,
) -> None:
    if key not in target:
        return
    target[key] = _wrap_field(
        target.get(key),
        label=label,
        limit=limit,
        source=source,
    )


def _wrap_list(
    target: dict[str, Any],
    key: str,
    *,
    label: str,
) -> None:
    if key not in target:
        return
    target[key] = _wrap_sequence(
        target.get(key),
        label=label,
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="snapshot",
    )


def _wrap_field(
    value: Any,
    *,
    label: str,
    limit: int,
    source: Any = None,
) -> Any:
    if not isinstance(value, str) or not value.strip():
        return value
    resolved_source = source if isinstance(source, str) and source.strip() else None
    return wrap_untrusted(
        value,
        label=label,
        source=resolved_source,
        limit=limit,
    )


def _first_text(target: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = target.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


__all__ = [
    "build_prompt_manifest",
    "build_prompt_payload",
    "prompt_json",
]
