from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from jarvis_ext.data.price import PriceBar, PriceError, PriceSeries
from jarvis_ext.tools.technical import TechnicalAnalysisTool


def _series(count: int = 80) -> PriceSeries:
    start = datetime.now(timezone.utc).date() - timedelta(days=count - 1)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(days=index)).isoformat(),
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.0 + index,
            volume=1000.0 + index,
        )
        for index in range(count)
    )
    return PriceSeries(
        symbol="XAU/USD",
        interval="1day",
        source="fake",
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=bars,
    )


class _FakeProvider:
    name = "fake"

    def __init__(self, series: PriceSeries) -> None:
        self._series = series

    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        return self._series


class _FailingProvider:
    name = "fake"

    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        raise PriceError("provider unavailable")


def test_tool_returns_json_analysis() -> None:
    tool = TechnicalAnalysisTool(provider=_FakeProvider(_series()))
    result = tool.execute(action="analyze", symbol="GOLD", outputsize=80)

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["symbol"] == "XAU/USD"
    assert payload["action"] == "analyze"
    assert payload["data_quality"]["bar_count"] == 80
    assert payload["regime"] in {
        "bullish_trend",
        "bearish_trend",
        "sideways",
        "consolidation",
        "breakout",
        "breakdown",
        "high_volatility",
        "uncertain",
    }
    assert result.metadata["provider"] == "fake"
    assert result.metadata["bar_count"] == 80


def test_tool_uses_interval_profile() -> None:
    series = replace(_series(), interval="4h")
    tool = TechnicalAnalysisTool(provider=_FakeProvider(series))
    result = tool.execute(
        action="analyze",
        symbol="GOLD",
        interval="4h",
        outputsize=80,
    )

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["params"]["stale_after_bars"] == 20.0


def test_tool_rejects_unknown_action() -> None:
    tool = TechnicalAnalysisTool(provider=_FakeProvider(_series()))
    result = tool.execute(action="unknown", symbol="GOLD")
    assert result.success is False
    assert "action must be one of" in result.content


def test_tool_rejects_bad_outputsize() -> None:
    tool = TechnicalAnalysisTool(provider=_FakeProvider(_series()))
    result = tool.execute(action="analyze", symbol="GOLD", outputsize=0)
    assert result.success is False
    assert "outputsize" in result.content


def test_tool_reports_provider_failure() -> None:
    tool = TechnicalAnalysisTool(provider=_FailingProvider())
    result = tool.execute(action="analyze", symbol="GOLD")
    assert result.success is False
    assert "provider unavailable" in result.content


def test_tool_spec_is_finance_and_networked() -> None:
    spec = TechnicalAnalysisTool().spec
    assert spec.name == "technical_analysis"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities
    assert spec.parameters["properties"]["outputsize"]["maximum"] == 5000
