from __future__ import annotations

from types import SimpleNamespace

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.routing import route_query


def test_routes_technical_phrases() -> None:
    decision = route_query("What is the trend?")

    assert decision.agent == "technical"
    assert decision.matched_phrase == "trend"


def test_routes_usd_and_rate_phrases() -> None:
    assert route_query("Is DXY strong?").agent == "usd_rates"
    assert route_query("Where are yields going?").agent == "usd_rates"
    assert route_query("Show the 10Y-2Y spread").agent == "usd_rates"


def test_routes_event_phrases() -> None:
    assert route_query("Any CPI today?").agent == "events"
    assert route_query("What is on the calendar?").agent == "events"


def test_routes_news_phrases() -> None:
    assert route_query("Summarize the news").agent == "news"
    assert route_query("Any gold headlines?").agent == "news"


def test_routes_regime_and_timeframe_phrases() -> None:
    assert route_query("What is the weekly trend?").agent == "regime"
    assert route_query("Describe the market regime").agent == "regime"
    assert route_query("Check 4H alignment").agent == "regime"
    assert route_query("Is volatility regime extreme?").agent == "regime"


def test_routes_risk_phrases() -> None:
    decision = route_query("Any data quality issues?")

    assert decision.agent == "risk"
    assert decision.matched_phrase == "data quality"


def test_longest_phrase_wins() -> None:
    decision = route_query("What does the yield curve say?")

    assert decision.agent == "usd_rates"
    assert decision.matched_phrase == "yield curve"


def test_ambiguity_falls_back_to_master() -> None:
    decision = route_query("trend rates")

    assert decision.agent == "master"
    assert decision.matched_phrase is None
    assert decision.rivals == ("technical", "usd_rates")


def test_empty_and_unmatched_queries_use_master() -> None:
    empty = route_query("   ")
    unmatched = route_query("hello there")

    assert empty.agent == "master"
    assert empty.matched_phrase is None
    assert unmatched.agent == "master"
    assert unmatched.matched_phrase is None


def test_phrase_matching_respects_word_boundaries() -> None:
    assert route_query("pretrend noise").agent == "master"
    assert route_query("dxyx").agent == "master"
    assert route_query("TREND").agent == "technical"


def test_master_phrases_route_to_master() -> None:
    decision = route_query("Give me the big picture")

    assert decision.agent == "master"
    assert decision.matched_phrase == "big picture"


def test_route_cli_text_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["route", "Any news?"]) == 0
    assert "agent: news" in capsys.readouterr().out

    assert cli.main(["route", "Any news?", "--format", "json"]) == 0
    output = capsys.readouterr().out
    assert '"agent": "news"' in output
    assert '"matched_phrase": "news"' in output


def test_ask_auto_uses_route_and_snapshot_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import openjarvis

    calls: list[dict[str, object]] = []

    class _FakeJarvis:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs

        def ask(self, query: str, **kwargs: object) -> str:
            calls.append({"query": query, **kwargs})
            return "answer"

        def close(self) -> None:
            return None

    monkeypatch.setattr(openjarvis, "Jarvis", _FakeJarvis)
    args = SimpleNamespace(
        query="What is the trend?",
        agent="auto",
        tools=None,
        max_tokens=256,
    )

    assert cli._cmd_ask(args) == 0
    assert calls == [
        {
            "query": "What is the trend?",
            "agent": "technical",
            "tools": ["gold_snapshot"],
            "max_tokens": 256,
        }
    ]


def test_ask_explicit_agent_wins_over_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import openjarvis

    calls: list[dict[str, object]] = []

    class _FakeJarvis:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs

        def ask(self, query: str, **kwargs: object) -> str:
            calls.append({"query": query, **kwargs})
            return "answer"

        def close(self) -> None:
            return None

    monkeypatch.setattr(openjarvis, "Jarvis", _FakeJarvis)
    args = SimpleNamespace(
        query="What is the trend?",
        agent="events",
        tools=None,
        max_tokens=128,
    )

    assert cli._cmd_ask(args) == 0
    assert calls[0]["agent"] == "events"
    assert calls[0]["tools"] == ["gold_snapshot"]
