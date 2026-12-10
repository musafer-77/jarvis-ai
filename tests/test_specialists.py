from __future__ import annotations

import json
from typing import Any

import pytest

from jarvis_ext.specialists import (
    SynthesisError,
    analyze_snapshot,
    render_synthesis,
    synthesis_payload,
)
from jarvis_ext.specialists.analysis import _bias_direction


def _payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "symbol": "XAU/USD",
        "interval": "1day",
        "generated_at": "2026-12-10T05:00:00Z",
        "bias": "buy_bias",
        "confidence": "medium",
        "confidence_reasons": ["Trend and momentum agree."],
        "decision_reason": "Trend and macro confirm.",
        "contradictions": [],
        "missing": [],
        "evidence": [
            {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
            {"factor": "momentum", "stance": "bullish", "detail": "RSI firm."},
            {"factor": "structure", "stance": "bullish", "detail": "Higher lows."},
            {"factor": "breakout", "stance": "neutral", "detail": "No breakout."},
            {"factor": "volatility", "stance": "neutral", "detail": "ATR normal."},
            {"factor": "dxy", "stance": "bullish", "detail": "DXY weak."},
            {"factor": "us10y", "stance": "bullish", "detail": "Yields soft."},
            {"factor": "us2y", "stance": "bullish", "detail": "Yields soft."},
        ],
        "technical": {
            "regime": "trending",
            "volatility": "normal",
            "trend_strength": "strong",
            "anomalies": [],
            "contradictions": [],
            "data_quality": {
                "usable": True,
                "full": True,
                "stale": False,
                "flags": [],
            },
        },
        "event_risk": {
            "available": True,
            "level": "elevated",
            "blackout": False,
            "summary": "Two high-impact events in 24h.",
            "events": [],
            "warnings": [],
        },
        "news_context": {
            "available": True,
            "items": [{"title": "Gold steady"}],
            "categories": ["market"],
            "warnings": [],
        },
        "surprise_context": {"available": True, "events": [], "warnings": []},
        "weekly_context": {"alignment": "supports"},
        "four_hour_context": {"alignment": "supports"},
        "quality": {"macro_complete": True, "warnings": []},
        "explanation": {
            "could_change": ["DXY strength returns."],
            "watch_next": ["US CPI tomorrow."],
        },
        "disclaimer": "Analysis only.",
    }
    payload.update(overrides)
    return payload


def test_groups_technical_and_usd_evidence() -> None:
    synthesis = analyze_snapshot(_payload())

    technical = synthesis.view("technical")
    usd = synthesis.view("usd_rates")

    assert technical.stance == "bullish"
    assert technical.strength == 3
    assert any("trend: Uptrend." in item for item in technical.evidence)
    assert not any("dxy" in item for item in technical.evidence)
    assert usd.stance == "bullish"
    assert usd.strength == 3
    assert len(usd.evidence) == 3


def test_aligned_consensus_preserves_bias() -> None:
    synthesis = analyze_snapshot(_payload())

    assert synthesis.consensus == "aligned"
    assert synthesis.bias == "buy_bias"
    assert synthesis.confidence == "medium"
    assert synthesis.conflicts == ()
    assert synthesis.strongest
    assert synthesis.weakest


def test_mixed_consensus_when_usd_opposes() -> None:
    payload = _payload()
    payload["evidence"] = [
        {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
        {"factor": "dxy", "stance": "bearish", "detail": "DXY firm."},
        {"factor": "us10y", "stance": "bearish", "detail": "Yields up."},
    ]

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "mixed"
    assert any("USD and rates leans bearish" in item for item in synthesis.conflicts)


def test_wait_bias_is_non_directional() -> None:
    payload = _payload(
        bias="wait",
        decision_reason="Event blackout.",
        evidence=[
            {"factor": "trend", "stance": "bearish", "detail": "Downtrend."},
            {"factor": "dxy", "stance": "bullish", "detail": "DXY weak."},
        ],
    )

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "non_directional"
    assert any("WAIT" in item for item in synthesis.conflicts)
    assert _bias_direction("wait") is None


def test_insufficient_when_only_one_directional_view() -> None:
    payload = _payload()
    payload["evidence"] = [
        {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
        {"factor": "dxy", "stance": "neutral", "detail": "Flat."},
        {"factor": "us10y", "stance": "unavailable", "detail": "missing"},
    ]

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "insufficient"
    assert synthesis.view("usd_rates").stance == "neutral"
    assert any(
        "us2y" in item for item in synthesis.view("usd_rates").caveats
    )


def test_events_and_news_are_context_only() -> None:
    synthesis = analyze_snapshot(_payload())

    events = synthesis.view("events_context")

    assert events.available is True
    assert events.stance == "neutral"
    assert events.strength == 2
    assert "Context only" in events.summary
    assert any("never change bias" in item for item in events.caveats)


def test_events_unavailable_when_all_sources_missing() -> None:
    payload = _payload(
        event_risk={"available": False, "warnings": []},
        news_context={"available": False, "items": [], "warnings": []},
        surprise_context={"available": False, "events": [], "warnings": []},
    )

    events = analyze_snapshot(payload).view("events_context")

    assert events.available is False
    assert events.stance == "unavailable"
    assert events.strength == 0


def test_risk_view_collects_quality_flags() -> None:
    payload = _payload(
        contradictions=["DXY moved with gold."],
        missing=["US2Y"],
        quality={"macro_complete": False, "warnings": ["news unavailable"]},
        weekly_context={"alignment": "opposes"},
    )
    payload["technical"]["data_quality"]["flags"] = ["partial history"]

    risk = analyze_snapshot(payload).view("risk_regime")

    assert risk.available is True
    assert risk.strength == 2
    assert any("partial history" in item for item in risk.evidence)
    assert any("Weekly context opposes" in item for item in risk.caveats)


def test_risk_is_max_strength_during_blackout() -> None:
    payload = _payload()
    payload["event_risk"]["blackout"] = True

    risk = analyze_snapshot(payload).view("risk_regime")

    assert risk.strength == 3


def test_risk_unavailable_without_technical() -> None:
    risk = analyze_snapshot(_payload(technical={})).view("risk_regime")

    assert risk.available is False
    assert risk.stance == "unavailable"


def test_mixed_evidence_is_neutral() -> None:
    payload = _payload(
        evidence=[
            {"factor": "trend", "stance": "bullish", "detail": "Up."},
            {"factor": "momentum", "stance": "bearish", "detail": "Down."},
        ]
    )

    technical = analyze_snapshot(payload).view("technical")

    assert technical.stance == "neutral"
    assert any("disagree" in item for item in technical.caveats)


def test_missing_evidence_is_unavailable() -> None:
    synthesis = analyze_snapshot(_payload(evidence=[]))

    assert synthesis.view("technical").available is False
    assert synthesis.view("usd_rates").available is False
    assert synthesis.consensus == "insufficient"


def test_what_would_change_falls_back_when_explanation_empty() -> None:
    synthesis = analyze_snapshot(_payload(explanation={}))

    assert synthesis.what_would_change == (
        "No explicit change triggers were listed in the snapshot.",
    )


def test_uncertainties_include_missing_and_unavailable_views() -> None:
    payload = _payload(
        missing=["US2Y"],
        evidence=[],
        weekly_context={"alignment": "unavailable"},
    )

    synthesis = analyze_snapshot(payload)

    assert "US2Y" in synthesis.uncertainties
    assert any("Technical is unavailable" in item for item in synthesis.uncertainties)
    assert any("Weekly context is unavailable" in item for item in synthesis.uncertainties)


def test_render_and_payload_are_serializable() -> None:
    synthesis = analyze_snapshot(_payload())

    text = render_synthesis(synthesis)
    data = synthesis_payload(synthesis)

    assert "Specialist synthesis: XAU/USD 1day" in text
    assert "Consensus: aligned" in text
    assert "Analysis only." in text
    assert data["consensus"] == "aligned"
    assert [view["name"] for view in data["views"]] == [
        "technical",
        "usd_rates",
        "events_context",
        "risk_regime",
    ]
    json.dumps(data, default=str)


def test_invalid_payload_raises() -> None:
    with pytest.raises(SynthesisError):
        analyze_snapshot({})
    with pytest.raises(SynthesisError):
        analyze_snapshot(_payload(bias="moon"))
    with pytest.raises(SynthesisError):
        analyze_snapshot(_payload(confidence="certain"))
