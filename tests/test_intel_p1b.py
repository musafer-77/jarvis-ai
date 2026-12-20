from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.data.macro import MACRO_SYMBOLS
from jarvis_ext.data.price import PriceBar, PriceError, PriceSeries
from jarvis_ext.intel.config import IntelGoldConfig, load_intel_gold_config
from jarvis_ext.intel.errors import IntelCacheError, IntelProviderError
from jarvis_ext.intel.gold.cross_currency import (
    EcbFxProvider,
    EcbFxSnapshot,
    FxRatePoint,
    GoldCrossCurrencyProvider,
    apply_cross_currency_staleness,
    convert_gold_price,
    error_cross_currency,
    pair_orientation,
    parse_ecb_csv,
)
from jarvis_ext.intel.gold.drivers import (
    MarketDriversProvider,
    error_drivers,
    pearson_correlation,
)
from jarvis_ext.intel.gold.format import render_gold_text
from jarvis_ext.intel.gold.service import (
    MISSING_CB_WARNING,
    MISSING_CROSS_WARNING,
    MISSING_DRIVERS_WARNING,
    GoldContextService,
)
from jarvis_ext.intel.paths import (
    default_cross_currency_cache_path,
    default_drivers_cache_path,
)
from jarvis_ext.intel.store import (
    load_cross_currency,
    load_drivers,
    save_cb_reserves,
    save_cross_currency,
    save_drivers,
)
from jarvis_ext.intel.types import (
    CB_RESERVES_INDICATOR,
    CB_RESERVES_METHODOLOGY_VERSION,
    CROSS_CURRENCY_METHODOLOGY_VERSION,
    DRIVERS_METHODOLOGY_VERSION,
    ECB_EXR_LICENSE_NOTE,
    ECB_EXR_SOURCE,
    ECB_EXR_SOURCE_URL,
    IMF_IRFCL_SOURCE,
    IMF_IRFCL_SOURCE_URL,
    TARGET_CURRENCIES,
    CbHolder,
    CbReserves,
    DataState,
    GoldContextReport,
    Provenance,
)
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.render import render_dashboard

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "jarvis.toml"
NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
NOW_TEXT = NOW.isoformat(timespec="seconds")
START = date(2026, 11, 15)


def _cb_section() -> CbReserves:
    return CbReserves(
        as_of_month="2026-11",
        indicator=CB_RESERVES_INDICATOR,
        value_is_ounces=True,
        total_tonnes=10.0,
        holders_count=1,
        top_holders=(
            CbHolder(
                iso3="USA",
                name="United States",
                tonnes=10.0,
                pct_of_reserves=5.0,
                as_of_month="2026-11",
                pct_as_of_month="2026-11",
            ),
        ),
        top_buyers_12m=(),
        top_sellers_12m=(),
        state=DataState.OK,
        source=IMF_IRFCL_SOURCE,
        source_url=IMF_IRFCL_SOURCE_URL,
        fetched_at=NOW_TEXT,
        methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
    )


class _FakeCbProvider:
    def __init__(self, section: CbReserves | None = None) -> None:
        self.section = section or _cb_section()

    def fetch(self) -> CbReserves:
        return self.section


def _fx_snapshot(
    fx_date: str | None = None,
    rates: dict[str, float] | None = None,
) -> EcbFxSnapshot:
    if fx_date is None:
        fx_date = (START + timedelta(days=31)).isoformat()
    values = rates or {
        "USD": 1.07,
        "EUR": 1.0,
        "GBP": 0.86,
        "JPY": 165.0,
        "CNY": 7.7,
        "INR": 95.0,
        "CHF": 0.95,
    }
    points = tuple(
        FxRatePoint(currency=currency, date=fx_date, rate_per_eur=rate)
        for currency, rate in sorted(values.items())
    )
    return EcbFxSnapshot(
        points=points,
        fetched_at=NOW_TEXT,
        source=ECB_EXR_SOURCE,
        source_url=ECB_EXR_SOURCE_URL,
    )


class _FakeFxProvider:
    def __init__(self, snapshot: EcbFxSnapshot | None = None) -> None:
        self.snapshot = snapshot or _fx_snapshot()

    def fetch(self) -> EcbFxSnapshot:
        return self.snapshot

    def close(self) -> None:
        pass


def _series(
    symbol: str,
    closes: list[float],
    *,
    source: str = "twelve_data",
) -> PriceSeries:
    return PriceSeries(
        symbol=symbol,
        interval="1day",
        source=source,
        fetched_at=NOW_TEXT,
        bars=tuple(
            PriceBar(
                datetime=(START + timedelta(days=index)).isoformat(),
                open=close,
                high=close,
                low=close,
                close=close,
            )
            for index, close in enumerate(closes)
        ),
    )


def _closes(base: float, returns: list[float]) -> list[float]:
    values = [base]
    for change in returns:
        values.append(values[-1] * (1.0 + change))
    return values


def _returns() -> list[float]:
    return [0.01 if index % 2 == 0 else -0.004 for index in range(31)]


class _FakePriceProvider:
    def __init__(
        self,
        series: dict[str, PriceSeries] | None = None,
        *,
        failures: set[str] | None = None,
    ) -> None:
        self._series = series or {
            "XAU/USD": _series("XAU/USD", _closes(2000.0, _returns())),
            "XAG/USD": _series("XAG/USD", _closes(25.0, _returns())),
        }
        self._failures = failures or set()
        self.calls: list[tuple[str, str, int]] = []

    def time_series(
        self,
        symbol: str,
        *,
        interval: str = "1day",
        outputsize: int = 24,
    ) -> PriceSeries:
        self.calls.append((symbol, interval, outputsize))
        if symbol in self._failures:
            raise PriceError(f"{symbol} is unavailable")
        if symbol not in self._series:
            raise PriceError(f"no series for {symbol}")
        return self._series[symbol]

    def close(self) -> None:
        pass


class _FakeMacroProvider:
    def __init__(
        self,
        *,
        failures: set[str] | None = None,
        inverse: set[str] | None = None,
    ) -> None:
        self._failures = failures or set()
        self._inverse = inverse or set()
        self.calls: list[tuple[str, str, str]] = []

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        self.calls.append((key, range_, interval))
        if key in self._failures:
            raise PriceError(f"{key} is unavailable")
        returns = _returns()
        if key in self._inverse:
            returns = [-change for change in returns]
        if key == "DXY":
            source = "yahoo_macro"
        elif key == "OIL":
            source = "eia_macro"
        else:
            source = "fed_h15_macro"
        return _series(key, _closes(100.0, returns), source=source)

    def close(self) -> None:
        pass


def _cross_entries(
    now: datetime = NOW,
    snapshot: EcbFxSnapshot | None = None,
    price_provider: _FakePriceProvider | None = None,
) -> tuple:
    provider = GoldCrossCurrencyProvider(
        fx_provider=_FakeFxProvider(snapshot),
        price_provider=price_provider or _FakePriceProvider(),
        now=lambda: now,
    )
    return provider.fetch()


def _driver_entries(
    now: datetime = NOW,
    price_provider: _FakePriceProvider | None = None,
    macro_provider: _FakeMacroProvider | None = None,
) -> tuple:
    provider = MarketDriversProvider(
        price_provider=price_provider or _FakePriceProvider(),
        macro_provider=macro_provider or _FakeMacroProvider(),
        now=lambda: now,
    )
    return provider.fetch()


class _FakeCrossProvider:
    def __init__(self, entries: tuple | None = None) -> None:
        self.entries = entries or _cross_entries()

    def fetch(self) -> tuple:
        return self.entries

    def close(self) -> None:
        pass


class _FakeDriversProvider:
    def __init__(self, entries: tuple | None = None) -> None:
        self.entries = entries or _driver_entries()

    def fetch(self) -> tuple:
        return self.entries

    def close(self) -> None:
        pass


def test_p1b_config_flags_defaults_custom_and_invalid(tmp_path: Path) -> None:
    repo_config = load_intel_gold_config(CONFIG_PATH)
    assert repo_config.cross_currency is True
    assert repo_config.drivers is True
    assert IntelGoldConfig().cross_currency is True
    assert IntelGoldConfig().drivers is True

    config = tmp_path / "jarvis.toml"
    config.write_text(
        "[intel.gold]\ncross_currency = false\ndrivers = false\n",
        encoding="utf-8",
    )
    loaded = load_intel_gold_config(config)
    assert loaded.cross_currency is False
    assert loaded.drivers is False

    for text in (
        '[intel.gold]\ncross_currency = "yes"\n',
        "[intel.gold]\ndrivers = 1\n",
        "[intel.gold]\ncross_currency = false\ndrivers = false\n"
        "enabled = true\nunknown = 1\n",
    ):
        config.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            load_intel_gold_config(config)


def test_p1b_cache_paths_round_trip_and_error_refusal(tmp_path: Path) -> None:
    cross = _cross_entries()
    drivers = _driver_entries()
    cross_path = tmp_path / "intel" / "cross_currency.json"
    drivers_path = tmp_path / "intel" / "drivers.json"

    saved_cross = save_cross_currency(cross, cross_path)
    saved_drivers = save_drivers(drivers, drivers_path)
    assert saved_cross == cross_path
    assert saved_drivers == drivers_path
    assert load_cross_currency(cross_path) == cross
    assert load_drivers(drivers_path) == drivers

    raw_cross = json.loads(cross_path.read_text(encoding="utf-8"))
    raw_drivers = json.loads(drivers_path.read_text(encoding="utf-8"))
    assert raw_cross["version"] == 1
    assert raw_cross["cross_currency"][0]["state"] == "ok"
    assert raw_cross["cross_currency"][0]["methodology_version"] == (
        CROSS_CURRENCY_METHODOLOGY_VERSION
    )
    assert raw_drivers["version"] == 1
    assert raw_drivers["drivers"][0]["state"] == "ok"
    assert raw_drivers["drivers"][0]["methodology_version"] == (
        DRIVERS_METHODOLOGY_VERSION
    )

    assert default_cross_currency_cache_path(tmp_path).name == "cross_currency.json"
    assert default_drivers_cache_path(tmp_path).name == "drivers.json"

    with pytest.raises(IntelCacheError, match="refusing"):
        save_cross_currency(
            error_cross_currency("boom", fetched_at=NOW),
            tmp_path / "bad-cross.json",
        )
    with pytest.raises(IntelCacheError, match="refusing"):
        save_drivers(
            error_drivers("boom", fetched_at=NOW),
            tmp_path / "bad-drivers.json",
        )
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{bad", encoding="utf-8")
    with pytest.raises(IntelCacheError, match="could not be read"):
        load_cross_currency(corrupt)
    with pytest.raises(IntelCacheError, match="could not be read"):
        load_drivers(corrupt)


def _ecb_csv() -> str:
    header = (
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,"
        "TIME_PERIOD,OBS_VALUE,OBS_STATUS"
    )
    rows = [
        "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-12-16,1.0704,A",
        "EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-12-16,0.8600,A",
        "EXR.D.JPY.EUR.SP00.A,D,JPY,EUR,SP00,A,2026-12-16,165.10,A",
        "EXR.D.CNY.EUR.SP00.A,D,CNY,EUR,SP00,A,2026-12-16,7.7000,A",
        "EXR.D.INR.EUR.SP00.A,D,INR,EUR,SP00,A,2026-12-16,95.0000,A",
        "EXR.D.CHF.EUR.SP00.A,D,CHF,EUR,SP00,A,2026-12-16,0.9500,A",
        "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-12-15,,A",
        "EXR.D.CAD.EUR.SP00.A,D,CAD,EUR,SP00,A,2026-12-16,1.5000,A",
        "EXR.M.USD.EUR.SP00.A,M,USD,EUR,SP00,A,2026-12-31,1.0800,A",
    ]
    return "\n".join([header, *rows]) + "\n"


def test_ecb_csv_parser_and_provider_bounds() -> None:
    points = parse_ecb_csv(_ecb_csv())
    assert {point.currency for point in points} == {
        "USD",
        "GBP",
        "JPY",
        "CNY",
        "INR",
        "CHF",
    }
    assert all(point.date == "2026-12-16" for point in points)
    usd = next(point.rate_per_eur for point in points if point.currency == "USD")
    assert usd == 1.0704

    with pytest.raises(IntelProviderError, match="empty"):
        parse_ecb_csv("")
    with pytest.raises(IntelProviderError, match="header"):
        parse_ecb_csv("date,value\n2026-12-16,1.0\n")
    with pytest.raises(IntelProviderError, match="no usable"):
        parse_ecb_csv(
            "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,"
            "TIME_PERIOD,OBS_VALUE\n"
        )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "data-api.ecb.europa.eu"
        assert request.url.path.endswith(
            "/EXR/D.USD+GBP+JPY+CNY+INR+CHF.EUR.SP00.A"
        )
        assert request.url.params["format"] == "csvdata"
        assert request.url.params["startPeriod"] == "2026-12-03"
        return httpx.Response(
            200,
            headers={"content-type": "text/csv"},
            content=_ecb_csv().encode("utf-8"),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = EcbFxProvider(client=client, now=lambda: NOW)
    snapshot = provider.fetch()
    assert snapshot.source == ECB_EXR_SOURCE
    assert snapshot.source_url == ECB_EXR_SOURCE_URL
    assert len(snapshot.points) == 6
    provider.close()

    for response in (
        httpx.Response(503),
        httpx.Response(200, headers={"content-type": "text/html"}, text="<html/>"),
        httpx.Response(
            200,
            headers={"content-type": "text/csv"},
            content=b"x" * 5000,
        ),
    ):
        client = httpx.Client(
            transport=httpx.MockTransport(
                lambda request, response=response: response
            )
        )
        provider = EcbFxProvider(
            client=client,
            max_response_bytes=1024,
            now=lambda: NOW,
        )
        with pytest.raises(IntelProviderError):
            provider.fetch()
        provider.close()


def test_cross_currency_formula_and_orientation() -> None:
    assert pair_orientation("EUR") == ("EUR/USD", "divide")
    assert pair_orientation("GBP") == ("GBP/USD", "divide")
    assert pair_orientation("JPY") == ("USD/JPY", "multiply")
    assert pair_orientation("CNY") == ("USD/CNY", "multiply")
    assert pair_orientation("INR") == ("USD/INR", "multiply")
    assert pair_orientation("CHF") == ("USD/CHF", "multiply")
    assert convert_gold_price(2000.0, 1.07, "divide") == pytest.approx(
        1869.1588785
    )
    assert convert_gold_price(2000.0, 154.205607, "multiply") == pytest.approx(
        308411.214
    )
    for gold, fx, orientation in (
        (0.0, 1.07, "divide"),
        (-1.0, 1.07, "multiply"),
        (2000.0, 0.0, "divide"),
        (2000.0, -1.0, "multiply"),
        (2000.0, float("nan"), "multiply"),
        (2000.0, float("inf"), "divide"),
        (2000.0, 1.07, "other"),
    ):
        with pytest.raises(ValueError):
            convert_gold_price(gold, fx, orientation)


def test_cross_currency_provider_converts_fixture_and_staleness() -> None:
    entries = _cross_entries()
    assert tuple(entry.currency for entry in entries) == TARGET_CURRENCIES
    by_currency = {entry.currency: entry for entry in entries}
    gold = _closes(2000.0, _returns())[-1]
    assert by_currency["EUR"].value == pytest.approx(
        round(gold / 1.07, 2), abs=0.01
    )
    assert by_currency["GBP"].value == pytest.approx(
        round(gold / (1.07 / 0.86), 2), abs=0.01
    )
    assert by_currency["JPY"].value == pytest.approx(
        round(gold * (165.0 / 1.07), 2), abs=0.01
    )
    assert by_currency["CHF"].value == pytest.approx(
        round(gold * (0.95 / 1.07), 2), abs=0.01
    )
    assert all(entry.state is DataState.OK for entry in entries)
    assert all(
        entry.gold_date == (START + timedelta(days=31)).isoformat()
        for entry in entries
    )
    assert all(entry.fx_date == "2026-12-16" for entry in entries)
    assert all(
        entry.methodology_version == CROSS_CURRENCY_METHODOLOGY_VERSION
        for entry in entries
    )
    assert by_currency["EUR"].fx_source == ECB_EXR_SOURCE
    assert by_currency["EUR"].fx_source_url == ECB_EXR_SOURCE_URL

    not_stale = apply_cross_currency_staleness(
        entries,
        now=datetime(2026, 12, 19, 9, tzinfo=timezone.utc),
    )
    assert all(entry.state is DataState.OK for entry in not_stale)
    stale = apply_cross_currency_staleness(
        entries,
        now=datetime(2026, 12, 20, 9, tzinfo=timezone.utc),
    )
    assert all(entry.state is DataState.STALE for entry in stale)
    assert all("FX date" in entry.warnings[0] for entry in stale)
    assert all(entry.value is not None for entry in stale)


def test_cross_currency_pairs_only_common_gold_and_fx_dates() -> None:
    gold_date = (START + timedelta(days=31)).isoformat()
    snapshot = _fx_snapshot()
    newer = EcbFxSnapshot(
        points=snapshot.points
        + tuple(
            FxRatePoint(currency=currency, date="2026-12-17", rate_per_eur=rate)
            for currency, rate in (
                ("USD", 2.0),
                ("EUR", 1.0),
                ("GBP", 2.0),
                ("JPY", 2.0),
                ("CNY", 2.0),
                ("INR", 2.0),
                ("CHF", 2.0),
            )
        ),
        fetched_at=snapshot.fetched_at,
        source=snapshot.source,
        source_url=snapshot.source_url,
    )
    entries = _cross_entries(snapshot=newer)
    assert all(entry.state is DataState.OK for entry in entries)
    assert all(entry.gold_date == gold_date for entry in entries)
    assert all(entry.fx_date == gold_date for entry in entries)
    gold = _closes(2000.0, _returns())[-1]
    by_currency = {entry.currency: entry for entry in entries}
    assert by_currency["JPY"].value == pytest.approx(
        round(gold * (165.0 / 1.07), 2), abs=0.01
    )
    assert by_currency["JPY"].fx_rate == pytest.approx(165.0 / 1.07, abs=1e-6)


def test_cross_currency_missing_currency_and_error_entries() -> None:
    snapshot = _fx_snapshot(
        rates={
            "USD": 1.07,
            "EUR": 1.0,
            "JPY": 165.0,
            "CNY": 7.7,
            "INR": 95.0,
            "CHF": 0.95,
        }
    )
    entries = _cross_entries(snapshot=snapshot)
    by_currency = {entry.currency: entry for entry in entries}
    assert by_currency["GBP"].state is DataState.MISSING
    assert by_currency["GBP"].value is None
    assert by_currency["GBP"].fx_rate is None
    assert by_currency["GBP"].warnings
    assert by_currency["EUR"].state is DataState.OK

    failed_gold = _FakePriceProvider(failures={"XAU/USD"})
    errors = _cross_entries(price_provider=failed_gold)
    assert len(errors) == len(TARGET_CURRENCIES)
    assert all(entry.state is DataState.ERROR for entry in errors)
    assert all(entry.value is None for entry in errors)
    assert all("unavailable" in entry.warnings[0] for entry in errors)


def test_drivers_correlations_change_percent_and_optional_silver() -> None:
    provider = _FakePriceProvider()
    macro = _FakeMacroProvider(inverse={"OIL"})
    drivers = _driver_entries(price_provider=provider, macro_provider=macro)
    by_symbol = {driver.symbol: driver for driver in drivers}
    assert tuple(by_symbol) == ("DXY", "US10Y", "OIL", "XAG/USD")
    for driver in drivers:
        assert driver.state is DataState.OK
        assert driver.observations == 30
        assert driver.as_of == (START + timedelta(days=31)).isoformat()
        assert -1.0 <= driver.correlation_30d <= 1.0
    assert by_symbol["DXY"].correlation_30d == pytest.approx(1.0, abs=1e-4)
    assert by_symbol["OIL"].correlation_30d == pytest.approx(-1.0, abs=1e-4)
    expected_change = _returns()[-1] * 100.0
    assert by_symbol["DXY"].change_pct == pytest.approx(expected_change, abs=1e-3)
    assert macro.calls and all(call[1] == "3mo" for call in macro.calls)
    assert all(call[2] == "1d" for call in macro.calls)
    assert all(call[1] == "1day" for call in provider.calls)
    assert any(call[0] == "XAU/USD" for call in provider.calls)
    assert any(call[0] == "XAG/USD" for call in provider.calls)

    no_silver = _driver_entries(
        price_provider=_FakePriceProvider(failures={"XAG/USD"}),
    )
    assert tuple(driver.symbol for driver in no_silver) == (
        "DXY",
        "US10Y",
        "OIL",
    )


def test_drivers_prefer_series_source_url_metadata() -> None:
    class SourceUrlMacro(_FakeMacroProvider):
        def time_series(
            self,
            key: str,
            *,
            range_: str = "5d",
            interval: str = "1d",
        ) -> PriceSeries:
            series = super().time_series(
                key, range_=range_, interval=interval
            )
            if key == "US10Y":
                return replace(
                    series,
                    meta={
                        "source_url": (
                            "https://home.treasury.gov/resource-center/"
                            "data-chart-center/interest-rates/"
                        )
                    },
                )
            return series

    drivers = _driver_entries(macro_provider=SourceUrlMacro())
    by_symbol = {driver.symbol: driver for driver in drivers}
    assert by_symbol["US10Y"].source == "fed_h15_macro"
    assert by_symbol["US10Y"].source_url == (
        "https://home.treasury.gov/resource-center/"
        "data-chart-center/interest-rates/"
    )
    assert by_symbol["OIL"].source_url == "https://www.eia.gov/opendata/"
    assert "SPX" not in by_symbol


def test_drivers_insufficient_history_and_degradation() -> None:
    insufficient = _FakePriceProvider(
        series={
            "XAU/USD": _series("XAU/USD", _closes(2000.0, _returns()[:29])),
            "XAG/USD": _series("XAG/USD", _closes(25.0, _returns()[:29])),
        }
    )
    drivers = _driver_entries(price_provider=insufficient)
    assert all(
        driver.state is DataState.INSUFFICIENT_HISTORY for driver in drivers
    )
    assert all(driver.correlation_30d is None for driver in drivers)
    assert all(driver.observations is None for driver in drivers)
    assert all("Fewer than 30" in driver.warnings[0] for driver in drivers)
    assert all(driver.as_of is not None for driver in drivers)

    degraded = _driver_entries(
        macro_provider=_FakeMacroProvider(failures={"OIL"}),
    )
    by_symbol = {driver.symbol: driver for driver in degraded}
    assert by_symbol["OIL"].state is DataState.ERROR
    assert by_symbol["OIL"].value is None
    assert by_symbol["DXY"].state is DataState.OK

    gold_error = _driver_entries(
        price_provider=_FakePriceProvider(failures={"XAU/USD"}),
    )
    assert len(gold_error) == 3
    assert all(driver.state is DataState.ERROR for driver in gold_error)
    assert all(driver.value is None for driver in gold_error)

    class FlatMacroProvider(_FakeMacroProvider):
        def time_series(
            self,
            key: str,
            *,
            range_: str = "5d",
            interval: str = "1d",
        ) -> PriceSeries:
            self.calls.append((key, range_, interval))
            if key == "DXY":
                return _series(key, [100.0] * 32, source="yahoo_macro")
            return super().time_series(key, range_=range_, interval=interval)

    flat = _driver_entries(macro_provider=FlatMacroProvider())
    flat_by_symbol = {driver.symbol: driver for driver in flat}
    assert flat_by_symbol["DXY"].state is DataState.ERROR
    assert flat_by_symbol["DXY"].correlation_30d is None
    assert "zero variance" in flat_by_symbol["DXY"].warnings[0]


def test_pearson_correlation_and_provider_validation() -> None:
    assert pearson_correlation(
        [1.0, 2.0, 3.0], [2.0, 4.0, 6.0]
    ) == pytest.approx(1.0)
    assert pearson_correlation(
        [1.0, 2.0, 3.0], [3.0, 2.0, 1.0]
    ) == pytest.approx(-1.0)
    with pytest.raises(ValueError, match="zero variance"):
        pearson_correlation([1.0, 1.0], [2.0, 3.0])
    with pytest.raises(ValueError):
        pearson_correlation([1.0], [1.0])
    with pytest.raises(ValueError):
        pearson_correlation([1.0, 2.0], [1.0])

    with pytest.raises(ValueError):
        GoldCrossCurrencyProvider(
            fx_provider=_FakeFxProvider(),
            price_provider=_FakePriceProvider(),
            gold_outputsize=0,
        )
    with pytest.raises(ValueError):
        MarketDriversProvider(
            price_provider=_FakePriceProvider(),
            macro_provider=_FakeMacroProvider(),
            outputsize=0,
        )
    with pytest.raises(ValueError):
        EcbFxProvider(timeout_seconds=0)
    with pytest.raises(ValueError):
        EcbFxProvider(max_response_bytes=10)
    with pytest.raises(ValueError):
        apply_cross_currency_staleness(
            _cross_entries(),
            now=NOW,
            stale_after_days=0,
        )


def test_service_merges_sections_sources_and_cache_reads(tmp_path: Path) -> None:
    service = GoldContextService(
        provider=_FakeCbProvider(),
        include_cross_currency=True,
        cross_currency_provider=_FakeCrossProvider(),
        include_drivers=True,
        drivers_provider=_FakeDriversProvider(),
        now=lambda: NOW,
    )
    report = service.build(refresh=True)
    assert report.cb_reserves is not None
    assert report.cb_reserves.state is DataState.OK
    assert len(report.cross_currency) == len(TARGET_CURRENCIES)
    assert len(report.drivers) == 4
    assert report.provenance.state is DataState.OK
    names = {source.name for source in report.provenance.sources}
    assert IMF_IRFCL_SOURCE in names
    assert ECB_EXR_SOURCE in names
    assert "twelve_data" in names
    assert "fed_h15_macro" in names
    assert "eia_macro" in names
    assert "yahoo_macro" in names
    assert ECB_EXR_LICENSE_NOTE in {
        source.license_note for source in report.provenance.sources
    }
    payload = report.to_dict()
    assert len(payload["cross_currency"]) == 6
    assert len(payload["drivers"]) == 4

    cache_dir = tmp_path / "intel"
    cb_path = cache_dir / "cb_reserves.json"
    cross_path = cache_dir / "cross_currency.json"
    drivers_path = cache_dir / "drivers.json"
    assert report.cb_reserves is not None
    save_cb_reserves(report.cb_reserves, cb_path)
    save_cross_currency(report.cross_currency, cross_path)
    save_drivers(report.drivers, drivers_path)
    cached = GoldContextService(
        cb_reserves_path=cb_path,
        include_cross_currency=True,
        cross_currency_path=cross_path,
        include_drivers=True,
        drivers_path=drivers_path,
        now=lambda: datetime(2026, 12, 20, 9, tzinfo=timezone.utc),
    ).build()
    assert cached.cb_reserves is not None
    assert cached.cb_reserves.state is DataState.OK
    assert cached.cross_currency
    assert all(entry.state is DataState.STALE for entry in cached.cross_currency)
    assert tuple(cached.drivers) == report.drivers


def test_service_degrades_sections_and_reports_missing(tmp_path: Path) -> None:
    class FailingCross:
        def fetch(self) -> tuple:
            raise RuntimeError("Bearer secret-token")

    report = GoldContextService(
        provider=_FakeCbProvider(),
        include_cross_currency=True,
        cross_currency_provider=FailingCross(),
        include_drivers=True,
        drivers_provider=_FakeDriversProvider(),
        now=lambda: NOW,
    ).build(refresh=True)
    assert report.cb_reserves is not None
    assert report.cb_reserves.state is DataState.OK
    assert all(entry.state is DataState.ERROR for entry in report.cross_currency)
    assert all(entry.value is None for entry in report.cross_currency)
    assert len(report.drivers) == 4
    assert report.provenance.state is DataState.OK
    assert any("Bearer ***" in warning for warning in report.provenance.warnings)
    assert not any(
        "secret-token" in warning for warning in report.provenance.warnings
    )

    report = GoldContextService(
        provider=None,
        cb_reserves_path=tmp_path / "does-not-exist-cb.json",
        include_cross_currency=True,
        cross_currency_path=tmp_path / "does-not-exist-cross.json",
        include_drivers=True,
        drivers_path=tmp_path / "does-not-exist-drivers.json",
        now=lambda: NOW,
    ).build(refresh=False)
    assert report.cross_currency == ()
    assert report.drivers == ()
    assert MISSING_CROSS_WARNING in report.provenance.warnings
    assert MISSING_DRIVERS_WARNING in report.provenance.warnings
    assert MISSING_CB_WARNING in report.provenance.warnings


def test_service_rejects_invalid_flags() -> None:
    with pytest.raises(ValueError):
        GoldContextService(include_cross_currency=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        GoldContextService(include_drivers="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        GoldContextService(include_cb_reserves=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        GoldContextService(fx_stale_after_days=0)


def test_render_gold_text_includes_cross_currency_and_drivers() -> None:
    report = GoldContextService(
        provider=_FakeCbProvider(),
        include_cross_currency=True,
        cross_currency_provider=_FakeCrossProvider(),
        include_drivers=True,
        drivers_provider=_FakeDriversProvider(),
        now=lambda: NOW,
    ).build(refresh=True)
    text = render_gold_text(report)
    gold = _closes(2000.0, _returns())[-1]
    eur_value = f"{round(gold / 1.07, 2):,.2f}"
    assert "Cross-currency gold (daily; ECB reference FX)" in text
    assert f"XAU/EUR: {eur_value}" in text
    assert "Gold market drivers (30 paired daily return observations)" in text
    assert "DXY (US Dollar Index proxy)" in text
    assert "corr_30d" in text
    assert "not causation" in text
    assert "Context only; not a decision input." in text

    error_report = GoldContextService(
        provider=_FakeCbProvider(),
        include_cross_currency=True,
        cross_currency_provider=_FakeCrossProvider(
            entries=error_cross_currency("down", fetched_at=NOW)
        ),
        now=lambda: NOW,
    ).build(refresh=True)
    error_text = render_gold_text(error_report)
    assert "state error (no numeric values)" in error_text
    assert eur_value not in error_text

    missing_report = GoldContextReport(
        as_of=NOW_TEXT,
        methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
        cb_reserves=_cb_section(),
        provenance=Provenance(
            sources=(),
            state=DataState.OK,
            warnings=(MISSING_CROSS_WARNING, MISSING_DRIVERS_WARNING),
        ),
    )
    missing_text = render_gold_text(missing_report)
    assert "Cross-currency gold (daily): missing" in missing_text
    assert "Gold market drivers (30-observation correlations): missing" in missing_text


def test_macro_mapping_for_oil_and_removed_spx() -> None:
    assert MACRO_SYMBOLS["OIL"].eia_series == "PET.RWTC.D"
    assert MACRO_SYMBOLS["OIL"].yahoo_symbol is None
    assert "SPX" not in MACRO_SYMBOLS
    assert MACRO_SYMBOLS["US10Y"].h15_series == "RIFLGFCY10_N.B"
    assert MACRO_SYMBOLS["US10Y"].treasury_column == "10 Yr"


def test_cli_refreshes_and_saves_all_sections(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    real_service = gold_package.GoldContextService
    monkeypatch.setattr(
        gold_package,
        "GoldContextService",
        lambda **kwargs: real_service(now=lambda: NOW, **kwargs),
    )

    cache_dir = tmp_path / "cache"
    config = tmp_path / "jarvis.toml"
    config.write_text(
        f'[intel.gold]\ncache_dir = "{cache_dir.as_posix()}"\n'
        "cross_currency = true\ndrivers = true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    monkeypatch.delenv("JARVIS_INTEL_CACHE_DIR", raising=False)

    created: dict[str, object] = {}
    closed: list[str] = []

    class FakeImf:
        def __init__(self, **kwargs: object) -> None:
            pass

        def fetch(self) -> CbReserves:
            return _cb_section()

        def close(self) -> None:
            closed.append("cb")

    class FakeCross:
        def __init__(self, **kwargs: object) -> None:
            created["cross_kwargs"] = kwargs

        def fetch(self) -> tuple:
            return _cross_entries()

        def close(self) -> None:
            closed.append("cross")

    class FakeDrivers:
        def __init__(self, **kwargs: object) -> None:
            pass

        def fetch(self) -> tuple:
            return _driver_entries()

        def close(self) -> None:
            closed.append("drivers")

    monkeypatch.setattr(gold_package, "ImfIrfclProvider", FakeImf)
    monkeypatch.setattr(
        gold_package,
        "build_cross_currency_provider",
        lambda **kwargs: FakeCross(**kwargs),
    )
    monkeypatch.setattr(
        gold_package,
        "build_drivers_provider",
        lambda **kwargs: FakeDrivers(**kwargs),
    )

    code = main(["intel", "gold", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["cb_reserves"]["state"] == "ok"
    assert len(payload["cross_currency"]) == 6
    assert payload["cross_currency"][0]["state"] == "ok"
    assert len(payload["drivers"]) == 4
    assert payload["drivers"][0]["state"] == "ok"
    assert payload["saved_path"] == str(cache_dir.resolve() / "cb_reserves.json")
    assert payload["saved_paths"]["cross_currency"] == str(
        cache_dir.resolve() / "cross_currency.json"
    )
    assert payload["saved_paths"]["drivers"] == str(
        cache_dir.resolve() / "drivers.json"
    )
    assert "saved central-bank reserves" in captured.err
    assert "saved cross-currency gold context" in captured.err
    assert "saved gold market drivers" in captured.err
    assert created["cross_kwargs"]["timeout_seconds"] == 20.0
    assert sorted(closed) == ["cb", "cross", "drivers"]
    assert load_cross_currency(cache_dir / "cross_currency.json")
    assert load_drivers(cache_dir / "drivers.json")

    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Central-bank reserves (IMF IRFCL)" in captured.out
    assert "Cross-currency gold (daily; ECB reference FX)" in captured.out
    assert "Gold market drivers (30 paired daily return observations)" in captured.out


def test_cli_allows_cross_only_and_rejects_all_disabled(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    cache_dir = tmp_path / "cache"
    config = tmp_path / "jarvis.toml"
    config.write_text(
        f'[intel.gold]\ncache_dir = "{cache_dir.as_posix()}"\n'
        "cb_reserves = false\ncross_currency = true\ndrivers = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    monkeypatch.delenv("JARVIS_INTEL_CACHE_DIR", raising=False)
    monkeypatch.setattr(
        gold_package,
        "build_cross_currency_provider",
        lambda **kwargs: _FakeCrossProvider(),
    )

    code = main(["intel", "gold", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["methodology_version"] == CROSS_CURRENCY_METHODOLOGY_VERSION
    assert payload["cb_reserves"] is None
    assert len(payload["cross_currency"]) == 6
    assert payload["drivers"] == []
    assert payload["saved_path"] is None
    assert payload["saved_paths"]["cross_currency"] == str(
        cache_dir.resolve() / "cross_currency.json"
    )
    assert not (cache_dir / "cb_reserves.json").exists()

    disabled = tmp_path / "disabled.toml"
    disabled.write_text(
        "[intel.gold]\nenabled = true\n"
        "cb_reserves = false\ncross_currency = false\ndrivers = false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(disabled))
    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 1
    assert "disabled" in captured.err


def _dashboard(**overrides: object):
    defaults: dict[str, object] = {
        "config_path": CONFIG_PATH,
        "now": lambda: NOW,
        "task_loader": lambda: (),
        "activity_loader": lambda: (),
        "explanation_loader": lambda: None,
        "cot_loader": lambda: None,
    }
    defaults.update(overrides)
    return load_dashboard(**defaults)


def test_dashboard_loads_cross_currency_and_drivers_read_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    save_cb_reserves(_cb_section(), cache_dir / "cb_reserves.json")
    save_cross_currency(_cross_entries(), cache_dir / "cross_currency.json")
    save_drivers(_driver_entries(), cache_dir / "drivers.json")

    data = _dashboard()
    assert data.cb_reserves is not None
    assert len(data.cross_currency) == 6
    assert len(data.drivers) == 4
    assert all(entry.state is DataState.OK for entry in data.cross_currency)
    payload = data.to_dict()
    assert len(payload["cross_currency"]) == 6
    assert len(payload["drivers"]) == 4
    text = render_dashboard(data)
    assert "Cross-currency gold (daily)" in text
    assert "XAU/EUR" in text
    assert "Gold market drivers" in text
    assert "US Dollar Index proxy" in text
    assert "not causation" in text

    later = datetime(2026, 12, 20, 9, tzinfo=timezone.utc)
    stale = _dashboard(now=lambda: later)
    assert all(entry.state is DataState.STALE for entry in stale.cross_currency)
    assert "FX date" in render_dashboard(stale)


def test_dashboard_escapes_p1b_text_and_warns_on_bad_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    hostile_cross = replace(
        _cross_entries()[0],
        warnings=("<script>alert(1)</script>",),
    )
    hostile_driver = replace(
        _driver_entries()[0],
        label="<b>label</b>",
        warnings=("<img src=x>",),
    )
    data = _dashboard(
        cross_currency_loader=lambda: (hostile_cross,),
        drivers_loader=lambda: (hostile_driver,),
    )
    text = render_dashboard(data)
    assert "<script>" not in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<b>label</b>" not in text
    assert "&lt;b&gt;label&lt;/b&gt;" in text
    assert "<img src=x>" not in text

    cache_dir.mkdir(parents=True)
    (cache_dir / "cross_currency.json").write_text("{bad", encoding="utf-8")
    (cache_dir / "drivers.json").write_text("{bad", encoding="utf-8")
    broken = _dashboard()
    assert broken.cross_currency == ()
    assert broken.drivers == ()
    assert any(
        "Cross-currency gold is unavailable" in item
        for item in broken.warnings
    )
    assert any(
        "Gold market drivers are unavailable" in item
        for item in broken.warnings
    )


def test_p1b_report_is_deterministic() -> None:
    def build() -> dict[str, object]:
        return GoldContextService(
            provider=_FakeCbProvider(),
            include_cross_currency=True,
            cross_currency_provider=_FakeCrossProvider(),
            include_drivers=True,
            drivers_provider=_FakeDriversProvider(),
            now=lambda: NOW,
        ).build(refresh=True).to_dict()

    assert build() == build()
