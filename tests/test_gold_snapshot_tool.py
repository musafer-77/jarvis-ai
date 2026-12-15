from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

import jarvis_ext  # noqa: F401
from openjarvis.core.registry import ToolRegistry

from jarvis_ext.__main__ import main
from jarvis_ext.data.calendar import CalendarError, CalendarEvent
from jarvis_ext.data.news import NewsError, NewsItem, NewsResult
from jarvis_ext.data.price import PriceBar, PriceError, PriceQuote, PriceSeries
from jarvis_ext.data.releases import (
    ReleaseError,
    ReleaseEvent,
    ReleaseResult,
)
from jarvis_ext.snapshot import NewsContextParameters
from jarvis_ext.tools.gold_snapshot import GoldSnapshotTool

BULL_CLOSES = [100.0 + index * 0.4 + 5.0 * math.sin(index / 10.0) for index in range(260)]


def _series(interval: str = "1day") -> PriceSeries:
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
        interval=interval,
        source="fake_price",
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=bars,
    )


def _intraday_series() -> PriceSeries:
    now = datetime.now(timezone.utc)
    end = now.replace(second=0, microsecond=0)
    end -= timedelta(minutes=end.minute % 15)
    start = end - timedelta(minutes=15 * 499)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(minutes=15 * index)).isoformat(),
            open=100.0 + index * 0.01,
            high=101.0 + index * 0.01,
            low=99.0 + index * 0.01,
            close=100.0 + index * 0.01,
            volume=1000.0,
        )
        for index in range(500)
    )
    return PriceSeries(
        symbol="XAU/USD",
        interval="15min",
        source="fake_price",
        fetched_at=now.isoformat(timespec="seconds"),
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

    def __init__(
        self,
        series: PriceSeries | None = None,
        error: bool = False,
        fail_intervals: set[str] | None = None,
        intraday: PriceSeries | None = None,
    ) -> None:
        self._series = series or _series()
        self._intraday = intraday or _intraday_series()
        self._error = error
        self._fail_intervals = fail_intervals or set()
        self.closed = False
        self.calls: list[tuple[str, str, int]] = []

    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        self.calls.append((symbol, interval, outputsize))
        if self._error:
            raise PriceError("price provider unavailable")
        if interval in self._fail_intervals:
            raise PriceError(f"{interval} unavailable")
        if interval == "15min":
            return self._intraday
        if interval == self._series.interval:
            return self._series
        return _series(interval)

    def close(self) -> None:
        self.closed = True


class _TimeoutPriceProvider(_FakePriceProvider):
    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        raise PriceError("price provider timed out")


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


class _TimeoutMacroProvider(_FakeMacroProvider):
    def quote(self, key: str) -> PriceQuote:
        raise PriceError(f"{key} request timed out")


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


class _FakeNewsProvider:
    name = "fake_news"

    def __init__(
        self,
        *,
        items: tuple[NewsItem, ...] | None = None,
        error: bool = False,
    ) -> None:
        self._items = items if items is not None else (_news_item(),)
        self._error = error
        self.calls: list[tuple[int, int]] = []
        self.closed = False

    def headlines(self, *, hours: int = 24, limit: int = 50) -> NewsResult:
        self.calls.append((hours, limit))
        if self._error:
            raise NewsError("news unavailable")
        return NewsResult(items=self._items, provider=self.name)

    def health(self) -> bool:
        return not self._error

    def close(self) -> None:
        self.closed = True


class _FakeReleaseProvider:
    name = "fake_release"

    def __init__(
        self,
        *,
        events: tuple[ReleaseEvent, ...] | None = None,
        error: bool = False,
    ) -> None:
        self._events = events if events is not None else (_release_event(),)
        self._error = error
        self.calls: list[tuple[str, str, int, str | None]] = []
        self.closed = False

    def releases(
        self,
        *,
        currency: str = "USD",
        impact: str = "high",
        lookback_hours: int = 72,
        as_of: str | None = None,
    ) -> ReleaseResult:
        self.calls.append((currency, impact, lookback_hours, as_of))
        if self._error:
            raise ReleaseError("release feed unavailable")
        return ReleaseResult(events=self._events, provider=self.name)

    def health(self) -> bool:
        return not self._error

    def close(self) -> None:
        self.closed = True


def _release_event() -> ReleaseEvent:
    return ReleaseEvent(
        event_id="cpi",
        title="US CPI",
        currency="USD",
        impact="high",
        scheduled_at=(
            datetime.now(timezone.utc) - timedelta(hours=3)
        ).isoformat(timespec="seconds"),
        actual=3.2,
        forecast=3.0,
        previous=2.9,
        unit="percent",
        source="BLSNEWS",
        source_url="https://www.bls.gov/cpi/",
    )


def _news_item(
    *,
    item_id: str = "gold-fed",
    url: str = "https://example.com/gold-fed",
    source: str = "Fake News",
) -> NewsItem:
    return NewsItem(
        item_id=item_id,
        title="Gold rises as Fed signals rate cut",
        url=url,
        source=source,
        published_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        summary="Bullion and the dollar react.",
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def _tool(
    *,
    price_error: bool = False,
    price_fail_intervals: set[str] | None = None,
    macro_fail: set[str] | None = None,
    calendar: _FakeCalendarProvider | None = None,
    news: _FakeNewsProvider | None = None,
    release: _FakeReleaseProvider | None = None,
) -> GoldSnapshotTool:
    return GoldSnapshotTool(
        price_provider=_FakePriceProvider(
            error=price_error, fail_intervals=price_fail_intervals
        ),
        macro_provider=_FakeMacroProvider(fail=macro_fail),
        calendar_provider=calendar or _FakeCalendarProvider(),
        news_provider=news or _FakeNewsProvider(),
        release_provider=release or _FakeReleaseProvider(),
    )


def test_tool_builds_snapshot_and_returns_json() -> None:
    tool = _tool()
    snapshot = tool.build(symbol="GOLD")

    assert snapshot.bias == "buy_bias"
    assert snapshot.technical.symbol == "XAU/USD"
    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.alignment == "confirms"
    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.alignment == "confirms"
    assert snapshot.news_context is not None
    assert snapshot.news_context.available is True
    assert snapshot.surprise_context is not None
    assert snapshot.surprise_context.available is True
    assert snapshot.surprise_context.events[0].event.event_id == "cpi"
    assert tool._news_provider.calls == [(24, 40)]
    assert tool._release_provider.calls[0][:3] == ("USD", "high", 72)
    tool._price_provider.calls.clear()
    result = tool.execute(action="snapshot", symbol="GOLD", outputsize=260)
    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["action"] == "snapshot"
    assert payload["weekly_context"]["alignment"] == "confirms"
    assert payload["four_hour_context"]["alignment"] == "confirms"
    assert payload["news_context"]["available"] is True
    assert payload["news_context"]["categories"] == [
        "gold",
        "monetary_policy",
        "dollar",
    ]
    assert payload["surprise_context"]["available"] is True
    assert payload["surprise_context"]["events"][0]["direction"] == "above"
    assert (
        payload["surprise_context"]["events"][0]["reaction"]["status"]
        == "complete"
    )
    assert result.metadata["provider"] == "fake_price"
    assert "fake_macro" in result.metadata["sources"]
    assert result.metadata["missing"] == ()
    assert result.metadata["weekly_context"] == "confirms"
    assert result.metadata["four_hour_context"] == "confirms"
    assert result.metadata["news_available"] is True
    assert result.metadata["news_items"] == 1
    assert result.metadata["news_categories"] == [
        "gold",
        "monetary_policy",
        "dollar",
    ]
    assert result.metadata["news_provider"] == "fake_news"
    assert result.metadata["news_multi_source_categories"] == 0
    assert result.metadata["news_official_source"] is False
    assert payload["news_context"]["category_coverage"][0][
        "multi_source"
    ] is False
    assert payload["news_context"]["category_coverage"][0][
        "official_source"
    ] is False
    assert result.metadata["surprises_available"] is True
    assert result.metadata["surprise_events"] == 1
    assert result.metadata["surprise_provider"] == "fake_release"
    assert result.metadata["reaction_events"] == 1
    assert result.metadata["reactions_available"] is True
    assert tool._price_provider.calls == [
        ("XAU/USD", "1day", 260),
        ("XAU/USD", "1week", 250),
        ("XAU/USD", "4h", 250),
        ("XAU/USD", "15min", 500),
    ]


def test_tool_metadata_merges_duplicate_news_sources() -> None:
    news = _FakeNewsProvider(
        items=(
            _news_item(),
            _news_item(
                item_id="gold-fed-fed",
                url="https://example.com/gold-fed-fed",
                source="Federal Reserve",
            ),
        )
    )
    tool = _tool(news=news)
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    items = payload["news_context"]["items"]
    assert len(items) == 1
    assert items[0]["sources"] == ["Fake News", "Federal Reserve"]
    assert payload["news_context"]["category_coverage"][0][
        "multi_source"
    ] is True
    assert result.metadata["news_items"] == 1
    assert result.metadata["news_multi_source_categories"] == 3
    assert result.metadata["news_official_source"] is True


def test_tool_degrades_when_weekly_context_fails() -> None:
    tool = _tool(price_fail_intervals={"1week"})
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["weekly_context"] is None
    assert payload["four_hour_context"]["alignment"] == "confirms"
    assert any(
        "Weekly context unavailable" in item
        for item in payload["quality"]["warnings"]
    )
    assert result.metadata["weekly_context"] == "not_provided"


def test_tool_degrades_when_four_hour_context_fails() -> None:
    tool = _tool(price_fail_intervals={"4h"})
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["weekly_context"]["alignment"] == "confirms"
    assert payload["four_hour_context"] is None
    assert any(
        "4H context unavailable" in item
        for item in payload["quality"]["warnings"]
    )
    assert result.metadata["four_hour_context"] == "not_provided"


def test_tool_caps_news_fetch_limit_for_large_context() -> None:
    news = _FakeNewsProvider()
    tool = GoldSnapshotTool(
        price_provider=_FakePriceProvider(),
        macro_provider=_FakeMacroProvider(),
        calendar_provider=_FakeCalendarProvider(),
        news_provider=news,
        release_provider=_FakeReleaseProvider(),
        news_params=NewsContextParameters(window_hours=12, max_items=20),
    )

    tool.build(symbol="GOLD")

    assert news.calls == [(12, 50)]


def test_tool_degrades_when_news_fails() -> None:
    tool = _tool(news=_FakeNewsProvider(error=True))
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["news_context"]["available"] is False
    assert any(
        "News context unavailable: news unavailable" in item
        for item in payload["quality"]["warnings"]
    )
    assert result.metadata["news_available"] is False
    assert result.metadata["news_items"] == 0


def test_tool_degrades_when_release_feed_fails() -> None:
    tool = _tool(release=_FakeReleaseProvider(error=True))
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    assert payload["surprise_context"]["available"] is False
    assert any(
        "Release surprises unavailable: release feed unavailable" in item
        for item in payload["quality"]["warnings"]
    )
    assert result.metadata["surprises_available"] is False
    assert result.metadata["surprise_events"] == 0


def test_tool_degrades_when_intraday_reactions_fail() -> None:
    tool = _tool(price_fail_intervals={"15min"})
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "buy_bias"
    reaction = payload["surprise_context"]["events"][0]["reaction"]
    assert reaction["status"] == "unavailable"
    assert reaction["baseline_at"] is None
    assert any(
        "Post-release moves unavailable: 15min unavailable" in item
        for item in payload["quality"]["warnings"]
    )
    assert result.metadata["reaction_events"] == 1
    assert result.metadata["reactions_available"] is False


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


def test_tool_reports_primary_price_timeout() -> None:
    tool = GoldSnapshotTool(
        price_provider=_TimeoutPriceProvider(),
        macro_provider=_FakeMacroProvider(),
        calendar_provider=_FakeCalendarProvider(),
        news_provider=_FakeNewsProvider(),
        release_provider=_FakeReleaseProvider(),
    )
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is False
    assert "timed out" in json.loads(result.content)["error"]


def test_tool_degrades_cleanly_when_macro_quote_times_out() -> None:
    tool = GoldSnapshotTool(
        price_provider=_FakePriceProvider(),
        macro_provider=_TimeoutMacroProvider(),
        calendar_provider=_FakeCalendarProvider(),
        news_provider=_FakeNewsProvider(),
        release_provider=_FakeReleaseProvider(),
    )
    result = tool.execute(action="snapshot", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["bias"] == "wait"
    assert "DXY" in payload["missing"]
    assert any(
        "timed out" in item for item in payload["quality"]["warnings"]
    )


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
    assert "250 bars per timeframe" in json.loads(result.content)["error"]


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


def test_news_cli_json(monkeypatch, capsys) -> None:
    provider = _FakeNewsProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.get_news_provider", lambda: provider
    )

    code = main(["news", "--limit", "5"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["action"] == "headlines"
    assert payload["count"] == 1
    assert payload["provider"] == "fake_news"
    assert payload["items"][0]["title"] == "Gold rises as Fed signals rate cut"
    assert provider.closed is True


def test_surprises_cli_json(monkeypatch, capsys) -> None:
    provider = _FakeReleaseProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.get_release_provider", lambda: provider
    )

    code = main(["surprises", "--lookback-hours", "48", "--limit", "5"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["available"] is True
    assert payload["provider"] == "fake_release"
    assert payload["lookback_hours"] == 48
    assert payload["events"][0]["event"]["title"] == "US CPI"
    assert payload["events"][0]["direction"] == "above"
    assert provider.calls[0][2] == 48
    assert provider.closed is True


def test_surprises_cli_with_reactions(monkeypatch, capsys) -> None:
    release = _FakeReleaseProvider()
    price = _FakePriceProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.get_release_provider", lambda: release
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_price_provider", lambda: price
    )

    code = main(["surprises", "--with-reactions"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    reaction = payload["events"][0]["reaction"]
    assert reaction["status"] == "complete"
    assert reaction["points"][0]["status"] == "complete"
    assert price.calls == [("XAU/USD", "15min", 500)]
    assert release.closed is True
    assert price.closed is True


def test_snapshot_cli_json(monkeypatch, capsys) -> None:
    price = _FakePriceProvider()
    macro = _FakeMacroProvider()
    calendar = _FakeCalendarProvider()
    news = _FakeNewsProvider()
    release = _FakeReleaseProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.get_price_provider", lambda: price
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: macro
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_calendar_provider", lambda: calendar
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_news_provider", lambda: news
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_release_provider", lambda: release
    )

    code = main(["snapshot", "GOLD", "--format", "json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["bias"] == "buy_bias"
    assert payload["technical"]["symbol"] == "XAU/USD"
    assert payload["surprise_context"]["available"] is True
    assert price.closed is True
    assert macro.closed is True
    assert calendar.closed is True
    assert news.closed is True
    assert release.closed is True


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
    monkeypatch.setattr(
        "jarvis_ext.data.get_news_provider", lambda: _FakeNewsProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_release_provider", lambda: _FakeReleaseProvider()
    )

    code = main(["snapshot", "GOLD"])

    assert code == 0
    output = capsys.readouterr().out
    assert "Gold Snapshot - XAU/USD (1day)" in output
    assert "Bias: BUY BIAS" in output
    assert "News context" in output
    assert "Release surprises" in output
    assert "Supporting evidence" in output


def test_snapshot_cli_save_and_history(monkeypatch, capsys, tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(path))
    times = iter(
        [
            "2026-12-03T00:00:00+00:00",
            "2026-12-04T00:00:00+00:00",
        ]
    )
    monkeypatch.setattr(
        "jarvis_ext.tools.gold_snapshot.utc_now", lambda: next(times)
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_price_provider", lambda: _FakePriceProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: _FakeMacroProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_calendar_provider",
        lambda: _FakeCalendarProvider(),
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_news_provider", lambda: _FakeNewsProvider()
    )
    monkeypatch.setattr(
        "jarvis_ext.data.get_release_provider",
        lambda: _FakeReleaseProvider(),
    )

    code = main(["snapshot", "GOLD", "--save", "--format", "json"])

    assert code == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["bias"] == "buy_bias"
    assert "saved snapshot #1" in captured.err

    code = main(["snapshot", "GOLD", "--save", "--format", "json"])

    assert code == 0
    captured = capsys.readouterr()
    assert "saved snapshot #2" in captured.err
    assert "changes since #1: 0" in captured.err

    code = main(["history", "--json"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert [record["id"] for record in payload["records"]] == [2, 1]
    assert payload["changes"] == []
    assert path.exists()
