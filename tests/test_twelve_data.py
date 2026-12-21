from __future__ import annotations

import json
import sqlite3

import httpx
import pytest

from jarvis_ext.data.price import (
    PriceBar,
    PriceError,
    PriceQuote,
    PriceSeries,
    normalize_symbol,
    to_float,
    validate_interval,
    validate_outputsize,
)
from jarvis_ext.data.rate_limit import RateLimitError
from jarvis_ext.data.twelve_data import TwelveDataProvider
from jarvis_ext.tools.market_price import MarketPriceTool


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.twelvedata.com",
        transport=httpx.MockTransport(handler),
    )


class _RecordingLimiter:
    def __init__(self) -> None:
        self.calls: list[int] = []
        self.events: list[tuple[str, object]] = []

    def acquire(self, cost: int = 1) -> None:
        self.calls.append(cost)
        self.events.append(("acquire", cost))


class _FailingLimiter:
    def __init__(self) -> None:
        self.calls = 0

    def acquire(self, cost: int = 1) -> None:
        self.calls += 1
        raise RateLimitError("state unavailable")


def test_normalize_symbol() -> None:
    assert normalize_symbol("xauusd") == "XAU/USD"
    assert normalize_symbol("GOLD") == "XAU/USD"
    assert normalize_symbol("eur/usd") == "EUR/USD"
    assert normalize_symbol("AAPL") == "AAPL"


def test_normalize_symbol_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        normalize_symbol("")
    with pytest.raises(ValueError):
        normalize_symbol("XAU USD!")


def test_interval_and_outputsize_validation() -> None:
    assert validate_interval("1DAY") == "1day"
    assert validate_outputsize(None) == 30
    with pytest.raises(ValueError):
        validate_interval("2day")
    with pytest.raises(ValueError):
        validate_outputsize(0)
    with pytest.raises(ValueError):
        validate_outputsize(5001)


def test_to_float_rejects_non_finite() -> None:
    assert to_float("nan") is None
    assert to_float("inf") is None
    assert to_float("-inf") is None
    assert to_float("3610.5") == 3610.5


def test_quote_uses_api_key_and_normalizes_symbol() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["symbol"] = request.url.params.get("symbol")
        seen["apikey"] = request.url.params.get("apikey")
        return httpx.Response(
            200,
            json={
                "symbol": "XAU/USD",
                "name": "Gold Spot",
                "currency": "USD",
                "close": "3610.22",
                "change": "5.10",
                "percent_change": "0.14",
                "is_market_open": True,
            },
        )

    provider = TwelveDataProvider("test-key", client=_client(handler))
    quote = provider.quote("XAUUSD")

    assert seen == {"symbol": "XAU/USD", "apikey": "test-key"}
    assert quote.symbol == "XAU/USD"
    assert quote.price == 3610.22
    assert quote.change == 5.10
    assert quote.is_market_open is True


def test_price_parses_float() -> None:
    provider = TwelveDataProvider(
        "test-key",
        client=_client(lambda request: httpx.Response(200, json={"price": "3611.5"})),
    )
    assert provider.price("GOLD") == 3611.5


def test_price_rejects_non_positive() -> None:
    provider = TwelveDataProvider(
        "test-key",
        client=_client(lambda request: httpx.Response(200, json={"price": "0"})),
    )
    with pytest.raises(PriceError):
        provider.price("XAU/USD")


def test_time_series_builds_bars() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("interval") == "1day"
        assert request.url.params.get("outputsize") == "2"
        assert request.url.params.get("timezone") == "UTC"
        return httpx.Response(
            200,
            json={
                "meta": {"symbol": "XAU/USD", "interval": "1day"},
                "values": [
                    {
                        "datetime": "2026-12-01",
                        "open": "3600.1",
                        "high": "3620.2",
                        "low": "3590.3",
                        "close": "3610.2",
                        "volume": "123",
                    },
                    {
                        "datetime": "2026-11-28",
                        "open": "3590.0",
                        "high": "3605.0",
                        "low": "3580.0",
                        "close": "3600.1",
                        "volume": "100",
                    },
                ],
                "status": "ok",
            },
        )

    provider = TwelveDataProvider("test-key", client=_client(handler))
    series = provider.time_series("XAU/USD", interval="1day", outputsize=2)

    assert series.symbol == "XAU/USD"
    assert len(series.bars) == 2
    assert series.bars[0].close == 3610.2
    assert series.bars[1].datetime == "2026-11-28"


def test_time_series_rejects_invalid_bar() -> None:
    provider = TwelveDataProvider(
        "test-key",
        client=_client(
            lambda request: httpx.Response(
                200,
                json={
                    "values": [
                        {
                            "datetime": "2026-12-01",
                            "open": "3600",
                            "high": "3590",
                            "low": "3595",
                            "close": "3600",
                        }
                    ]
                },
            )
        ),
    )
    with pytest.raises(PriceError):
        provider.time_series("XAU/USD")


def test_api_error_status_is_raised() -> None:
    provider = TwelveDataProvider(
        "test-key",
        client=_client(
            lambda request: httpx.Response(
                200,
                json={"code": 429, "message": "rate limit exceeded", "status": "error"},
            )
        ),
    )
    with pytest.raises(PriceError) as exc:
        provider.quote("XAU/USD")
    assert "429" in str(exc.value)
    assert "rate limit" in str(exc.value)


def test_api_error_redacts_key() -> None:
    provider = TwelveDataProvider(
        "secret-key",
        client=_client(
            lambda request: httpx.Response(
                200,
                json={
                    "code": 401,
                    "message": (
                        "invalid key secret-key; "
                        "Authorization: Bearer abc.def.ghi"
                    ),
                    "status": "error",
                },
            )
        ),
    )
    with pytest.raises(PriceError) as exc:
        provider.price("XAU/USD")
    assert "secret-key" not in str(exc.value)
    assert "abc.def.ghi" not in str(exc.value)
    assert "[REDACTED]" in str(exc.value)
    assert "Authorization=***" in str(exc.value)


def test_http_429_is_raised() -> None:
    provider = TwelveDataProvider(
        "test-key",
        client=_client(lambda request: httpx.Response(429)),
    )
    with pytest.raises(PriceError) as exc:
        provider.price("XAU/USD")
    assert "429" in str(exc.value)


def test_provider_acquires_one_credit_before_each_request() -> None:
    limiter = _RecordingLimiter()

    def handler(request: httpx.Request) -> httpx.Response:
        limiter.events.append(("request", request.url.path))
        if request.url.path == "/price":
            return httpx.Response(200, json={"price": "3611.5"})
        if request.url.path == "/quote":
            return httpx.Response(200, json={"close": "3611.5"})
        return httpx.Response(
            200,
            json={
                "values": [
                    {
                        "datetime": "2026-12-01",
                        "open": "3600",
                        "high": "3620",
                        "low": "3590",
                        "close": "3610",
                    }
                ]
            },
        )

    provider = TwelveDataProvider(
        "test-key",
        client=_client(handler),
        limiter=limiter,
    )

    assert provider.price("XAU/USD") == 3611.5
    assert provider.quote("XAU/USD").price == 3611.5
    assert provider.time_series(
        "XAU/USD", interval="1day", outputsize=1
    ).bars[0].close == 3610.0
    assert provider.health() is True

    assert limiter.calls == [1, 1, 1, 1]
    assert limiter.events == [
        ("acquire", 1),
        ("request", "/price"),
        ("acquire", 1),
        ("request", "/quote"),
        ("acquire", 1),
        ("request", "/time_series"),
        ("acquire", 1),
        ("request", "/price"),
    ]


def test_missing_key_does_not_consume_rate_limit_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data.load_credentials", lambda: {}
    )
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data._windows_user_env", lambda name: None
    )
    limiter = _RecordingLimiter()
    provider = TwelveDataProvider(
        client=_client(lambda request: httpx.Response(200, json={})),
        limiter=limiter,
    )

    with pytest.raises(PriceError):
        provider.price("XAU/USD")

    assert limiter.calls == []


def test_limiter_failure_blocks_request_and_redacts_key() -> None:
    limiter = _FailingLimiter()
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, json={"price": "3611.5"})

    provider = TwelveDataProvider(
        "secret-key",
        client=_client(handler),
        limiter=limiter,
    )

    with pytest.raises(PriceError) as exc:
        provider.price("XAU/USD")

    assert requests == 0
    assert limiter.calls == 1
    assert "rate limiter" in str(exc.value)
    assert "secret-key" not in str(exc.value)


def test_provider_uses_shared_limiter_file_by_default(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    path = tmp_path / "shared-limiter.sqlite3"
    monkeypatch.setenv("JARVIS_TWELVE_DATA_RATE_LIMIT_DB", str(path))
    provider = TwelveDataProvider(
        "test-key",
        client=_client(
            lambda request: httpx.Response(200, json={"price": "3611.5"})
        ),
    )

    assert provider.price("XAU/USD") == 3611.5

    with sqlite3.connect(str(path)) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM rate_limit_events"
        ).fetchone()[0]
    assert count == 1


def test_default_limiter_construction_failure_is_wrapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail():
        raise OSError("disk unavailable")

    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data.default_twelve_data_limiter",
        fail,
    )
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(200, json={"price": "3611.5"})

    provider = TwelveDataProvider("secret-key", client=_client(handler))

    with pytest.raises(PriceError) as exc:
        provider.price("XAU/USD")

    assert requests == 0
    assert "shared rate limiter failed" in str(exc.value)
    assert "disk unavailable" in str(exc.value)
    assert "secret-key" not in str(exc.value)


def test_credentials_file_key_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data.load_credentials",
        lambda: {"market_price": {"TWELVE_DATA_API_KEY": "file-key"}},
    )
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["apikey"] = request.url.params.get("apikey")
        return httpx.Response(200, json={"price": "3611.5"})

    provider = TwelveDataProvider(client=_client(handler))
    assert provider.price("XAU/USD") == 3611.5
    assert seen["apikey"] == "file-key"


def test_env_key_takes_precedence_over_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TWELVE_DATA_API_KEY", "env-key")
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data.load_credentials",
        lambda: {"market_price": {"TWELVE_DATA_API_KEY": "file-key"}},
    )
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["apikey"] = request.url.params.get("apikey")
        return httpx.Response(200, json={"price": "3611.5"})

    provider = TwelveDataProvider(client=_client(handler))
    assert provider.price("XAU/USD") == 3611.5
    assert seen["apikey"] == "env-key"


def test_missing_key_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    monkeypatch.setattr("jarvis_ext.data.twelve_data.load_credentials", lambda: {})
    monkeypatch.setattr(
        "jarvis_ext.data.twelve_data._windows_user_env", lambda name: None
    )
    provider = TwelveDataProvider(
        client=_client(lambda request: httpx.Response(200, json={}))
    )
    with pytest.raises(PriceError) as exc:
        provider.price("XAU/USD")
    assert "TWELVE_DATA_API_KEY" in str(exc.value)


def test_tool_executes_quote_and_returns_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "symbol": "XAU/USD",
                "name": "Gold Spot",
                "currency": "USD",
                "close": "3610.22",
            },
        )

    provider = TwelveDataProvider("test-key", client=_client(handler))
    tool = MarketPriceTool(provider=provider)
    result = tool.execute(action="quote", symbol="GOLD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["symbol"] == "XAU/USD"
    assert payload["price"] == 3610.22
    assert payload["source"] == "twelve_data"
    assert payload["action"] == "quote"


class _FakeProvider:
    name = "fake"

    def price(self, symbol: str) -> float:
        return 1.5

    def quote(self, symbol: str) -> PriceQuote:
        return PriceQuote(
            symbol=symbol, price=1.5, source=self.name, fetched_at="2026-12-02T00:00:00Z"
        )

    def time_series(
        self, symbol: str, *, interval: str = "1day", outputsize: int = 30
    ) -> PriceSeries:
        return PriceSeries(
            symbol=symbol,
            interval=interval,
            source=self.name,
            fetched_at="2026-12-02T00:00:00Z",
            bars=(
                PriceBar(
                    datetime="2026-12-01",
                    open=1.0,
                    high=2.0,
                    low=0.5,
                    close=1.5,
                ),
            ),
        )

    def health(self) -> bool:
        return True


def test_tool_accepts_any_price_provider() -> None:
    tool = MarketPriceTool(provider=_FakeProvider())
    result = tool.execute(action="price", symbol="XAU/USD")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["price"] == 1.5
    assert payload["source"] == "fake"
    assert result.metadata["provider"] == "fake"


def test_tool_rejects_unknown_action() -> None:
    tool = MarketPriceTool()
    result = tool.execute(action="unknown", symbol="XAU/USD")
    assert result.success is False
    assert "action must be one of" in result.content


def test_tool_redacts_key_on_error() -> None:
    provider = TwelveDataProvider(
        "secret-key",
        client=_client(
            lambda request: httpx.Response(
                200,
                json={
                    "code": 401,
                    "message": "invalid key secret-key",
                    "status": "error",
                },
            )
        ),
    )
    tool = MarketPriceTool(provider=provider)
    result = tool.execute(action="price", symbol="XAU/USD")
    assert result.success is False
    assert "secret-key" not in result.content
