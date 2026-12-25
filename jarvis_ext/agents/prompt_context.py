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
_NEWS_SOURCE_LIMIT = 240
_NEWS_URL_LIMIT = DEFAULT_UNTRUSTED_LIMIT
_EVENT_FIELDS = (
    ("title", "event title"),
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
        detail = source.get("detail")
        source["detail"] = _wrap_field(
            detail,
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
            item["title"] = _wrap_field(
                item.get("title"),
                label="news headline",
                limit=_NEWS_TITLE_LIMIT,
                source=source,
            )
            item["summary"] = _wrap_field(
                item.get("summary"),
                label="news summary",
                limit=_NEWS_SUMMARY_LIMIT,
                source=source,
            )
            item["url"] = _wrap_field(
                item.get("url"),
                label="news URL",
                limit=_NEWS_URL_LIMIT,
            )
            item["item_id"] = _wrap_field(
                item.get("item_id"),
                label="news identifier",
                limit=_NEWS_URL_LIMIT,
            )
            item["source"] = _wrap_field(
                item.get("source"),
                label="news source",
                limit=_NEWS_SOURCE_LIMIT,
            )
            item["sources"] = _wrap_source_list(item.get("sources"))
    coverage = news.get("category_coverage")
    if isinstance(coverage, (list, tuple)):
        for entry in coverage:
            if isinstance(entry, dict):
                entry["sources"] = _wrap_source_list(entry.get("sources"))


def _wrap_source_list(value: Any) -> Any:
    if not isinstance(value, (list, tuple)):
        return value
    return [
        _wrap_field(
            item,
            label="news source",
            limit=_NEWS_SOURCE_LIMIT,
        )
        for item in value
    ]


def _wrap_event_risk(prompt: dict[str, Any]) -> None:
    risk = prompt.get("event_risk")
    if not isinstance(risk, dict):
        return
    risk["summary"] = _wrap_field(
        risk.get("summary"),
        label="event summary",
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="event_risk",
    )
    warnings = risk.get("warnings")
    if isinstance(warnings, (list, tuple)):
        risk["warnings"] = [
            _wrap_field(
                warning,
                label="event warning",
                limit=DEFAULT_UNTRUSTED_LIMIT,
                source="event_risk.warnings",
            )
            for warning in warnings
        ]
    events = risk.get("events")
    if isinstance(events, (list, tuple)):
        for event in events:
            if isinstance(event, dict):
                _wrap_external_fields(event, _EVENT_FIELDS)


def _wrap_surprises(prompt: dict[str, Any]) -> None:
    surprises = prompt.get("surprise_context")
    if not isinstance(surprises, dict):
        return
    events = surprises.get("events")
    if isinstance(events, (list, tuple)):
        for surprise in events:
            if not isinstance(surprise, dict):
                continue
            event = surprise.get("event")
            if isinstance(event, dict):
                _wrap_external_fields(event, _RELEASE_FIELDS)


def _wrap_external_fields(
    event: dict[str, Any],
    fields: tuple[tuple[str, str], ...],
) -> None:
    source = _first_text(event, "source_url", "source")
    for key, label in fields:
        field_source = None if key in ("source", "source_url") else source
        event[key] = _wrap_field(
            event.get(key),
            label=label,
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source=field_source,
        )


def _wrap_derived(prompt: dict[str, Any]) -> None:
    prompt["decision_reason"] = _wrap_field(
        prompt.get("decision_reason"),
        label="event-derived context",
        limit=DEFAULT_UNTRUSTED_LIMIT,
        source="snapshot",
    )
    _wrap_list(prompt, "confidence_reasons", label="event-derived context")
    explanation = prompt.get("explanation")
    if not isinstance(explanation, dict):
        return
    for key in _DERIVED_TEXT_FIELDS:
        explanation[key] = _wrap_field(
            explanation.get(key),
            label="event-derived context",
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source="snapshot",
        )
    for key in _DERIVED_LIST_FIELDS:
        _wrap_list(explanation, key, label="event-derived context")


def _wrap_list(
    target: dict[str, Any],
    key: str,
    *,
    label: str,
) -> None:
    value = target.get(key)
    if not isinstance(value, (list, tuple)):
        return
    target[key] = [
        _wrap_field(
            item,
            label=label,
            limit=DEFAULT_UNTRUSTED_LIMIT,
            source="snapshot",
        )
        for item in value
    ]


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
