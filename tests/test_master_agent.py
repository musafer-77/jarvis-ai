from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from openjarvis.agents._stubs import AgentContext
from openjarvis.core.registry import AgentRegistry
from openjarvis.core.types import Conversation, Message, Role, ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from jarvis_ext import __main__ as cli
from jarvis_ext.agents.master import MasterAgent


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
            {"factor": "dxy", "stance": "bullish", "detail": "DXY weak."},
            {"factor": "us10y", "stance": "bullish", "detail": "Yields soft."},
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


class _FakeGoldTool(BaseTool):
    tool_id = "gold_snapshot"

    def __init__(
        self,
        payload: object | None = None,
        *,
        success: bool = True,
        raw_content: str | None = None,
    ) -> None:
        self._content = (
            raw_content
            if raw_content is not None
            else json.dumps(payload if payload is not None else _payload())
        )
        self._success = success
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
            content=self._content,
            success=self._success,
        )


class _FakeEngine:
    engine_id = "fake"
    is_cloud = False
    _publishes_events = True

    def __init__(
        self,
        content: str = "Bias: BUY BIAS\nConfidence: MEDIUM",
        *,
        error: Exception | None = None,
    ) -> None:
        self._content = content
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def generate(self, messages: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"messages": list(messages), **kwargs})
        if self._error is not None:
            raise self._error
        return {"content": self._content, "usage": {}}


def _agent(
    tool: _FakeGoldTool | None = None,
    engine: _FakeEngine | None = None,
) -> tuple[MasterAgent, _FakeGoldTool, _FakeEngine]:
    actual_tool = tool if tool is not None else _FakeGoldTool()
    actual_engine = engine if engine is not None else _FakeEngine()
    agent = MasterAgent(actual_engine, "fake", tools=[actual_tool])
    return agent, actual_tool, actual_engine


def test_master_agent_registered() -> None:
    assert AgentRegistry.contains("master")
    assert MasterAgent.agent_id == "master"
    assert MasterAgent.accepts_tools is True


def test_master_agent_prefetches_once_and_injects_synthesis() -> None:
    agent, tool, engine = _agent()

    result = agent.run("What does the panel say?")

    assert tool.calls == [
        {
            "action": "snapshot",
            "symbol": "XAU/USD",
            "interval": "1day",
            "outputsize": 250,
        }
    ]
    assert len(engine.calls) == 1
    assert engine.calls[0]["temperature"] == 0.2
    messages = engine.calls[0]["messages"]
    assert messages[0].role == Role.SYSTEM
    assert "Master Synthesis" in messages[0].text
    assert "do not make, change, or override" in messages[0].text
    assert "not a vote" in messages[0].text
    assert "<gold_snapshot>" in messages[-1].text
    assert "<specialist_synthesis>" in messages[-1].text
    assert '"consensus":"aligned"' in messages[-1].text
    assert "What does the panel say?" in messages[-1].text
    assert result.content == "Bias: BUY BIAS\nConfidence: MEDIUM"
    assert result.metadata["agent"] == "master"
    assert result.metadata["tool"] == "gold_snapshot"
    assert result.metadata["bias"] == "buy_bias"
    assert result.metadata["confidence"] == "medium"
    assert result.metadata["consensus"] == "aligned"
    assert result.metadata["error"] is False
    assert result.metadata["fallback"] is False


def test_master_agent_includes_context_messages() -> None:
    agent, _, engine = _agent()
    context = AgentContext(
        conversation=Conversation(
            messages=[
                Message(role=Role.SYSTEM, content="old system"),
                Message(role=Role.USER, content="prior question"),
                Message(role=Role.ASSISTANT, content="prior answer"),
            ]
        )
    )

    agent.run("follow up", context=context)

    messages = engine.calls[0]["messages"]
    assert [message.role for message in messages] == [
        Role.SYSTEM,
        Role.USER,
        Role.ASSISTANT,
        Role.USER,
    ]
    assert [message.text for message in messages[1:3]] == [
        "prior question",
        "prior answer",
    ]
    assert "old system" not in [message.text for message in messages]


def test_master_agent_invalid_synthesis_still_explains_snapshot() -> None:
    agent, _, engine = _agent(
        _FakeGoldTool(_payload(bias="moon"))
    )

    result = agent.run("What is the bias?")

    assert len(engine.calls) == 1
    assert "<specialist_synthesis>\nunavailable\n" in engine.calls[0]["messages"][-1].text
    assert result.metadata["bias"] == "moon"
    assert "consensus" not in result.metadata


def test_master_agent_empty_model_output_uses_synthesis_fallback() -> None:
    agent, _, _ = _agent(engine=_FakeEngine(""))

    result = agent.run("What is the bias?")

    assert "Specialist synthesis: XAU/USD" in result.content
    assert "Consensus: aligned" in result.content
    assert "Analysis only. No trade was executed." in result.content
    assert result.metadata["fallback"] is True


def test_master_agent_invalid_payload_uses_generic_fallback() -> None:
    agent, _, _ = _agent(
        tool=_FakeGoldTool(_payload(bias="moon")),
        engine=_FakeEngine(""),
    )

    result = agent.run("What is the bias?")

    assert "Specialist synthesis is unavailable" in result.content
    assert "Bias: moon" in result.content
    assert "Analysis only. No trade was executed." in result.content


def test_master_agent_model_failure_uses_synthesis_fallback() -> None:
    agent, _, _ = _agent(engine=_FakeEngine(error=RuntimeError("boom")))

    result = agent.run("What is the bias?")

    assert "explanation model failed" in result.content
    assert "Specialist synthesis: XAU/USD" in result.content
    assert result.metadata["error"] is True
    assert result.metadata["fallback"] is True
    assert result.metadata["consensus"] == "aligned"


def test_master_agent_tool_failure_skips_model() -> None:
    tool = _FakeGoldTool(
        payload={"error": "price provider timed out"},
        success=False,
    )
    agent, _, engine = _agent(tool)

    result = agent.run("What is the bias?")

    assert engine.calls == []
    assert "Gold Snapshot is unavailable" in result.content
    assert result.metadata["error"] is True
    assert result.metadata["bias"] is None


def test_cli_doctor_reports_master_agent(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class _FakeDoctorEngine:
        def list_models(self) -> list[str]:
            return ["lfm3"]

    config = SimpleNamespace(
        engine=SimpleNamespace(
            default="llamacpp",
            llamacpp=SimpleNamespace(host="http://127.0.0.1:8080"),
        ),
        intelligence=SimpleNamespace(default_model="lfm3"),
    )
    monkeypatch.setattr("openjarvis.core.config.load_config", lambda _: config)
    monkeypatch.setattr(
        "openjarvis.engine.get_engine",
        lambda *_: ("llamacpp", _FakeDoctorEngine()),
    )
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data.resolve_api_key",
        lambda: "test-key",
    )

    assert cli._cmd_doctor(SimpleNamespace()) == 0

    output = capsys.readouterr().out
    assert "agent.gold: registered" in output
    assert "agent.master: registered" in output


def test_cli_master_ask_enables_snapshot_tool(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: dict[str, Any] = {}

    class _FakeJarvis:
        def __init__(self, **kwargs: Any) -> None:
            calls["init"] = kwargs

        def ask(self, query: str, **kwargs: Any) -> str:
            calls["query"] = query
            calls["ask"] = kwargs
            return "master answer"

        def close(self) -> None:
            calls["closed"] = True

    monkeypatch.setattr("openjarvis.Jarvis", _FakeJarvis)

    code = cli._cmd_ask(
        SimpleNamespace(
            query="Explain the panel.",
            agent="master",
            tools=None,
            max_tokens=64,
        )
    )

    assert code == 0
    assert calls["ask"] == {
        "agent": "master",
        "tools": ["gold_snapshot"],
        "max_tokens": 64,
    }
    assert calls["closed"] is True
    assert capsys.readouterr().out.strip() == "master answer"


def _synthesize_args(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "symbol": "XAU/USD",
        "interval": "1day",
        "format": "text",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_cli_synthesize_renders_latest_saved_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = SimpleNamespace(id=7, payload_json=json.dumps(_payload()))

    class _FakeStore:
        def __init__(self, _path: Any) -> None:
            pass

        def latest(self, **kwargs: Any) -> Any:
            assert kwargs == {"symbol": "XAU/USD", "interval": "1day"}
            return record

    monkeypatch.setattr("jarvis_ext.history.SnapshotStore", _FakeStore)
    monkeypatch.setattr("jarvis_ext.history.default_history_path", lambda: "x")

    assert cli._cmd_synthesize(_synthesize_args()) == 0

    output = capsys.readouterr().out
    assert "Specialist synthesis: XAU/USD 1day" in output
    assert "Consensus: aligned" in output


def test_cli_synthesize_json_includes_snapshot_id(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = SimpleNamespace(id=7, payload_json=json.dumps(_payload()))

    class _FakeStore:
        def __init__(self, _path: Any) -> None:
            pass

        def latest(self, **kwargs: Any) -> Any:
            return record

    monkeypatch.setattr("jarvis_ext.history.SnapshotStore", _FakeStore)
    monkeypatch.setattr("jarvis_ext.history.default_history_path", lambda: "x")

    assert cli._cmd_synthesize(_synthesize_args(format="json")) == 0

    data = json.loads(capsys.readouterr().out)
    assert data["snapshot_id"] == 7
    assert data["consensus"] == "aligned"


def test_cli_synthesize_without_saved_snapshot_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class _FakeStore:
        def __init__(self, _path: Any) -> None:
            pass

        def latest(self, **kwargs: Any) -> Any:
            return None

    monkeypatch.setattr("jarvis_ext.history.SnapshotStore", _FakeStore)
    monkeypatch.setattr("jarvis_ext.history.default_history_path", lambda: "x")

    assert cli._cmd_synthesize(_synthesize_args()) == 1
    assert "no saved snapshot" in capsys.readouterr().err
