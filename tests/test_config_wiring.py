from __future__ import annotations

import tomllib
from pathlib import Path

from openjarvis.core.config import load_config
from openjarvis.core.registry import ToolRegistry

from jarvis_ext import __main__ as cli

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _ROOT / "config" / "jarvis.toml"
_BONSAI_CONFIG = _ROOT / "config" / "jarvis.bonsai.toml"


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


def test_bonsai_profile_switches_model_and_sampling(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    config = load_config(_BONSAI_CONFIG)

    assert config.engine.default == "llamacpp"
    assert config.engine.llamacpp.host == "http://127.0.0.1:8080"
    assert config.intelligence.preferred_engine == "llamacpp"
    assert config.intelligence.default_model == "bonsai"
    assert config.intelligence.temperature == 0.7
    assert config.intelligence.provider == "local"
    assert config.agent.tools == (
        "market_price,macro,economic_calendar,news,"
        "technical_analysis,gold_snapshot"
    )
    assert config.tools.enabled == (
        "market_price,macro,economic_calendar,news,"
        "technical_analysis,gold_snapshot"
    )


def test_bonsai_profile_only_differs_by_model_and_sampling() -> None:
    base = tomllib.loads(_CONFIG.read_text(encoding="utf-8"))
    bonsai = tomllib.loads(_BONSAI_CONFIG.read_text(encoding="utf-8"))

    assert bonsai["intelligence"]["default_model"] == "bonsai"
    assert bonsai["intelligence"]["temperature"] == 0.7
    bonsai["intelligence"]["default_model"] = base["intelligence"][
        "default_model"
    ]
    bonsai["intelligence"]["temperature"] = base["intelligence"]["temperature"]

    assert bonsai == base


def test_config_path_honors_environment_override(
    tmp_path: Path, monkeypatch
) -> None:
    override = tmp_path / "custom.toml"
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(override))

    assert cli._config_path() == override

    monkeypatch.delenv("JARVIS_CONFIG_PATH")
    assert cli._config_path() == _CONFIG


def test_config_path_expands_user(monkeypatch) -> None:
    monkeypatch.setenv("JARVIS_CONFIG_PATH", "~/jarvis.toml")

    assert cli._config_path() == Path("~/jarvis.toml").expanduser()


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
