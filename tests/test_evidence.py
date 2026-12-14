from __future__ import annotations

import pytest

from jarvis_ext.evidence import (
    EvidenceError,
    EvidenceManifest,
    EvidenceSource,
    audit_citations,
    build_evidence_manifest,
)


def _payload() -> dict[str, object]:
    return {
        "evidence": [
            {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
            {"factor": "dxy", "stance": "bearish", "detail": "Dollar firm."},
        ],
        "technical": {
            "close": 3647.03367,
            "change_pct": -1.3809,
            "trend": "sideways",
            "momentum": "bearish",
            "regime": "consolidation",
            "volatility": "normal",
            "trend_strength": "none",
            "indicators": {"rsi": 40.5, "support": 3426.48},
        },
        "macro": [
            {
                "key": "DXY",
                "price": 105.605,
                "percent_change": -0.062,
                "as_of": "2026-12-11T02:30:32+00:00",
            }
        ],
        "event_risk": {
            "level": "low",
            "blackout": False,
            "summary": "No high-impact events in 24h.",
            "events": [],
        },
        "weekly_context": {
            "alignment": "confirms",
            "analysis": {"trend": "up", "momentum": "firm"},
        },
        "news_context": {
            "items": [
                {
                    "title": "Gold steady",
                    "source": "Forexlive",
                    "sources": ["CNBC Economy", "Forexlive"],
                    "published_at": "2026-12-10T21:00:00+00:00",
                }
            ],
            "category_coverage": [
                {
                    "category": "gold",
                    "headline_count": 1,
                    "sources": ["CNBC Economy", "Forexlive"],
                    "official_source": False,
                }
            ],
        },
        "surprise_context": {
            "events": [
                {
                    "event": {"title": "CPI", "actual": 337.2, "forecast": 336.9},
                    "direction": "above",
                }
            ]
        },
        "missing": ["dxy"],
        "quality": {"warnings": ["calendar delayed"]},
    }


def test_manifest_is_deterministic_and_ordered() -> None:
    manifest = build_evidence_manifest(_payload())

    assert [source.id for source in manifest.sources] == [
        f"S{index}" for index in range(1, len(manifest.sources) + 1)
    ]
    assert manifest.sources[0].label == "trend"
    assert manifest.sources[0].source == "evidence[0]"
    technical = next(
        source for source in manifest.sources if source.label == "Technical snapshot"
    )
    assert "Close 3,647.03" in technical.detail
    assert "RSI 40.50" in technical.detail
    headline = next(
        source for source in manifest.sources if source.label == "Headline"
    )
    assert "CNBC Economy; Forexlive" in headline.detail
    coverage = next(
        source
        for source in manifest.sources
        if source.label == "News coverage"
    )
    assert "gold: 2 source(s), 1 headline(s)" in coverage.detail
    assert any(source.label == "Release surprise" for source in manifest.sources)
    assert manifest.warnings == ()


def test_manifest_requires_an_object() -> None:
    with pytest.raises(EvidenceError, match="must be an object"):
        build_evidence_manifest([])  # type: ignore[arg-type]


def test_citation_audit_reports_cited_unknown_and_uncited() -> None:
    manifest = EvidenceManifest(
        (
            EvidenceSource("S1", "one", "detail one", "evidence[0]"),
            EvidenceSource("S2", "two", "detail two", "evidence[1]"),
            EvidenceSource("S3", "three", "detail three", "evidence[2]"),
        )
    )

    audit = audit_citations("Bias: WAIT [S1]. Context [S2, S9] and [S1].", manifest)

    assert audit.cited == ("S1", "S2", "S9")
    assert audit.unknown == ("S9",)
    assert audit.uncited == ("S3",)
    assert audit.citation_count == 4
    assert audit.ok is False
    assert "unknown evidence sources" in audit.warnings[0]


def test_citation_audit_flags_missing_citations() -> None:
    manifest = EvidenceManifest(
        (EvidenceSource("S1", "one", "detail one", "evidence[0]"),)
    )

    audit = audit_citations("Bias: WAIT with no sources.", manifest)

    assert audit.cited == ()
    assert audit.unknown == ()
    assert audit.uncited == ("S1",)
    assert audit.citation_count == 0
    assert audit.ok is False
    assert audit.warnings == ("Explanation contains no evidence source citations.",)


def test_citation_audit_accepts_lowercase_and_commas() -> None:
    manifest = EvidenceManifest(
        (
            EvidenceSource("S1", "one", "detail one", "evidence[0]"),
            EvidenceSource("S2", "two", "detail two", "evidence[1]"),
        )
    )

    audit = audit_citations("Cites [s1] and [S1, S2].", manifest)

    assert audit.cited == ("S1", "S2")
    assert audit.uncited == ()
    assert audit.unknown == ()
    assert audit.citation_count == 3
    assert audit.ok is True
