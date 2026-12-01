from __future__ import annotations

import json

import httpx
import pytest

from jarvis_ext.data.macro import YahooMacroProvider, normalize_macro
from jarvis_ext.data.price import PriceBar, PriceError, PriceQuote, PriceSeries
from jarvis_ext.data.yahoo import YahooChartProvider
from jarvis_ext.tools.macro import MacroTool


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://query1.finance.yahoo.com",
        transport=httpx.MockTransport(handler),
    )


def _quote_payload() -> dict:
    return {
        "chart": {
            "result": [
                {
                    "meta": {
                        "symbol": "^TNX",
                        "regularMarketPrice": 5.05,
                        "chartPreviousClose": 4.904,
                        "regularMarketChangePercent": 2.58,
                        "currency": "USD",
                        "exchangeName": "CGI",
                        "regularMarketTime": 1796153685,
                        "shortName": "CBOE 10Y",
                        "longName": "CBOE 10Y Note",
                    },
                    "timestamp": [1795526400, 1795612800, 1795793400],
                    "indicators": {
                        "quote": [
                            {
                                "open": [4.8, 4.85, 4.95],
                                "high": [5.0, 4.95, 5.1],
                                "low": [4.7, 4.8, 4.9],
                                "close": [4.9, 4.95, 5.05],
                                "volume": [0, 0, 0],
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


def test_yahoo_quote_parses_meta() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "chart" in request.url.path
        assert request.url.params.get("range") == "5d"
        return httpx.Response(200, json=_quote_payload())

    provider = YahooChartProvider(client=_client(handler))
    quote = provider.quote("^TNX")

    assert quote.symbol == "^TNX"
    assert quote.price == 5.05
    assert quote.name == "CBOE 10Y Note"
    assert quote.currency == "USD"
    assert quote.change == pytest.approx(0.146)
    assert quote.extra["exchange"] == "CGI"
    assert quote.extra["as_of"] is not None


def test_yahoo_time_series_skips_null_close() -> None:
    payload = _quote_payload()
    payload["chart"]["result"][0]["indicators"]["quote"][0]["close"] = [
        4.9,
        None,
        5.05,
    ]
    payload["chart"]["result"][0]["indicators"]["quote"][0]["open"] = [
        4.8,
        None,
        5.0,
    ]

    provider = YahooChartProvider(
        client=_client(lambda request: httpx.Response(200, json=payload))
    )
    series = provider.time_series("^TNX", range_="5d", interval="1d")

    assert len(series.bars) == 2
    assert series.bars[1].close == 5.05
    assert series.bars[1].high >= series.bars[1].low
    assert series.meta["range"] == "5d"


def test_yahoo_error_is_raised() -> None:
    provider = YahooChartProvider(
        client=_client(
            lambda request: httpx.Response(
                200,
                json={
                    "chart": {
                        "result": None,
                        "error": {
                            "code": "Not Found",
                            "description": "No data found",
                        },
                    }
                },
            )
        )
    )
    with pytest.raises(PriceError) as exc:
        provider.quote("^TNX")
    assert "No data found" in str(exc.value)


def test_yahoo_http_429_is_raised() -> None:
    provider = YahooChartProvider(
        client=_client(lambda request: httpx.Response(429))
    )
    with pytest.raises(PriceError) as exc:
        provider.quote("^TNX")
    assert "429" in str(exc.value)


def test_macro_symbol_mapping() -> None:
    assert normalize_macro("10y") == "US10Y"
    assert normalize_macro("^TNX") == "US10Y"
    assert normalize_macro("DX-Y.NYB") == "DXY"
    assert normalize_macro("dxy") == "DXY"
    with pytest.raises(ValueError):
        normalize_macro("")


def test_macro_provider_annotates_quote() -> None:
    provider = YahooMacroProvider(
        provider=YahooChartProvider(
            client=_client(lambda request: httpx.Response(200, json=_quote_payload()))
        )
    )
    quote = provider.quote("10y")

    assert quote.symbol == "US10Y"
    assert quote.price == 5.05
    assert quote.extra["kind"] == "yield"
    assert quote.extra["unit"] == "percent"
    assert quote.extra["tenor"] == "10y"


class _FakeMacroProvider:
    name = "fake"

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


def test_macro_tool_accepts_any_provider() -> None:
    tool = MacroTool(provider=_FakeMacroProvider())
    result = tool.execute(action="quote", symbol="DXY")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["symbol"] == "DXY"
    assert payload["price"] == 104.7
    assert payload["source"] == "fake"
    assert result.metadata["provider"] == "fake"


def test_macro_tool_rejects_unknown_action() -> None:
    tool = MacroTool()
    result = tool.execute(action="unknown", symbol="DXY")

    assert result.success is False
    assert "action must be one of" in result.content
