from __future__ import annotations

import json
from typing import Any

import pytest

from jarvis_ext.specialists import (
    SPECIALIST_NAMES,
    CONSENSUS_LABELS,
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
            "categories": ["gold"],
            "summary": "1 relevant headline in the last 24h.",
            "warnings": [],
            "category_coverage": [
                {
                    "category": "gold",
                    "headline_count": 1,
                    "sources": ["Test", "Other Feed"],
                    "multi_source": True,
                    "official_source": False,
                }
            ],
        },
        "surprise_context": {"available": True, "events": [], "warnings": []},
        "weekly_context": {
            "available": True,
            "alignment": "confirms",
            "note": "Weekly trend matches the daily setup.",
        },
        "four_hour_context": {
            "available": True,
            "alignment": "confirms",
            "note": "4H trend and momentum match the daily setup.",
        },
        "quality": {"macro_complete": True, "warnings": []},
        "explanation": {
            "could_change": ["DXY strength returns."],
            "watch_next": ["US CPI tomorrow."],
        },
        "disclaimer": "Analysis only.",
    }
    payload.update(overrides)
    return payload


def test_specialist_names_are_stable_and_ordered() -> None:
    assert SPECIALIST_NAMES == (
        "trend_momentum",
        "structure_levels",
        "volatility_regime",
        "usd",
        "rates",
        "events_context",
        "news_context",
        "timeframe_context",
        "data_quality",
    )
    assert CONSENSUS_LABELS["non_directional"] == "non-directional"


def test_groups_evidence_into_nine_views() -> None:
    synthesis = analyze_snapshot(_payload())

    trend = synthesis.view("trend_momentum")
    structure = synthesis.view("structure_levels")
    volatility = synthesis.view("volatility_regime")
    usd = synthesis.view("usd")
    rates = synthesis.view("rates")

    assert trend.stance == "bullish"
    assert trend.strength == 2
    assert any("trend: Uptrend." in item for item in trend.evidence)
    assert not any("dxy" in item for item in trend.evidence)
    assert structure.stance == "bullish"
    assert any("breakout: No breakout." in item for item in structure.evidence)
    assert volatility.available is True
    assert volatility.stance == "neutral"
    assert usd.stance == "bullish"
    assert usd.strength == 1
    assert len(usd.evidence) == 1
    assert rates.stance == "bullish"
    assert rates.strength == 2


def test_aligned_consensus_preserves_bias() -> None:
    synthesis = analyze_snapshot(_payload())

    assert synthesis.consensus == "aligned"
    assert synthesis.bias == "buy_bias"
    assert synthesis.confidence == "medium"
    assert synthesis.conflicts == ()
    assert synthesis.strongest
    assert synthesis.weakest


def test_mixed_consensus_when_macro_opposes() -> None:
    payload = _payload()
    payload["evidence"] = [
        {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
        {"factor": "momentum", "stance": "bullish", "detail": "RSI firm."},
        {"factor": "dxy", "stance": "bearish", "detail": "DXY firm."},
        {"factor": "us10y", "stance": "bearish", "detail": "Yields up."},
    ]

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "mixed"
    assert any(
        "Macro (USD and rates) family leans bearish" in item
        for item in synthesis.conflicts
    )


def test_family_conflict_is_not_directional() -> None:
    payload = _payload()
    payload["evidence"] = [
        {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
        {"factor": "momentum", "stance": "bullish", "detail": "RSI firm."},
        {"factor": "structure", "stance": "bearish", "detail": "Lower high."},
        {"factor": "dxy", "stance": "bullish", "detail": "DXY weak."},
        {"factor": "us10y", "stance": "bullish", "detail": "Yields soft."},
        {"factor": "us2y", "stance": "bullish", "detail": "Yields soft."},
    ]

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "insufficient"
    assert any(
        "Technical evidence is internally mixed" in item
        for item in synthesis.conflicts
    )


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


def test_insufficient_when_only_one_directional_family() -> None:
    payload = _payload()
    payload["evidence"] = [
        {"factor": "trend", "stance": "bullish", "detail": "Uptrend."},
        {"factor": "momentum", "stance": "bullish", "detail": "RSI firm."},
        {"factor": "structure", "stance": "neutral", "detail": "Range."},
        {"factor": "dxy", "stance": "neutral", "detail": "Flat."},
        {"factor": "us10y", "stance": "unavailable", "detail": "missing"},
    ]

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "insufficient"
    assert synthesis.view("usd").stance == "neutral"
    assert any("us2y" in item for item in synthesis.view("rates").caveats)
    assert "Macro (USD and rates) is unavailable" in synthesis.consensus_reason


def test_events_are_context_only() -> None:
    synthesis = analyze_snapshot(_payload())

    events = synthesis.view("events_context")

    assert events.available is True
    assert events.title == "Events and releases"
    assert events.stance == "neutral"
    assert events.strength == 2
    assert "Context only" in events.summary
    assert any("never change bias" in item for item in events.caveats)
    assert "headline" not in events.summary.lower()
    assert all("headline" not in item.lower() for item in events.evidence)


def test_news_view_reports_counts_and_coverage() -> None:
    news = analyze_snapshot(_payload()).view("news_context")

    assert news.available is True
    assert news.stance == "neutral"
    assert news.strength == 2
    assert "1 headline(s)" in news.summary
    assert "1 multi-source category(ies)" in news.summary
    assert "1 headline(s) in categories: gold." in news.evidence[1]
    assert "Category coverage: 1 category(ies)" in news.evidence[2]
    assert any("never change bias" in item for item in news.caveats)


def test_news_unavailable_without_context() -> None:
    payload = _payload(
        news_context={
            "available": False,
            "items": [],
            "categories": [],
            "warnings": [],
        }
    )

    news = analyze_snapshot(payload).view("news_context")

    assert news.available is False
    assert news.stance == "unavailable"
    assert news.strength == 0


def test_news_unavailable_surfaces_reason_warnings() -> None:
    payload = _payload(
        news_context={
            "available": False,
            "items": [],
            "summary": "News context unavailable.",
            "warnings": ["News provider timed out."],
        }
    )

    news = analyze_snapshot(payload).view("news_context")

    assert news.available is False
    assert news.evidence == (
        "News context unavailable.",
        "Warnings: News provider timed out.",
    )


def test_news_available_without_items_is_context_only() -> None:
    payload = _payload(
        news_context={
            "available": True,
            "items": [],
            "categories": [],
            "summary": "0 relevant headlines in the last 24h.",
            "warnings": [],
            "category_coverage": [],
        }
    )

    news = analyze_snapshot(payload).view("news_context")

    assert news.available is True
    assert news.stance == "neutral"
    assert news.strength == 1
    assert "0 headline(s)" in news.summary
    assert "0 relevant headlines in the last 24h." in news.evidence


def test_news_view_reports_warnings() -> None:
    payload = _payload(
        news_context={
            "available": True,
            "items": [{"title": "Gold steady"}],
            "categories": ["gold"],
            "summary": "1 relevant headline.",
            "warnings": [
                "Feed returned partial results.",
                "Feed returned partial results.",
            ],
            "category_coverage": [],
        }
    )

    news = analyze_snapshot(payload).view("news_context")

    assert "Warnings: Feed returned partial results." in news.evidence


def test_timeframe_view_reports_alignments_and_notes() -> None:
    timeframe = analyze_snapshot(_payload()).view("timeframe_context")

    assert timeframe.available is True
    assert timeframe.stance == "neutral"
    assert timeframe.strength == 1
    assert "Weekly confirms; 4H confirms" in timeframe.summary
    assert any("Weekly context confirms" in item for item in timeframe.evidence)
    assert any("4H context confirms" in item for item in timeframe.evidence)
    assert any("does not recompute" in item for item in timeframe.caveats)


def test_timeframe_view_highlights_opposition() -> None:
    payload = _payload(
        four_hour_context={
            "available": True,
            "alignment": "opposes",
            "note": "4H momentum is bearish against the daily setup.",
        }
    )

    timeframe = analyze_snapshot(payload).view("timeframe_context")

    assert timeframe.available is True
    assert timeframe.strength == 2
    assert "includes opposition" in timeframe.summary
    assert any(
        item == "4H context opposes: 4H momentum is bearish against the daily setup."
        for item in timeframe.evidence
    )


def test_timeframe_view_reports_unavailable_note() -> None:
    payload = _payload(
        weekly_context={
            "available": False,
            "alignment": "unavailable",
            "note": "Weekly bars unavailable.",
        },
        four_hour_context={},
    )

    timeframe = analyze_snapshot(payload).view("timeframe_context")

    assert timeframe.available is False
    assert timeframe.stance == "unavailable"
    assert timeframe.evidence == (
        "Weekly context is unavailable: Weekly bars unavailable.",
        "4H context is not provided.",
    )


def test_timeframe_view_unavailable_without_contexts() -> None:
    payload = _payload(weekly_context={}, four_hour_context={})

    timeframe = analyze_snapshot(payload).view("timeframe_context")

    assert timeframe.available is False
    assert timeframe.stance == "unavailable"
    assert timeframe.strength == 0


def test_context_views_do_not_change_consensus() -> None:
    payload = _payload(
        four_hour_context={
            "available": True,
            "alignment": "opposes",
            "note": "4H momentum is bearish against the daily setup.",
        }
    )

    synthesis = analyze_snapshot(payload)

    assert synthesis.consensus == "aligned"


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


def test_events_reach_max_strength_during_blackout() -> None:
    payload = _payload()
    payload["event_risk"]["blackout"] = True

    events = analyze_snapshot(payload).view("events_context")

    assert events.strength == 3


def test_volatility_view_reports_regime_details() -> None:
    payload = _payload()
    payload["technical"]["indicators"] = {"atr_pct": 1.25, "adx": 31.4}

    volatility = analyze_snapshot(payload).view("volatility_regime")

    assert volatility.available is True
    assert volatility.stance == "neutral"
    assert volatility.strength == 2
    assert any("ATR is 1.25%" in item for item in volatility.evidence)
    assert any("ADX is 31.4" in item for item in volatility.evidence)


def test_volatility_is_max_strength_when_extreme() -> None:
    payload = _payload()
    payload["technical"]["volatility"] = "extreme"

    volatility = analyze_snapshot(payload).view("volatility_regime")

    assert volatility.strength == 3


def test_structure_view_reports_price_levels() -> None:
    payload = _payload()
    payload["technical"]["close"] = 2000.0
    payload["technical"]["indicators"] = {
        "support": 1950.0,
        "resistance": 2050.0,
        "bb_percent_b": 0.7,
    }

    structure = analyze_snapshot(payload).view("structure_levels")

    assert any("above support 1950" in item for item in structure.evidence)
    assert any("below resistance 2050" in item for item in structure.evidence)
    assert any("percent-B is 0.70" in item for item in structure.evidence)


def test_rates_view_reports_yield_spread() -> None:
    payload = _payload()
    payload["evidence"] = []
    payload["macro"] = [
        {"key": "US10Y", "price": 4.5},
        {"key": "US2Y", "price": 4.8},
    ]

    rates = analyze_snapshot(payload).view("rates")

    assert rates.available is True
    assert rates.stance == "neutral"
    assert any(
        "10Y-2Y spread is -0.30 percentage points (inverted)" in item
        for item in rates.evidence
    )


def test_data_quality_collects_flags() -> None:
    payload = _payload(
        contradictions=["DXY moved with gold."],
        missing=["US2Y"],
        quality={"macro_complete": False, "warnings": ["news unavailable"]},
        weekly_context={"alignment": "opposes"},
    )
    payload["technical"]["data_quality"]["flags"] = ["partial history"]

    quality = analyze_snapshot(payload).view("data_quality")

    assert quality.available is True
    assert quality.strength == 3
    assert any("partial history" in item for item in quality.evidence)
    assert any("Weekly context opposes" in item for item in quality.caveats)


def test_data_quality_is_max_strength_when_stale() -> None:
    payload = _payload()
    payload["technical"]["data_quality"]["stale"] = True

    quality = analyze_snapshot(payload).view("data_quality")

    assert quality.strength == 3


def test_data_quality_unavailable_without_technical() -> None:
    payload = _payload(technical={}, quality={}, weekly_context={})
    payload["four_hour_context"] = {}

    quality = analyze_snapshot(payload).view("data_quality")

    assert quality.available is False
    assert quality.stance == "unavailable"


def test_mixed_evidence_is_neutral() -> None:
    payload = _payload(
        evidence=[
            {"factor": "trend", "stance": "bullish", "detail": "Up."},
            {"factor": "momentum", "stance": "bearish", "detail": "Down."},
        ]
    )

    trend = analyze_snapshot(payload).view("trend_momentum")

    assert trend.stance == "neutral"
    assert any("disagree" in item for item in trend.caveats)


def test_missing_evidence_is_unavailable() -> None:
    synthesis = analyze_snapshot(_payload(evidence=[]))

    assert synthesis.view("trend_momentum").available is False
    assert synthesis.view("usd").available is False
    assert synthesis.consensus == "insufficient"


def test_strongest_and_weakest_do_not_repeat_families() -> None:
    synthesis = analyze_snapshot(_payload())

    strongest_families = {
        view.split(":", 1)[0] for view in synthesis.strongest
    }
    weakest_families = {
        view.split(":", 1)[0] for view in synthesis.weakest
    }

    assert len(strongest_families) == len(synthesis.strongest)
    assert len(weakest_families) == len(synthesis.weakest)
    assert strongest_families.isdisjoint(weakest_families)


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
    assert any(
        "Trend and momentum is unavailable" in item
        for item in synthesis.uncertainties
    )
    assert any(
        "Weekly context is unavailable" in item for item in synthesis.uncertainties
    )


def test_render_and_payload_are_serializable() -> None:
    synthesis = analyze_snapshot(_payload())

    text = render_synthesis(synthesis)
    data = synthesis_payload(synthesis)

    assert "Specialist synthesis: XAU/USD 1day" in text
    assert "Consensus: aligned" in text
    assert "Analysis only." in text
    assert data["consensus"] == "aligned"
    assert [view["name"] for view in data["views"]] == list(SPECIALIST_NAMES)
    json.dumps(data, default=str)


def test_invalid_payload_raises() -> None:
    with pytest.raises(SynthesisError):
        analyze_snapshot({})
    with pytest.raises(SynthesisError):
        analyze_snapshot(_payload(bias="moon"))
    with pytest.raises(SynthesisError):
        analyze_snapshot(_payload(confidence="certain"))
