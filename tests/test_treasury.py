from __future__ import annotations

from datetime import date

import httpx
import pytest

from jarvis_ext.data.macro import MACRO_SYMBOLS
from jarvis_ext.data.price import PriceError
from jarvis_ext.data.treasury import TreasuryMacroProvider

TODAY = date(2026, 12, 19)


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://home.treasury.gov",
        transport=httpx.MockTransport(handler),
    )


def _yield_csv(rows: list[tuple[str, str, str, str, str]]) -> str:
    lines = ["Date,2 Yr,5 Yr,10 Yr,30 Yr"]
    lines.extend(",".join(row) for row in rows)
    return "\n".join(lines) + "\n"


def _bill_csv(rows: list[tuple[str, str]]) -> str:
    lines = ["Date,13 WEEKS BANK DISCOUNT"]
    lines.extend(",".join(row) for row in rows)
    return "\n".join(lines) + "\n"


def test_treasury_quote_parses_latest_previous_and_caches_year() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        assert (
            request.url.path
            == "/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rates.csv/2026/all"
        )
        assert request.url.params["type"] == "daily_treasury_yield_curve"
        assert request.url.params["field_tdr_date_value"] == "2026"
        assert request.url.params["_format"] == "csv"
        return httpx.Response(
            200,
            text=_yield_csv(
                [
                    ("12/17/2026", "3.70", "3.95", "4.25", "4.60"),
                    ("12/15/2026", "3.60", "3.85", "4.00", "4.50"),
                    ("12/16/2026", "3.65", "3.90", "4.10", "4.55"),
                ]
            ),
        )

    provider = TreasuryMacroProvider(
        client=_client(handler), today=lambda: TODAY
    )
    quote = provider.quote("US10Y")

    assert quote.symbol == "US10Y"
    assert quote.price == 4.25
    assert quote.source == "treasury_macro"
    assert quote.name == "10-year Treasury constant maturity"
    assert quote.change == pytest.approx(0.15)
    assert quote.percent_change == pytest.approx(3.6585, rel=1e-4)
    assert quote.extra["as_of"] == "2026-12-17"
    assert quote.extra["previous_close"] == 4.10
    assert quote.extra["provider_series"] == "10 Yr"
    assert quote.extra["provider_dataset"] == "daily_treasury_yield_curve"
    assert quote.extra["source_url"] == (
        "https://home.treasury.gov/resource-center/data-chart-center/"
        "interest-rates/TextView?type=daily_treasury_yield_curve"
    )
    assert quote.extra["kind"] == "yield"

    assert provider.quote("US5Y").price == 3.95
    assert len(calls) == 1


def test_treasury_series_crosses_years_sorts_and_uses_cached_years() -> None:
    rows = {
        2025: _yield_csv(
            [("12/31/2025", "3.50", "3.70", "4.20", "4.50")]
        ),
        2026: _yield_csv(
            [("01/02/2026", "3.55", "3.75", "4.30", "4.60")]
        ),
    }
    requested: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        year = int(request.url.path.split("/")[-2])
        requested.append(year)
        assert request.url.params["field_tdr_date_value"] == str(year)
        return httpx.Response(200, text=rows[year])

    provider = TreasuryMacroProvider(
        client=_client(handler), today=lambda: date(2026, 1, 3)
    )
    series = provider.time_series("US10Y", range_="5d", interval="1d")

    assert series.source == "treasury_macro"
    assert [bar.datetime for bar in series.bars] == [
        "2025-12-31",
        "2026-01-02",
    ]
    assert [bar.close for bar in series.bars] == [4.20, 4.30]
    assert sorted(requested) == [2025, 2026]

    quote = provider.quote("US10Y")
    assert quote.price == 4.30
    assert quote.change == pytest.approx(0.10)
    assert len(requested) == 2


def test_treasury_bill_uses_discount_column_and_distinct_label() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["type"] == "daily_treasury_bill_rates"
        return httpx.Response(
            200,
            text=_bill_csv(
                [
                    ("12/16/2026", "3.80"),
                    ("12/17/2026", "3.85"),
                ]
            ),
        )

    provider = TreasuryMacroProvider(
        client=_client(handler), today=lambda: TODAY
    )
    quote = provider.quote("US13W")

    assert quote.price == 3.85
    assert quote.change == pytest.approx(0.05)
    assert quote.name == "13-week Treasury bill, bank discount basis"
    assert quote.extra["provider_series"] == "13 WEEKS BANK DISCOUNT"
    assert quote.extra["provider_dataset"] == "daily_treasury_bill_rates"
    assert quote.extra["source_url"] == (
        "https://home.treasury.gov/resource-center/data-chart-center/"
        "interest-rates/TextView?type=daily_treasury_bill_rates"
    )
    assert quote.extra["tenor"] == "13w"


def test_treasury_series_skips_bad_rows_and_rejects_non_daily() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=(
                "Date,13 WEEKS BANK DISCOUNT\n"
                "12/16/2026,3.80\n"
                "12/17/2026,\n"
                "not-a-date,9.99\n"
                "12/18/2026,oops\n"
            ),
        )

    provider = TreasuryMacroProvider(
        client=_client(handler), today=lambda: TODAY
    )
    series = provider.time_series("US13W", range_="1mo", interval="1d")
    assert [bar.datetime for bar in series.bars] == ["2026-12-16"]
    assert series.bars[0].close == 3.80

    def unexpected(request: httpx.Request) -> httpx.Response:
        raise AssertionError("Treasury should not be requested")

    provider = TreasuryMacroProvider(
        client=_client(unexpected), today=lambda: TODAY
    )
    with pytest.raises(ValueError, match="daily"):
        provider.time_series("US10Y", interval="1h")
    with pytest.raises(PriceError, match="no series"):
        provider.quote("DXY")


def test_treasury_http_csv_and_header_errors() -> None:
    provider = TreasuryMacroProvider(
        client=_client(lambda request: httpx.Response(503)),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="503"):
        provider.quote("US10Y")

    provider = TreasuryMacroProvider(
        client=_client(lambda request: httpx.Response(200, text="")),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="empty response"):
        provider.quote("US10Y")

    provider = TreasuryMacroProvider(
        client=_client(
            lambda request: httpx.Response(200, text="date,value\n12/17/2026,4\n")
        ),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="unexpected CSV header"):
        provider.quote("US10Y")

    provider = TreasuryMacroProvider(
        client=_client(
            lambda request: httpx.Response(
                200,
                text=_yield_csv([("12/17/2026", "", "", "", "")]),
            )
        ),
        today=lambda: TODAY,
    )
    with pytest.raises(PriceError, match="no observations"):
        provider.quote("US10Y")


def test_treasury_mapping_is_official_and_fred_free() -> None:
    assert MACRO_SYMBOLS["US2Y"].treasury_column == "2 Yr"
    assert MACRO_SYMBOLS["US10Y"].treasury_column == "10 Yr"
    assert MACRO_SYMBOLS["US30Y"].treasury_dataset == "daily_treasury_yield_curve"
    assert MACRO_SYMBOLS["US13W"].treasury_column == "13 WEEKS BANK DISCOUNT"
    assert "SPX" not in MACRO_SYMBOLS
