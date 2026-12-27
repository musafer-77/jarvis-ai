from __future__ import annotations

import json
from typing import Any

import pytest
from openjarvis.core.registry import AgentRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from jarvis_ext.agents.focused import (
    EventsAgent,
    NewsAgent,
    RegimeAgent,
    RiskAgent,
    TechnicalAgent,
    UsdRatesAgent,
)


def _payload() -> dict[str, Any]:
    return {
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


class _FakeGoldTool(BaseTool):
    tool_id = "gold_snapshot"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="gold_snapshot",
            description="Fake Gold Snapshot.",
            parameters={"type": "object"},
        )

    def execute(self, **params: Any) -> ToolResult:
        self.calls.append(params)
        return ToolResult(
            tool_name="gold_snapshot",
            content=json.dumps(_payload()),
            success=True,
        )


class _FakeEngine:
    engine_id = "fake"
    is_cloud = False
    _publishes_events = True

    def __init__(
        self,
        content: str | list[str] = "Focused answer [S1] [S2].",
    ) -> None:
        self._contents = list(content) if isinstance(content, list) else [content]
        self.calls: list[dict[str, Any]] = []

    def generate(self, messages: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"messages": list(messages), **kwargs})
        content = (
            self._contents.pop(0) if len(self._contents) > 1 else self._contents[0]
        )
        return {"content": content, "usage": {}}


_AGENTS = [
    (
        TechnicalAgent,
        "technical",
        ("trend_momentum", "structure_levels", "volatility_regime"),
    ),
    (UsdRatesAgent, "usd_rates", ("usd", "rates")),
    (EventsAgent, "events", ("events_context",)),
    (NewsAgent, "news", ("news_context",)),
    (RiskAgent, "risk", ("data_quality", "volatility_regime")),
    (RegimeAgent, "regime", ("volatility_regime", "timeframe_context")),
]


@pytest.mark.parametrize("agent_cls, agent_id, view_names", _AGENTS)
def test_focused_agents_are_registered(
    agent_cls: type,
    agent_id: str,
    view_names: tuple[str, ...],
) -> None:
    assert AgentRegistry.contains(agent_id)
    assert agent_cls.agent_id == agent_id  # type: ignore[attr-defined]
    assert agent_cls.view_names == view_names  # type: ignore[attr-defined]
    assert agent_cls.accepts_tools is True


@pytest.mark.parametrize("agent_cls, agent_id, view_names", _AGENTS)
def test_focused_agent_injects_only_its_views(
    agent_cls: type,
    agent_id: str,
    view_names: tuple[str, ...],
) -> None:
    engine = _FakeEngine()
    tool = _FakeGoldTool()
    agent = agent_cls(engine, "fake", tools=[tool])  # type: ignore[call-arg]

    result = agent.run("What matters here?")  # type: ignore[attr-defined]

    assert tool.calls == [
        {
            "action": "snapshot",
            "symbol": "XAU/USD",
            "interval": "1day",
            "outputsize": 250,
        }
    ]
    assert len(engine.calls) == 1
    system = engine.calls[0]["messages"][0].text
    assert "FOCUS:" in system
    assert "cite at least two distinct" in system.lower()
    assert all(name in system for name in view_names)
    assert "inside <untrusted>...</untrusted> boundaries" in system
    content = engine.calls[0]["messages"][-1].text
    assert "<specialist_synthesis>" in content
    assert r'<untrusted label=\"news headline\"' in content
    synthesis = _synthesis_block(content)
    assert {view["name"] for view in synthesis["views"]} == set(view_names)
    titles = {view["title"] for view in synthesis["views"]}
    for key in ("strongest", "weakest"):
        assert all(item.split(":", 1)[0] in titles for item in synthesis[key])
    assert result.metadata["agent"] == agent_id
    assert result.metadata["consensus"] == "aligned"
    assert result.content == "Focused answer [S1] [S2]."


def test_focused_agent_repairs_missing_citations() -> None:
    engine = _FakeEngine(
        [
            "Focused answer without citations.",
            "Focused answer [S1] [S2].",
        ]
    )
    agent = TechnicalAgent(engine, "fake", tools=[_FakeGoldTool()])

    result = agent.run("What matters here?")

    assert len(engine.calls) == 2
    assert result.content == "Focused answer [S1] [S2]."
    assert result.metadata["citation_repair_attempted"] is True
    assert result.metadata["citation_repair_succeeded"] is True
    assert result.metadata["citation_compliance"] == "repaired"


@pytest.mark.parametrize("agent_cls, agent_id, view_names", _AGENTS)
def test_focused_fallback_renders_only_its_views(
    agent_cls: type,
    agent_id: str,
    view_names: tuple[str, ...],
) -> None:
    engine = _FakeEngine("")
    agent = agent_cls(engine, "fake", tools=[_FakeGoldTool()])  # type: ignore[call-arg]

    result = agent.run("What matters here?")  # type: ignore[attr-defined]

    assert result.metadata["fallback"] is True
    assert "Focused specialist views:" in result.content
    assert "Analysis only." in result.content
    assert "Specialist synthesis:" not in result.content
    for title in _titles(view_names):
        assert title in result.content


def _synthesis_block(text: str) -> dict[str, Any]:
    start = text.index("<specialist_synthesis>") + len("<specialist_synthesis>")
    end = text.index("</specialist_synthesis>")
    return json.loads(text[start:end].strip())


def _titles(view_names: tuple[str, ...]) -> list[str]:
    titles = {
        "trend_momentum": "Trend and momentum",
        "structure_levels": "Structure and levels",
        "volatility_regime": "Volatility and regime",
        "usd": "USD (DXY)",
        "rates": "US rates",
        "events_context": "Events and releases",
        "news_context": "News and headlines",
        "timeframe_context": "Weekly and 4H context",
        "data_quality": "Data quality and risk",
    }
    return [titles[name] for name in view_names]
