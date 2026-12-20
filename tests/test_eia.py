from __future__ import annotations

from datetime import date

import httpx
import pytest

from jarvis_ext.data import eia as eia_module
from jarvis_ext.data.eia import EiaMacroProvider
from jarvis_ext.data.macro import MACRO_SYMBOLS
from jarvis_ext.data.price import PriceError

TODAY = date(2026, 12, 19)
SECRET = "test-eia-secret-key"


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.eia.gov",
        transport=httpx.MockTransport(handler),
    )


def _payload(rows: list[dict], *, total: int | str | None = None) -> dict:
    response: dict = {"data": rows}
    if total is not None:
        response["total"] = total
    return {"response": response}


def _row(period: str, value: object, series: str = "RWTC") -> dict:
    return {
        "period": period,
        "series": series,
        "series-description": "Test spot price",
        "value": value,
        "units": "$/BBL",
    }


def test_eia_quote_uses_official_route_and_metadata() -> None:
    offsets: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/petroleum/pri/spt/data"
        assert request.url.params["api_key"] == SECRET
        assert request.url.params["frequency"] == "daily"
        assert request.url.params["data[0]"] == "value"
        assert request.url.params["facets[series][]"] == "RWTC"
        assert request.url.params["start"] == "2026-12-09"
        assert request.url.params["end"] == "2026-12-19"
        assert request.url.params["sort[0][column]"] == "period"
        assert request.url.params["sort[0][direction]"] == "asc"
        assert request.url.params["length"] == "5000"
        offsets.append(int(request.url.params["offset"]))
        return httpx.Response(
            200,
            json=_payload(
                [
                    _row("2026-12-16", "70.10"),
                    _row("2026-12-17", None),
                    _row("2026-12-15", "69.50"),
                    _row("2026-12-18", "71.20"),
                ]
            ),
        )

    provider = EiaMacroProvider(
        api_key=SECRET, client=_client(handler), today=lambda: TODAY
    )
    quote = provider.quote("OIL")

    assert quote.symbol == "OIL"
    assert quote.price == 71.20
    assert quote.source == "eia_macro"
    assert quote.name == "WTI crude oil spot, USD per barrel"
    assert quote.change == pytest.approx(1.10)
    assert quote.extra["as_of"] == "2026-12-18"
    assert quote.extra["previous_close"] == 70.10
    assert quote.extra["provider_series"] == "PET.RWTC.D"
    assert quote.extra["source_url"] == "https://www.eia.gov/opendata/"
    assert quote.extra["attribution"] == (
        "Source: U.S. Energy Information Administration"
    )
    assert quote.extra["kind"] == "commodity"
    assert quote.extra["unit"] == "usd_per_barrel"
    assert offsets == [0]


def test_eia_env_key_and_pagination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EIA_API_KEY", SECRET)
    monkeypatch.setattr(eia_module, "_PAGE_LIMIT", 2)
    offsets: list[int] = []
    pages = [
        _payload(
            [_row("2026-12-15", "69.50"), _row("2026-12-16", "70.10")],
            total="3",
        ),
        _payload([_row("2026-12-17", "71.20")], total="3"),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["api_key"] == SECRET
        assert request.url.params["length"] == "2"
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        return httpx.Response(200, json=pages[len(offsets) - 1])

    provider = EiaMacroProvider(client=_client(handler), today=lambda: TODAY)
    series = provider.time_series("OIL", range_="1mo", interval="1d")

    assert offsets == [0, 2]
    assert [bar.datetime for bar in series.bars] == [
        "2026-12-15",
        "2026-12-16",
        "2026-12-17",
    ]
    assert [bar.close for bar in series.bars] == [69.50, 70.10, 71.20]
    assert series.source == "eia_macro"
    assert series.meta["provider_series"] == "PET.RWTC.D"
    assert series.meta["source_url"] == "https://www.eia.gov/opendata/"


def test_eia_missing_key_and_symbol_checks_happen_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("EIA_API_KEY", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("EIA should not be requested")

    provider = EiaMacroProvider(client=_client(handler), today=lambda: TODAY)
    with pytest.raises(PriceError, match="EIA_API_KEY"):
        provider.quote("OIL")
    with pytest.raises(PriceError, match="no series"):
        provider.quote("DXY")
    with pytest.raises(ValueError, match="daily"):
        provider.time_series("OIL", interval="1h")


def test_eia_rejected_key_is_not_leaked() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url.params["api_key"] == SECRET
        return httpx.Response(
            403, json={"error": "API_KEY_MISSING", "code": 403}
        )

    provider = EiaMacroProvider(
        api_key=SECRET, client=_client(handler), today=lambda: TODAY
    )
    with pytest.raises(PriceError) as caught:
        provider.quote("OIL")

    message = str(caught.value)
    assert calls == 1
    assert "rejected" in message
    assert SECRET not in message
    assert SECRET not in repr(caught.value)


@pytest.mark.parametrize(
    ("response", "match"),
    [
        (httpx.Response(429), "rate limit"),
        (httpx.Response(500), "500"),
        (httpx.Response(200, text="not-json"), "invalid JSON"),
        (
            httpx.Response(200, json={"response": {"data": {}}}),
            "unexpected response",
        ),
        (
            httpx.Response(
                200,
                json=_payload(
                    [
                        _row("2026-11-01", "60.00"),
                        _row("2026-12-20", "80.00"),
                        _row("bad-date", "70.00"),
                        _row("2026-12-18", "not-a-number"),
                    ]
                ),
            ),
            "no usable observations",
        ),
    ],
)
def test_eia_bad_responses_are_safe(
    response: httpx.Response, match: str
) -> None:
    provider = EiaMacroProvider(
        api_key=SECRET,
        client=_client(lambda request: response),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match=match) as caught:
        provider.quote("OIL")
    assert SECRET not in str(caught.value)


def test_eia_time_series_filters_out_of_range_and_invalid_rows() -> None:
    payload = _payload(
        [
            _row("2026-11-01", "60.00"),
            _row("2026-12-15", "69.50"),
            _row("2026-12-16", None),
            _row("2026-12-17", "71.20"),
            _row("2026-12-20", "80.00"),
        ]
    )
    provider = EiaMacroProvider(
        api_key=SECRET,
        client=_client(lambda request: httpx.Response(200, json=payload)),
        today=lambda: TODAY,
    )
    series = provider.time_series("OIL", range_="5d", interval="1d")

    assert [bar.datetime for bar in series.bars] == [
        "2026-12-15",
        "2026-12-17",
    ]
    assert [bar.close for bar in series.bars] == [69.50, 71.20]


def test_eia_mapping_has_no_fred_or_spx() -> None:
    assert MACRO_SYMBOLS["OIL"].eia_series == "PET.RWTC.D"
    assert "SPX" not in MACRO_SYMBOLS


def test_eia_user_agent_includes_project_contact_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = "JARVIS/0.1 (+https://github.com/musafer-77/jarvis-ai)"
    assert eia_module._USER_AGENT == expected
    real_client = httpx.Client
    captured: dict[str, object] = {}

    def factory(*args, **kwargs) -> httpx.Client:
        captured["headers"] = kwargs.get("headers")
        kwargs["transport"] = httpx.MockTransport(
            lambda request: httpx.Response(
                200, json=_payload([_row("2026-12-18", "71.20")])
            )
        )
        return real_client(*args, **kwargs)

    monkeypatch.setattr(eia_module.httpx, "Client", factory)
    provider = EiaMacroProvider(api_key=SECRET, today=lambda: TODAY)
    try:
        assert provider.quote("OIL").price == 71.20
    finally:
        provider.close()

    assert captured["headers"] == {
        "User-Agent": expected,
        "Accept": "application/json",
    }
