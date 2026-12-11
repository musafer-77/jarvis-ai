"""Tests for the cached master explanation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from jarvis_ext.evidence import EvidenceSource
from jarvis_ext.explanations import (
    CACHE_VERSION,
    EXPLANATION_CACHE_ENV,
    ExplanationCacheError,
    ExplanationRecord,
    default_explanation_path,
    load_explanation,
    save_explanation,
)

_DIGEST = hashlib.sha256(b"snapshot").hexdigest()


def _record(**overrides: object) -> ExplanationRecord:
    values: dict[str, object] = {
        "version": 1,
        "snapshot_id": 61,
        "payload_sha256": _DIGEST,
        "generated_at": "2026-12-10T06:15:08+00:00",
        "recorded_at": "2026-12-10T07:00:00+00:00",
        "model": "qwen-test",
        "content": "Bias: NO CLEAR DIRECTION\nConfidence: low",
        "bias": "no_clear_direction",
        "confidence": "low",
        "consensus": "non_directional",
        "fallback": False,
        "error": False,
    }
    values.update(overrides)
    return ExplanationRecord(**values)  # type: ignore[arg-type]


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "master_explanation.json"

    assert load_explanation(path) is None
    saved = save_explanation(_record(), path)

    assert saved == path.resolve()
    assert load_explanation(path) == _record()
    assert not list(tmp_path.glob("*.tmp"))


def test_cache_rejects_repository_path(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(
        EXPLANATION_CACHE_ENV,
        str(Path.cwd() / "master_explanation.json"),
    )

    with pytest.raises(ExplanationCacheError, match="inside the repository"):
        default_explanation_path()


def test_cache_honors_env_override(monkeypatch, tmp_path: Path) -> None:
    target = tmp_path / "custom" / "explanation.json"
    monkeypatch.setenv(EXPLANATION_CACHE_ENV, str(target))

    assert default_explanation_path() == target.resolve()


@pytest.mark.parametrize(
    "content",
    [
        "{}",
        '{"version": 1}',
        json.dumps({"version": 2}),
        json.dumps({"unexpected": True}),
        "[]",
        "not json",
    ],
)
def test_cache_rejects_malformed_json(tmp_path: Path, content: str) -> None:
    path = tmp_path / "master_explanation.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ExplanationCacheError):
        load_explanation(path)


@pytest.mark.parametrize(
    "overrides",
    [
        {"snapshot_id": 0},
        {"payload_sha256": "abc"},
        {"payload_sha256": "A" * 64},
        {"content": "   "},
        {"consensus": "sideways"},
        {"fallback": "no"},
        {"version": 3},
    ],
)
def test_record_validates_fields(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        _record(**overrides)


def test_cache_rejects_unknown_or_missing_fields(tmp_path: Path) -> None:
    path = tmp_path / "master_explanation.json"
    data = _record().to_dict()
    data.pop("content")
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ExplanationCacheError, match="missing"):
        load_explanation(path)

    data = _record().to_dict()
    data["extra"] = "field"
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ExplanationCacheError, match="unknown"):
        load_explanation(path)


def test_v1_cache_without_source_fields_still_loads(tmp_path: Path) -> None:
    path = tmp_path / "master_explanation.json"
    data = _record(version=1).to_dict()
    for name in (
        "sources",
        "cited_source_ids",
        "unknown_citations",
        "uncited_source_ids",
        "citation_count",
    ):
        data.pop(name)
    path.write_text(json.dumps(data), encoding="utf-8")

    loaded = load_explanation(path)

    assert loaded is not None
    assert loaded.version == 1
    assert loaded.sources == ()
    assert loaded.citation_count == 0


def test_v2_cache_round_trips_sources_and_citations(tmp_path: Path) -> None:
    path = tmp_path / "master_explanation.json"
    source = EvidenceSource(
        "S1",
        "trend",
        "Uptrend.",
        "evidence[0]",
        "bullish",
    )
    record = _record(
        version=CACHE_VERSION,
        sources=(source,),
        cited_source_ids=("S1",),
        unknown_citations=(),
        uncited_source_ids=(),
        citation_count=1,
    )

    save_explanation(record, path)

    loaded = load_explanation(path)
    assert loaded == record
    assert loaded is not None
    assert loaded.sources[0].id == "S1"
    assert loaded.citation_count == 1
