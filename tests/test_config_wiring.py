from __future__ import annotations

from pathlib import Path

from openjarvis.core.config import load_config

import jarvis_ext  # noqa: F401
from openjarvis.core.registry import ToolRegistry

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _ROOT / "config" / "jarvis.toml"


def test_config_selects_llamacpp(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    config = load_config(_CONFIG)

    assert config.engine.default == "llamacpp"
    assert config.engine.llamacpp.host == "http://127.0.0.1:8080"
    assert config.intelligence.preferred_engine == "llamacpp"
    assert config.intelligence.default_model == "lfm3"
    assert config.intelligence.provider == "local"
    assert config.agent.tools == (
        "market_price,macro,economic_calendar,news,"
        "technical_analysis,gold_snapshot"
    )
    assert config.tools.enabled == (
        "market_price,macro,economic_calendar,news,"
        "technical_analysis,gold_snapshot"
    )


def test_market_price_tool_is_registered() -> None:
    assert ToolRegistry.contains("market_price")
    tool_cls = ToolRegistry.get("market_price")
    spec = tool_cls().spec
    assert spec.name == "market_price"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities


def test_macro_tool_is_registered() -> None:
    assert ToolRegistry.contains("macro")
    spec = ToolRegistry.get("macro")().spec
    assert spec.name == "macro"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities


def test_economic_calendar_tool_is_registered() -> None:
    assert ToolRegistry.contains("economic_calendar")
    spec = ToolRegistry.get("economic_calendar")().spec
    assert spec.name == "economic_calendar"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities


def test_news_tool_is_registered() -> None:
    assert ToolRegistry.contains("news")
    spec = ToolRegistry.get("news")().spec
    assert spec.name == "news"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities


def test_technical_analysis_tool_is_registered() -> None:
    assert ToolRegistry.contains("technical_analysis")
    spec = ToolRegistry.get("technical_analysis")().spec
    assert spec.name == "technical_analysis"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities


def test_gold_snapshot_tool_is_registered() -> None:
    assert ToolRegistry.contains("gold_snapshot")
    spec = ToolRegistry.get("gold_snapshot")().spec
    assert spec.name == "gold_snapshot"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities
