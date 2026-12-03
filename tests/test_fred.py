from __future__ import annotations

import json

import httpx
import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.data import get_macro_provider
from jarvis_ext.data.fred import FredMacroProvider
from jarvis_ext.data.macro import (
    FallbackMacroProvider,
    MACRO_SYMBOLS,
    YahooMacroProvider,
)
from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
)
from jarvis_ext.tools.macro import MacroTool


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://fred.stlouisfed.org",
        transport=httpx.MockTransport(handler),
    )


def _csv(series_id: str, rows: list[tuple[str, str]]) -> str:
    lines = [f"observation_date,{series_id}"]
    lines.extend(f"{moment},{value}" for moment, value in rows)
    return "\n".join(lines) + "\n"


def test_fred_quote_parses_latest_and_previous() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/graph/fredgraph.csv"
        assert request.url.params.get("id") == "DGS10"
        assert request.url.params.get("cosd")
        return httpx.Response(
            200,
            text=_csv(
                "DGS10",
                [
                    ("2026-11-28", "4.10"),
                    ("2026-11-29", ""),
                    ("2026-12-01", "4.25"),
                ],
            ),
        )

    provider = FredMacroProvider(client=_client(handler))
    quote = provider.quote("US10Y")

    assert quote.symbol == "US10Y"
    assert quote.price == 4.25
    assert quote.source == "fred_macro"
    assert quote.name == "10-year Treasury constant maturity"
    assert quote.change == pytest.approx(0.15)
    assert quote.percent_change == pytest.approx(3.6585, rel=1e-4)
    assert quote.extra["as_of"] == "2026-12-01"
    assert quote.extra["previous_close"] == 4.10
    assert quote.extra["provider_series"] == "DGS10"
    assert quote.extra["kind"] == "yield"
    assert quote.extra["unit"] == "percent"
    assert quote.extra["tenor"] == "10y"


def test_fred_series_skips_blank_and_malformed_rows() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=_csv(
                "DGS10",
                [
                    ("2026-11-28", "4.10"),
                    ("2026-11-29", ""),
                    ("2026-11-30", "."),
                    ("not-a-date", "9.99"),
                    ("2026-12-01", "4.25"),
                ],
            ),
        )

    provider = FredMacroProvider(client=_client(handler))
    series = provider.time_series("US10Y", range_="1mo", interval="1d")

    assert series.symbol == "US10Y"
    assert series.interval == "1day"
    assert series.source == "fred_macro"
    assert [bar.datetime for bar in series.bars] == ["2026-11-28", "2026-12-01"]
    assert all(bar.open == bar.close for bar in series.bars)
    assert series.meta["provider_series"] == "DGS10"
    assert series.meta["range"] == "1mo"
    assert series.meta["as_of"] == "2026-12-01"


def test_fred_negative_yield_is_valid() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=_csv(
                "DGS10",
                [("2026-12-01", "-0.25"), ("2026-12-02", "-0.10")],
            ),
        )

    provider = FredMacroProvider(client=_client(handler))
    quote = provider.quote("US10Y")
    series = provider.time_series("US10Y", range_="1mo", interval="1d")

    assert quote.price == -0.10
    assert quote.change == pytest.approx(0.15)
    assert quote.percent_change is None
    assert series.bars[-1].close == -0.10


def test_fred_rejects_non_daily_interval() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("FRED should not be requested")

    provider = FredMacroProvider(client=_client(handler))
    with pytest.raises(ValueError, match="daily"):
        provider.time_series("US10Y", interval="1h")


def test_fred_rejects_unsupported_symbol() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("FRED should not be requested")

    provider = FredMacroProvider(client=_client(handler))
    with pytest.raises(PriceError, match="no series"):
        provider.quote("DXY")


def test_fred_http_error_is_raised() -> None:
    provider = FredMacroProvider(
        client=_client(lambda request: httpx.Response(503))
    )
    with pytest.raises(PriceError, match="503"):
        provider.quote("US10Y")


def test_fred_rejects_unexpected_csv_header() -> None:
    provider = FredMacroProvider(
        client=_client(
            lambda request: httpx.Response(200, text="date,value\n2026-12-01,4.25\n")
        )
    )
    with pytest.raises(PriceError, match="CSV header"):
        provider.quote("US10Y")


def test_fred_rejects_all_missing_observations() -> None:
    provider = FredMacroProvider(
        client=_client(
            lambda request: httpx.Response(
                200, text=_csv("DGS10", [("2026-12-01", ""), ("2026-12-02", ".")])
            )
        )
    )
    with pytest.raises(PriceError, match="no usable observations"):
        provider.quote("US10Y")


def test_fred_series_mapping() -> None:
    assert MACRO_SYMBOLS["US2Y"].fred_series == "DGS2"
    assert MACRO_SYMBOLS["US2Y"].yahoo_symbol == "2YY=F"
    assert MACRO_SYMBOLS["US5Y"].fred_series == "DGS5"
    assert MACRO_SYMBOLS["US10Y"].fred_series == "DGS10"
    assert MACRO_SYMBOLS["US30Y"].fred_series == "DGS30"
    assert MACRO_SYMBOLS["US13W"].fred_series == "DTB3"
    assert MACRO_SYMBOLS["DXY"].fred_series is None


class _FailingProvider:
    name = "failing"

    def __init__(self) -> None:
        self.closed = False

    def quote(self, key: str) -> PriceQuote:
        raise PriceError("primary is down")

    def time_series(
        self, key: str, *, range_: str = "5d", interval: str = "1d"
    ) -> PriceSeries:
        raise PriceError("primary is down")

    def health(self) -> bool:
        return False

    def close(self) -> None:
        self.closed = True


class _FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self.closed = False

    def quote(self, key: str) -> PriceQuote:
        return PriceQuote(
            symbol=key,
            price=104.7,
            source=self.name,
            fetched_at="2026-12-02T00:00:00Z",
        )

    def time_series(
        self, key: str, *, range_: str = "5d", interval: str = "1d"
    ) -> PriceSeries:
        return PriceSeries(
            symbol=key,
            interval=interval,
            source=self.name,
            fetched_at="2026-12-02T00:00:00Z",
            bars=(
                PriceBar(
                    datetime="2026-12-01",
                    open=104.0,
                    high=105.0,
                    low=103.0,
                    close=104.7,
                ),
            ),
        )

    def health(self) -> bool:
        return True

    def close(self) -> None:
        self.closed = True


def test_yahoo_macro_uses_2y_futures_label() -> None:
    provider = YahooMacroProvider(provider=_FakeProvider())
    quote = provider.quote("US2Y")

    assert quote.symbol == "US2Y"
    assert quote.extra["instrument"] == "2-year T-note yield futures"


def test_get_macro_provider_routes_dxy_to_yahoo(monkeypatch) -> None:
    primary = _FailingProvider()
    fallback = _FakeProvider()
    monkeypatch.setattr(
        "jarvis_ext.data.fred.FredMacroProvider", lambda: primary
    )
    monkeypatch.setattr(
        "jarvis_ext.data.macro.YahooMacroProvider", lambda: fallback
    )

    provider = get_macro_provider()
    assert isinstance(provider, FallbackMacroProvider)
    assert provider.quote("DXY").source == "fake"
    provider.close()
    assert primary.closed is True
    assert fallback.closed is True


def test_fallback_uses_secondary_on_price_error() -> None:
    primary = _FailingProvider()
    fallback = _FakeProvider()
    provider = FallbackMacroProvider(primary, fallback)

    assert provider.quote("DXY").source == "fake"
    assert provider.time_series("DXY").source == "fake"
    assert provider.health() is True

    provider.close()
    assert primary.closed is True
    assert fallback.closed is True


def test_macro_tool_accepts_negative_values() -> None:
    class _NegativeProvider(_FakeProvider):
        def quote(self, key: str) -> PriceQuote:
            return PriceQuote(
                symbol=key,
                price=-0.1,
                source=self.name,
                fetched_at="2026-12-02T00:00:00Z",
            )

    tool = MacroTool(provider=_NegativeProvider())
    result = tool.execute(action="quote", symbol="US10Y")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["price"] == -0.1
    assert result.metadata["provider"] == "fake"


def test_macro_cli_accepts_negative_values(monkeypatch, capsys) -> None:
    class _NegativeProvider(_FakeProvider):
        def quote(self, key: str) -> PriceQuote:
            return PriceQuote(
                symbol=key,
                price=-0.1,
                source=self.name,
                fetched_at="2026-12-02T00:00:00Z",
            )

    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: _NegativeProvider()
    )
    code = main(["macro", "US10Y", "--action", "quote"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["price"] == -0.1
