from __future__ import annotations

import io
import zipfile
from datetime import date

import httpx
import pytest

from jarvis_ext.data.h15 import FedH15MacroProvider
from jarvis_ext.data.macro import MACRO_SYMBOLS
from jarvis_ext.data.price import PriceError

TODAY = date(2026, 12, 19)


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://www.federalreserve.gov",
        transport=httpx.MockTransport(handler),
    )


def _archive(
    series: dict[str, list[tuple[str, str] | tuple[str, str, str]]]
) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<MessageGroup xmlns="urn:test"><DataSet>',
    ]
    for series_id, observations in series.items():
        parts.append(f'<Series SERIES_NAME="{series_id}">')
        for observation in observations:
            moment, value = observation[0], observation[1]
            status = (
                f' OBS_STATUS="{observation[2]}"'
                if len(observation) == 3
                else ""
            )
            parts.append(
                f'<Obs TIME_PERIOD="{moment}" OBS_VALUE="{value}"{status}/>'
            )
        parts.append("</Series>")
    parts.append("</DataSet></MessageGroup>")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("H15_data.xml", "".join(parts))
    return buffer.getvalue()


def _provider(
    payload: bytes, calls: list[int] | None = None
) -> FedH15MacroProvider:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(1)
        assert request.url.path == "/releases/h15/data/FRB_h15_xml.zip"
        return httpx.Response(200, content=payload)

    return FedH15MacroProvider(
        client=_client(handler), today=lambda: TODAY
    )


def test_h15_quote_parses_latest_previous_and_caches_download() -> None:
    payload = _archive(
        {
            "RIFLGFCY10_N.B": [
                ("2026-11-01", "3.50"),
                ("2026-12-16", "4.10"),
                ("2026-12-17", "4.25"),
            ],
            "RIFLGFCY02_N.B": [("2026-12-17", "3.75")],
        }
    )
    calls: list[int] = []
    provider = _provider(payload, calls)
    quote = provider.quote("US10Y")

    assert quote.symbol == "US10Y"
    assert quote.price == 4.25
    assert quote.source == "fed_h15_macro"
    assert quote.name == "10-year Treasury constant maturity"
    assert quote.change == pytest.approx(0.15)
    assert quote.percent_change == pytest.approx(3.6585, rel=1e-4)
    assert quote.extra["as_of"] == "2026-12-17"
    assert quote.extra["previous_close"] == 4.10
    assert quote.extra["provider_series"] == "RIFLGFCY10_N.B"
    assert quote.extra["source_url"] == "https://www.federalreserve.gov/releases/h15/"
    assert quote.extra["kind"] == "yield"
    assert quote.extra["unit"] == "percent"
    assert quote.extra["tenor"] == "10y"

    assert provider.quote("US2Y").extra["provider_series"] == "RIFLGFCY02_N.B"
    assert len(calls) == 1


def test_h15_series_filters_range_and_skips_bad_observations() -> None:
    payload = _archive(
        {
            "RIFLGFCY10_N.B": [
                ("2026-11-01", "9.99"),
                ("2026-12-15", ""),
                ("2026-12-16", "."),
                ("not-a-date", "8.88"),
                ("2026-12-17", "4.25"),
                ("2026-12-18", "4.30"),
            ]
        }
    )
    provider = _provider(payload)
    series = provider.time_series("US10Y", range_="5d", interval="1d")

    assert series.symbol == "US10Y"
    assert series.interval == "1day"
    assert series.source == "fed_h15_macro"
    assert [bar.datetime for bar in series.bars] == [
        "2026-12-17",
        "2026-12-18",
    ]
    assert all(bar.open == bar.close for bar in series.bars)
    assert series.meta["provider_series"] == "RIFLGFCY10_N.B"
    assert series.meta["range"] == "5d"
    assert series.meta["as_of"] == "2026-12-18"


def test_h15_series_skips_missing_sentinels() -> None:
    payload = _archive(
        {
            "RIFLGFCY10_N.B": [
                ("2026-12-15", "4.30"),
                ("2026-12-16", "4.99", "ND"),
                ("2026-12-17", "-9999"),
                ("2026-12-18", "4.25"),
            ]
        }
    )
    provider = _provider(payload)
    series = provider.time_series("US10Y", range_="5d", interval="1d")
    quote = provider.quote("US10Y")

    assert [bar.datetime for bar in series.bars] == [
        "2026-12-15",
        "2026-12-18",
    ]
    assert [bar.close for bar in series.bars] == pytest.approx([4.30, 4.25])
    assert quote.extra["as_of"] == "2026-12-18"
    assert quote.extra["previous_close"] == 4.30
    assert quote.price == 4.25
    assert quote.change == pytest.approx(-0.05)


def test_h15_negative_yield_is_valid() -> None:
    payload = _archive(
        {"RIFLGFCY10_N.B": [("2026-12-16", "-0.25"), ("2026-12-17", "-0.10")]}
    )
    provider = _provider(payload)
    quote = provider.quote("US10Y")
    series = provider.time_series("US10Y", range_="1mo", interval="1d")

    assert quote.price == -0.10
    assert quote.change == pytest.approx(0.15)
    assert quote.percent_change is None
    assert series.bars[-1].close == -0.10


def test_h15_series_mapping() -> None:
    assert MACRO_SYMBOLS["US2Y"].h15_series == "RIFLGFCY02_N.B"
    assert MACRO_SYMBOLS["US5Y"].h15_series == "RIFLGFCY05_N.B"
    assert MACRO_SYMBOLS["US10Y"].h15_series == "RIFLGFCY10_N.B"
    assert MACRO_SYMBOLS["US30Y"].h15_series == "RIFLGFCY30_N.B"
    assert MACRO_SYMBOLS["US13W"].h15_series == "RIFSGFSM03_N.B"
    assert MACRO_SYMBOLS["DXY"].h15_series is None
    assert "SPX" not in MACRO_SYMBOLS


def test_h15_rejects_bad_interval_before_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("H.15 should not be requested")

    provider = FedH15MacroProvider(client=_client(handler), today=lambda: TODAY)
    with pytest.raises(ValueError, match="daily"):
        provider.time_series("US10Y", interval="1h")


def test_h15_rejects_unsupported_symbol_before_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("H.15 should not be requested")

    provider = FedH15MacroProvider(client=_client(handler), today=lambda: TODAY)
    with pytest.raises(PriceError, match="no series"):
        provider.quote("DXY")


def test_h15_http_archive_and_xml_errors_are_safe() -> None:
    providers = [
        FedH15MacroProvider(
            client=_client(lambda request: httpx.Response(503)),
            today=lambda: TODAY,
        ),
        FedH15MacroProvider(
            client=_client(lambda request: httpx.Response(200, content=b"")),
            today=lambda: TODAY,
        ),
        FedH15MacroProvider(
            client=_client(lambda request: httpx.Response(200, content=b"notzip")),
            today=lambda: TODAY,
        ),
        FedH15MacroProvider(
            client=_client(
                lambda request: httpx.Response(200, content=_archive({}))
            ),
            today=lambda: TODAY,
        ),
    ]
    with pytest.raises(PriceError, match="503"):
        providers[0].quote("US10Y")
    with pytest.raises(PriceError, match="empty archive"):
        providers[1].quote("US10Y")
    with pytest.raises(PriceError, match="invalid zip"):
        providers[2].quote("US10Y")
    with pytest.raises(PriceError, match="unavailable"):
        providers[3].quote("US10Y")


def test_h15_rejects_missing_xml_member_and_unreadable_xml() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("other.xml", "<root/>")
    missing = FedH15MacroProvider(
        client=_client(
            lambda request: httpx.Response(200, content=buffer.getvalue())
        ),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="no H15_data.xml"):
        missing.quote("US10Y")

    bad_buffer = io.BytesIO()
    with zipfile.ZipFile(bad_buffer, "w") as archive:
        archive.writestr("H15_data.xml", "<broken")
    broken = FedH15MacroProvider(
        client=_client(
            lambda request: httpx.Response(200, content=bad_buffer.getvalue())
        ),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="unreadable XML"):
        broken.quote("US10Y")


def test_h15_rejects_no_observations_in_range() -> None:
    provider = _provider(
        _archive({"RIFLGFCY10_N.B": [("2025-01-02", "4.25")]})
    )
    with pytest.raises(PriceError, match="no observations"):
        provider.quote("US10Y")
