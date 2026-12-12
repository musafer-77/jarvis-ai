from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from openjarvis.agents._stubs import AgentContext
from openjarvis.core.registry import AgentRegistry
from openjarvis.core.types import Conversation, Message, Role, ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from jarvis_ext import __main__ as cli
from jarvis_ext.agents.master import MasterAgent
from jarvis_ext.analogs import AnalogMatch, AnalogReport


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
    assert "<evidence_sources>" in messages[-1].text
    assert '"id":"S1"' in messages[-1].text
    assert "<historical_analogs>\nunavailable" in messages[-1].text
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


def test_master_agent_snapshot_json_uses_synthesis_fallback() -> None:
    agent, _, _ = _agent(engine=_FakeEngine(json.dumps(_payload())))

    result = agent.run("What is the bias?")

    assert "Specialist synthesis: XAU/USD" in result.content
    assert not result.content.lstrip().startswith("{")
    assert result.metadata["fallback"] is True
    assert result.metadata["invalid_output"] is True


def test_master_agent_unclosed_think_uses_synthesis_fallback() -> None:
    agent, _, _ = _agent(
        engine=_FakeEngine("<think>hidden reasoning without a close tag")
    )

    result = agent.run("What is the bias?")

    assert "<think" not in result.content
    assert "Specialist synthesis: XAU/USD" in result.content
    assert result.metadata["fallback"] is True
    assert result.metadata["invalid_output"] is True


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


def test_master_agent_explains_supplied_payload_without_tools() -> None:
    engine = _FakeEngine("Bias: BUY BIAS\nConsensus: aligned")
    agent = MasterAgent(engine, "fake", tools=[])

    result = agent.explain_payload(_payload(), "Explain saved snapshot 7.")

    assert len(engine.calls) == 1
    messages = engine.calls[0]["messages"]
    assert "<specialist_synthesis>" in messages[-1].text
    assert '"consensus":"aligned"' in messages[-1].text
    assert "Explain saved snapshot 7." in messages[-1].text
    assert result.content == "Bias: BUY BIAS\nConsensus: aligned"
    assert result.metadata["tool"] is None
    assert result.metadata["source"] == "saved_snapshot"
    assert result.metadata["bias"] == "buy_bias"
    assert result.metadata["confidence"] == "medium"
    assert result.metadata["consensus"] == "aligned"
    assert result.metadata["error"] is False
    assert result.metadata["fallback"] is False


def test_master_agent_explain_payload_injects_historical_analogs() -> None:
    report = AnalogReport(
        symbol="XAU/USD",
        interval="1day",
        horizon_days=1,
        criteria=(("bias", "buy_bias"),),
        matched_fields=("bias", "confidence", "regime", "event_risk_level"),
        relaxed_fields=(),
        matches=(
            AnalogMatch(
                snapshot_id=3,
                generated_at="2026-12-03T00:00:00Z",
                bias="buy_bias",
                confidence="medium",
                regime="trending",
                event_risk_level="low",
                baseline_date="2026-12-01",
                target_date="2026-12-02",
                return_pct=2.0,
                directional_correct=True,
            ),
        ),
        sample_size=1,
        directional_samples=1,
        hits=1,
        hit_rate=1.0,
        average_return_pct=2.0,
        median_return_pct=2.0,
        sufficient=False,
        min_samples=3,
        warnings=("Only 1 completed analog; sample is below the minimum of 3.",),
    )
    engine = _FakeEngine("Bias: BUY BIAS [S1]\nConfidence: MEDIUM [S2]")
    agent = MasterAgent(engine, "fake", tools=[])

    result = agent.explain_payload(_payload(), analogs=report)

    messages = engine.calls[0]["messages"]
    assert '"sample_size":1' in messages[-1].text
    assert '"snapshot_id":3' in messages[-1].text
    assert result.metadata["analogs"]["sample_size"] == 1
    assert result.metadata["analogs"]["sufficient"] is False
    assert result.metadata["citation_audit"]["ok"] is True
    assert result.metadata["citation_audit"]["cited"] == ("S1", "S2")


def test_master_agent_explain_payload_falls_back_when_model_fails() -> None:
    engine = _FakeEngine(error=RuntimeError("boom"))
    agent = MasterAgent(engine, "fake", tools=[])

    result = agent.explain_payload(_payload(), "Explain saved snapshot 7.")

    assert "explanation model failed" in result.content
    assert "Specialist synthesis: XAU/USD" in result.content
    assert result.metadata["source"] == "saved_snapshot"
    assert result.metadata["error"] is True
    assert result.metadata["fallback"] is True


def test_master_agent_explain_payload_rejects_non_object() -> None:
    agent = MasterAgent(_FakeEngine(), "fake", tools=[])

    with pytest.raises(ValueError, match="must be an object"):
        agent.explain_payload(["not", "an", "object"])  # type: ignore[arg-type]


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

def _explain_args(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "symbol": "XAU/USD",
        "interval": "1day",
        "question": "Explain the saved snapshot.",
        "save": False,
        "format": "text",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _install_explain_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    payload: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    content: str = "Bias: BUY BIAS\nConfidence: MEDIUM",
) -> dict[str, Any]:
    import hashlib

    body = payload if payload is not None else _payload()
    record = SimpleNamespace(
        id=7,
        payload_json=json.dumps(body),
        payload_sha256=hashlib.sha256(b"saved").hexdigest(),
        generated_at="2026-12-10T05:00:00Z",
    )
    calls: dict[str, Any] = {"record": record}

    class _FakeStore:
        def __init__(self, _path: Any) -> None:
            pass

        def latest(self, **kwargs: Any) -> Any:
            calls["latest"] = kwargs
            return calls.get("record")

        def list_outcomes(self, **kwargs: Any) -> Any:
            calls["outcomes"] = kwargs
            return calls.get("outcomes_value", ())

    class _FakeMaster:
        def __init__(self, engine: Any, model: str, tools: Any) -> None:
            calls["agent"] = {"engine": engine, "model": model, "tools": tools}

        def explain_payload(
            self,
            value: dict[str, Any],
            question: str,
            **kwargs: Any,
        ) -> Any:
            calls["payload"] = value
            calls["question"] = question
            calls["explain_kwargs"] = kwargs
            return SimpleNamespace(
                content=content,
                metadata=metadata
                if metadata is not None
                else {
                    "bias": "buy_bias",
                    "confidence": "medium",
                    "consensus": "aligned",
                    "fallback": False,
                    "error": False,
                },
            )

    config = SimpleNamespace(
        intelligence=SimpleNamespace(default_model="fake-model")
    )
    monkeypatch.setattr("jarvis_ext.history.SnapshotStore", _FakeStore)
    monkeypatch.setattr("jarvis_ext.history.default_history_path", lambda: "x")
    monkeypatch.setattr("openjarvis.core.config.load_config", lambda _: config)
    monkeypatch.setattr(
        "openjarvis.engine.get_engine",
        lambda *_: ("llamacpp", object()),
    )
    monkeypatch.setattr("jarvis_ext.agents.master.MasterAgent", _FakeMaster)
    return calls


def test_cli_explain_saves_cached_explanation(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    from jarvis_ext.explanations import load_explanation

    monkeypatch.setenv(
        "JARVIS_MASTER_EXPLANATION_PATH",
        str(tmp_path / "master_explanation.json"),
    )
    calls = _install_explain_fakes(monkeypatch)

    assert cli._cmd_explain(_explain_args(save=True)) == 0

    captured = capsys.readouterr()
    assert captured.out.strip() == "Bias: BUY BIAS\nConfidence: MEDIUM"
    assert "saved explanation for #7" in captured.err
    assert calls["question"] == "Explain the saved snapshot."
    assert calls["agent"]["model"] == "fake-model"
    assert calls["explain_kwargs"]["analogs"].sample_size == 0
    cached = load_explanation()
    assert cached is not None
    assert cached.snapshot_id == 7
    assert cached.bias == "buy_bias"
    assert cached.confidence == "medium"
    assert cached.consensus == "aligned"
    assert cached.model == "fake-model"
    assert cached.generated_at == "2026-12-10T05:00:00Z"
    assert cached.fallback is False
    assert cached.error is False


def test_cli_explain_json_reports_cache_state(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "JARVIS_MASTER_EXPLANATION_PATH",
        str(tmp_path / "master_explanation.json"),
    )
    _install_explain_fakes(monkeypatch)

    assert cli._cmd_explain(_explain_args(format="json")) == 0

    data = json.loads(capsys.readouterr().out)
    assert data["snapshot_id"] == 7
    assert data["bias"] == "buy_bias"
    assert data["confidence"] == "medium"
    assert data["consensus"] == "aligned"
    assert data["saved_path"] is None
    assert data["analogs"]["sample_size"] == 0
    assert data["sources"]


def test_cli_explain_without_saved_snapshot_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls = _install_explain_fakes(monkeypatch)
    calls["record"] = None

    assert cli._cmd_explain(_explain_args()) == 1
    assert "no saved snapshot" in capsys.readouterr().err


def test_cli_explain_without_engine_fails(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_explain_fakes(monkeypatch)
    monkeypatch.setattr("openjarvis.engine.get_engine", lambda *_: None)

    assert cli._cmd_explain(_explain_args()) == 1
    assert "engine is unavailable" in capsys.readouterr().err


def test_cli_explain_fallback_returns_error_but_saves(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    from jarvis_ext.explanations import load_explanation

    monkeypatch.setenv(
        "JARVIS_MASTER_EXPLANATION_PATH",
        str(tmp_path / "master_explanation.json"),
    )
    _install_explain_fakes(
        monkeypatch,
        content="Bias: BUY BIAS\nmodel failed",
        metadata={
            "bias": "buy_bias",
            "confidence": "medium",
            "consensus": "aligned",
            "fallback": True,
            "error": True,
        },
    )

    assert cli._cmd_explain(_explain_args(save=True)) == 1
    assert "saved explanation" in capsys.readouterr().err
    cached = load_explanation()
    assert cached is not None
    assert cached.fallback is True
    assert cached.error is True
