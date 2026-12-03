from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

import jarvis_ext  # noqa: F401
from openjarvis.core.registry import ToolRegistry

from jarvis_ext.__main__ import main
from jarvis_ext.data.calendar import CalendarError, CalendarEvent
from jarvis_ext.data.price import PriceBar, PriceError, PriceQuote, PriceSeries
from jarvis_ext.tools.gold_snapshot import GoldSnapshotTool

BULL_CLOSES = [100.0 + index * 0.4 + 5.0 * math.sin(index / 10.0) for index in range(260)]


def _series() -> PriceSeries:
    start = datetime.now(timezone.utc).date() - timedelta(days=len(BULL_CLOSES) - 1)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(days=index)).isoformat(),
            open=close,
            high=close + 1.0,
            low=close - 1.0,
            close=close,
            volume=1000.0,
        )
        for index, close in enumerate(BULL_CLOSES)
    )
    return PriceSeries(
        symbol="XAU/USD",
        interval="1day",
        source="fake_price",
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=bars,
    )


def _quote(key: str, price: float, change: float, pct: float | None = None) -> PriceQuote:
    return PriceQuote(
        symbol=key,
        price=price,
        source="fake_macro",
        fetched_at="2026-12-03T00:00:00+00:00",
        change=change,
        percent_change=pct,
        extra={
            "as_of": "2026-12-02",
            "instrument": key,
            "unit": "percent" if key.startswith("US") else "index",
        },
    )


class _FakePriceProvider:
    name = "fake_price"

    def __init__(self, series: PriceSeries | None = None, error: bool = False) -> None:
        self._series = series or _series()
        self._error = error
        self.closed = False

    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        if self._error:
            raise PriceError("price provider unavailable")
        return self._series

    def close(self) -> None:
        self.closed = True


class _FakeMacroProvider:
    name = "fake_macro"

    def __init__(self, *, fail: set[str] | None = None) -> None:
        self._fail = fail or set()
        self.closed = False

    def quote(self, key: str) -> PriceQuote:
        if key in self._fail:
            raise PriceError(f"{key} unavailable")
        if key == "DXY":
            return _quote("DXY", 105.0, -0.5, -0.5)
        if key == "US2Y":
            return _quote("US2Y", 4.8, -0.03)
        if key == "US10Y":
            return _quote("US10Y", 5.0, -0.05)
        raise ValueError(f"unknown macro key {key}")

    def close(self) -> None:
        self.closed = True


class _FakeCalendarProvider:
    name = "fake_calendar"

    def __init__(
        self,
        *,
        events: tuple[CalendarEvent, ...] = (),
        error: bool = False,
    ) -> None:
        self._events = events
        self._error = error
        self.closed = False

    def events(self, **kwargs) -> tuple[CalendarEvent, ...]:
        if self._error:
            raise CalendarError("calendar unavailable")
        return self._events

    def health(self) -> bool:
        return not self._error

    def close(self) -> None:
        self.closed = True


def _tool(
    *,
    price_error: bool = False,
    macro_fail: set[str] | None = None,
    calendar: _FakeCalendarProvider | None = None,
) -> GoldSnapshotTool:
    return GoldSnapshotTool(
        price_provider=_FakePriceProvider(error=price_error),
        macro_provider=_FakeMacroProvider(fail=macro_fail),
        calendar_provider=calendar or _FakeCalendarProvider(),
    )


def test_tool_builds_snapshot_and_returns_json() -> None:
    tool = _tool()
    snapshot = tool.build(symbol="GOLD")
    result = tool.execute(action="snapshot", symbol="GOLD", outputsize=260)

    assert snapshot.bias == "buy_bias"
    assert snapshot.technical.symbol == "XAU/USD"
    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["action"] == "snapshot"
    assert result.metadata["provider"] == "fake_price"
    assert "fake_macro" in result.metadata["sources"]
    assert result.metadata["missing"] == ()


def test_tool_degrades_cleanly_when_macro_quote_fails() -> None:
    tool = _tool(macro_fail={"DXY"})
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "wait"
    assert "DXY" in payload["missing"]
    assert any("DXY unavailable" in item for item in payload["quality"]["warnings"])


def test_tool_reports_gold_provider_failure() -> None:
    tool = _tool(price_error=True)
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is False
    assert "price provider unavailable" in json.loads(result.content)["error"]


def test_tool_rejects_non_daily_interval() -> None:
    tool = _tool()
    result = tool.execute(action="snapshot", symbol="GOLD", interval="1h")

    assert result.success is False
    assert "daily" in json.loads(result.content)["error"]


def test_tool_rejects_unknown_action() -> None:
    tool = _tool()
    result = tool.execute(action="unknown", symbol="GOLD")

    assert result.success is False
    assert "action must be one of" in json.loads(result.content)["error"]


def test_tool_rejects_non_gold_symbol() -> None:
    tool = _tool()
    result = tool.execute(action="snapshot", symbol="XAG/USD")

    assert result.success is False
    assert "XAU/USD only" in json.loads(result.content)["error"]


def test_tool_requires_250_bars() -> None:
    tool = _tool()
    result = tool.execute(action="snapshot", symbol="GOLD", outputsize=100)

    assert result.success is False
    assert "250 daily bars" in json.loads(result.content)["error"]


def test_tool_spec_is_finance_and_registered() -> None:
    assert ToolRegistry.contains("gold_snapshot")
    spec = ToolRegistry.get("gold_snapshot")().spec
    assert spec.name == "gold_snapshot"
    assert spec.category == "finance"
    assert "network:fetch" in spec.required_capabilities
    assert spec.parameters["properties"]["outputsize"]["default"] == 250


def test_tool_waits_when_calendar_is_unavailable() -> None:
    tool = _tool(calendar=_FakeCalendarProvider(error=True))
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "wait"
    assert "ECONOMIC_CALENDAR" in payload["missing"]
    assert result.metadata["calendar_available"] is False


def test_tool_waits_during_event_blackout() -> None:
    now = datetime.now(timezone.utc)
    event = CalendarEvent(
        event_id="blackout",
        title="US CPI",
        currency="USD",
        impact="high",
        scheduled_at=(now + timedelta(minutes=10)).isoformat(timespec="seconds"),
        source="fake_calendar",
    )
    tool = _tool(calendar=_FakeCalendarProvider(events=(event,)))
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "wait"
    assert payload["event_risk"]["blackout"] is True
    assert result.metadata["event_risk"] == "imminent"


def test_snapshot_cli_json(monkeypatch, capsys) -> None:
    price = _FakePriceProvider()
    macro = _FakeMacroProvider()
    calendar = _FakeCalendarProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.get_price_provider", lambda: price
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: macro
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_calendar_provider", lambda: calendar
    )

    code = main(["snapshot", "GOLD", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["bias"] == "buy_bias"
    assert payload["technical"]["symbol"] == "XAU/USD"
    assert price.closed is True
    assert macro.closed is True
    assert calendar.closed is True


def test_snapshot_cli_text(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        "jarvis_ext.data.get_price_provider", lambda: _FakePriceProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: _FakeMacroProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_calendar_provider", lambda: _FakeCalendarProvider()
    )

    code = main(["snapshot", "GOLD"])

    assert code == 0
    output = capsys.readouterr().out
    assert "Gold Snapshot - XAU/USD (1day)" in output
    assert "Bias: BUY BIAS" in output
    assert "Supporting evidence" in output
