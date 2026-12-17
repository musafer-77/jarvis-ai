from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.intel import (
    CB_RESERVES_INDICATOR,
    IMF_IRFCL_SOURCE,
    INTEL_CACHE_VERSION,
    CbHolder,
    CbMover,
    CbReserves,
    DataState,
    GoldContextService,
    ImfIrfclProvider,
    IntelCacheError,
    IntelGoldConfig,
    IntelProviderError,
    apply_staleness,
    default_cb_reserves_cache_path,
    load_cb_reserves,
    load_intel_cache,
    load_intel_gold_config,
    render_gold_text,
    save_cb_reserves,
    shift_month,
)
from jarvis_ext.intel.gold.cb_reserves import (
    GOLD_USD_INDICATOR,
    TOTAL_RESERVES_USD_INDICATOR,
    error_cb_reserves,
    parse_irfcl_payload,
)
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.render import render_dashboard

NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
MONTHS = tuple(shift_month("2026-11", -n) for n in range(12, -1, -1))


def _monthly(
    months: tuple[str, ...],
    value: float,
    *,
    latest: float | None = None,
) -> dict[str, float]:
    result = {month: value for month in months}
    if latest is not None:
        result[months[-1]] = latest
    return result


def _sdmx_payload(
    series: dict[tuple[str, str], dict[str, float]],
    *,
    months: tuple[str, ...],
) -> dict[str, object]:
    countries = sorted({country for country, _ in series} | {"EZB", "WBG"})
    indicators = sorted({indicator for _, indicator in series})
    series_dims = [
        {"id": "COUNTRY", "values": [{"id": code} for code in countries]},
        {"id": "INDICATOR", "values": [{"id": code} for code in indicators]},
        {"id": "SECTOR", "values": [{"id": "S1XS1311"}]},
        {"id": "FREQUENCY", "values": [{"id": "M"}]},
    ]
    observation_dims = [
        {
            "id": "TIME_PERIOD",
            "values": [
                {"value": f"{month[:4]}-M{month[5:7]}"} for month in months
            ],
        }
    ]
    data_series: dict[str, object] = {}
    for (country, indicator), observations in series.items():
        key = (
            f"{countries.index(country)}:"
            f"{indicators.index(indicator)}:0:0"
        )
        data_series[key] = {
            "attributes": [0],
            "observations": {
                str(months.index(month)): [str(value), None, 0, None]
                for month, value in observations.items()
            },
        }
    return {
        "data": {
            "dataSets": [{"series": data_series}],
            "structures": [
                {
                    "dimensions": {
                        "series": series_dims,
                        "observation": observation_dims,
                    }
                }
            ],
        }
    }


def _base_payload() -> dict[str, object]:
    series = {
        ("USA", CB_RESERVES_INDICATOR): _monthly(
            MONTHS, 258_000_000.0, latest=261_499_000.0
        ),
        ("DEU", CB_RESERVES_INDICATOR): _monthly(
            MONTHS, 105_000_000.0, latest=107_676_802.209
        ),
        ("ITA", CB_RESERVES_INDICATOR): _monthly(
            MONTHS, 80_000_000.0, latest=78_828_795.49
        ),
        ("FRA", CB_RESERVES_INDICATOR): _monthly(
            MONTHS, 76_000_000.0, latest=78_351_800.0
        ),
        ("EZB", CB_RESERVES_INDICATOR): _monthly(MONTHS, 16_000_000.0),
        ("WBG", CB_RESERVES_INDICATOR): _monthly(MONTHS, 1_000_000.0),
        ("G163", CB_RESERVES_INDICATOR): _monthly(MONTHS, 347_468_000.0),
        ("BRA", CB_RESERVES_INDICATOR): _monthly(MONTHS, 5_544_278_723.0),
        ("USA", GOLD_USD_INDICATOR): {
            MONTHS[-1]: 11_041_058_821.09
        },
        ("USA", TOTAL_RESERVES_USD_INDICATOR): {
            MONTHS[-1]: 251_088_207_105.91
        },
    }
    return _sdmx_payload(series, months=MONTHS)


def _section() -> CbReserves:
    return parse_irfcl_payload(_base_payload(), as_of=NOW)


def _payload_from(series: dict[tuple[str, str], dict[str, float]]) -> object:
    return _sdmx_payload(series, months=MONTHS)


def test_parse_converts_ounces_filters_aggregates_and_ranks() -> None:
    section = parse_irfcl_payload(_base_payload(), as_of=NOW)

    assert section.state is DataState.OK
    assert section.as_of_month == "2026-11"
    assert section.indicator == CB_RESERVES_INDICATOR
    assert section.value_is_ounces is True
    assert section.holders_count == 4
    assert [holder.iso3 for holder in section.top_holders] == [
        "USA",
        "DEU",
        "ITA",
        "FRA",
    ]
    usa = section.top_holders[0]
    assert usa.name == "United States"
    assert usa.tonnes == pytest.approx(8133.53, abs=0.01)
    assert usa.pct_of_reserves == pytest.approx(4.4, abs=0.01)
    assert usa.pct_as_of_month == "2026-11"
    assert section.top_holders[1].tonnes == pytest.approx(3349.12, abs=0.01)
    assert section.top_holders[1].pct_of_reserves is None
    assert section.holders_count == len(section.top_holders)
    expected_total = (
        261_499_000.0
        + 107_676_802.209
        + 78_828_795.49
        + 78_351_800.0
    ) / 32150.7466
    assert section.total_tonnes == pytest.approx(expected_total, abs=0.02)
    assert [mover.iso3 for mover in section.top_buyers_12m] == [
        "USA",
        "DEU",
        "FRA",
    ]
    assert section.top_buyers_12m[0].from_month == "2025-11"
    assert section.top_buyers_12m[0].to_month == "2026-11"
    assert [mover.iso3 for mover in section.top_sellers_12m] == ["ITA"]
    assert section.top_sellers_12m[0].delta_tonnes_12m < 0
    assert any("AGO" in note or "BRA" in note for note in section.warnings)
    assert any(
        "Excluded implausible IMF IRFCL gold values" in note
        and "BRA" in note
        and "EZB" not in note
        and "G163" not in note
        for note in section.warnings
    )
    assert any("valuation conventions" in note for note in section.warnings)
    assert section.fetched_at == "2026-12-17T09:00:00+00:00"
    assert section.source == IMF_IRFCL_SOURCE


def test_parse_is_deterministic() -> None:
    first = parse_irfcl_payload(_base_payload(), as_of=NOW)
    second = parse_irfcl_payload(_base_payload(), as_of=NOW)

    assert first.to_dict() == second.to_dict()


def test_parse_insufficient_history_omits_numbers() -> None:
    months = MONTHS[:6]
    series = {
        ("USA", CB_RESERVES_INDICATOR): _monthly(months, 261_499_000.0),
    }

    section = parse_irfcl_payload(
        _sdmx_payload(series, months=months),
        as_of=NOW,
    )

    assert section.state is DataState.INSUFFICIENT_HISTORY
    assert section.as_of_month == months[-1]
    assert section.total_tonnes is None
    assert section.holders_count is None
    assert section.top_holders == ()
    assert section.top_buyers_12m == ()
    assert section.top_sellers_12m == ()
    assert any("Fewer than 12" in note for note in section.warnings)


def test_parse_marks_stale_when_month_is_old() -> None:
    stale_at = datetime(2027, 2, 1, 9, 0, tzinfo=timezone.utc)

    section = parse_irfcl_payload(_base_payload(), as_of=stale_at)

    assert section.state is DataState.STALE
    assert section.total_tonnes is not None
    assert section.top_holders
    assert any(note.startswith("Latest IMF IRFCL month 2026-11") for note in section.warnings)


def test_apply_staleness_recomputes_both_directions() -> None:
    section = _section()

    stale = apply_staleness(section, now=datetime(2027, 2, 1, tzinfo=timezone.utc))
    assert stale.state is DataState.STALE
    assert stale.top_holders == section.top_holders

    fresh = apply_staleness(stale, now=NOW, stale_after_days=45)
    assert fresh.state is DataState.OK
    assert not any(
        note.startswith("Latest IMF IRFCL month") for note in fresh.warnings
    )
    assert apply_staleness(fresh, now=NOW, stale_after_days=10).state is (
        DataState.STALE
    )


def test_parse_ignores_future_wrong_sector_and_bad_observations() -> None:
    payload = _base_payload()
    structure = payload["data"]["structures"][0]
    structure["dimensions"]["series"][2]["values"].append({"id": "S1X"})
    series = payload["data"]["dataSets"][0]["series"]
    usa_index = structure["dimensions"]["series"][0]["values"].index(
        {"id": "USA"}
    )
    ounces_index = structure["dimensions"]["series"][1]["values"].index(
        {"id": CB_RESERVES_INDICATOR}
    )
    series[f"{usa_index}:{ounces_index}:1:0"] = {
        "attributes": [0],
        "observations": {"12": ["999999999999", None, 0, None]},
    }
    payload["data"]["structures"][0]["dimensions"]["observation"][0][
        "values"
    ].append({"value": "2026-M12"})
    series[f"{usa_index}:{ounces_index}:0:0"]["observations"]["13"] = [
        "900000000",
        None,
        0,
        None,
    ]
    series[f"{usa_index}:{ounces_index}:0:0"]["observations"]["11"] = [
        None,
        None,
        0,
        None,
    ]
    italy_index = structure["dimensions"]["series"][0]["values"].index(
        {"id": "ITA"}
    )
    series[f"{italy_index}:{ounces_index}:0:0"]["observations"]["10"] = [
        "-5",
        None,
        0,
        None,
    ]
    series["bad-key"] = {
        "observations": {"0": ["1", None, 0, None]}
    }
    payload["data"]["structures"][0]["dimensions"]["observation"][0][
        "values"
    ].append({"value": "not-a-month"})

    section = parse_irfcl_payload(payload, as_of=NOW)

    assert section.state is DataState.OK
    assert section.as_of_month == "2026-11"
    assert section.holders_count == 4
    assert section.top_holders[0].tonnes == pytest.approx(8133.53, abs=0.01)


def test_parse_tolerates_small_lag_in_12m_baseline() -> None:
    months = (shift_month(MONTHS[0], -1),) + MONTHS
    usa = _monthly(months, 261_499_000.0)
    del usa["2025-11"]
    usa["2025-10"] = 260_000_000.0
    series = {("USA", CB_RESERVES_INDICATOR): usa}

    section = parse_irfcl_payload(
        _sdmx_payload(series, months=months),
        as_of=NOW,
    )

    assert section.top_buyers_12m
    mover = section.top_buyers_12m[0]
    assert mover.from_month == "2025-10"
    assert mover.to_month == "2026-11"
    assert mover.delta_tonnes_12m == pytest.approx(
        (261_499_000.0 - 260_000_000.0) / 32150.7466,
        abs=0.01,
    )


def test_parse_omits_mover_when_baseline_is_too_old() -> None:
    months = (
        shift_month(MONTHS[0], -2),
        shift_month(MONTHS[0], -1),
    ) + MONTHS
    usa = _monthly(months, 261_499_000.0)
    for month in ("2025-11", "2025-10", "2025-09"):
        del usa[month]
    series = {("USA", CB_RESERVES_INDICATOR): usa}

    section = parse_irfcl_payload(
        _sdmx_payload(series, months=months),
        as_of=NOW,
    )

    assert section.top_buyers_12m == ()
    assert section.top_sellers_12m == ()
    assert any(
        "No 12-month changes could be computed" in note
        for note in section.warnings
    )


def test_parse_reports_lagging_holders_and_missing_percent() -> None:
    usa = _monthly(MONTHS, 261_499_000.0)
    deu = _monthly(MONTHS, 107_676_802.209)
    del deu["2026-11"]
    series = {
        ("USA", CB_RESERVES_INDICATOR): usa,
        ("DEU", CB_RESERVES_INDICATOR): deu,
    }

    section = parse_irfcl_payload(
        _sdmx_payload(series, months=MONTHS),
        as_of=NOW,
    )

    assert any("1 of 2 holders report a month before 2026-11" in note for note in section.warnings)
    assert any("Percent of reserves is unavailable for 2 of 2" in note for note in section.warnings)
    assert section.top_holders[0].iso3 == "USA"
    assert section.top_holders[1].as_of_month == "2026-10"


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {},
        {"data": {}},
        {"data": {"dataSets": [], "structures": []}},
        {"data": {"dataSets": [{}], "structures": [{}]}},
        {
            "data": {
                "dataSets": [{"series": {"0:0:0:0": {"observations": {}}}}],
                "structures": [
                    {
                        "dimensions": {
                            "series": [
                                {"id": "COUNTRY", "values": []},
                                {"id": "INDICATOR", "values": []},
                                {"id": "SECTOR", "values": []},
                                {"id": "FREQUENCY", "values": []},
                            ],
                            "observation": [
                                {"id": "TIME_PERIOD", "values": []}
                            ],
                        }
                    }
                ],
            }
        },
    ],
)
def test_parse_rejects_malformed_payloads(payload: object) -> None:
    with pytest.raises(IntelProviderError):
        parse_irfcl_payload(payload, as_of=NOW)


def test_parse_rejects_payload_without_usable_country_series() -> None:
    series = {("EZB", CB_RESERVES_INDICATOR): _monthly(MONTHS, 16_000_000.0)}
    payload = _sdmx_payload(series, months=MONTHS)

    with pytest.raises(IntelProviderError, match="no usable ISO3"):
        parse_irfcl_payload(payload, as_of=NOW)


def test_parse_rejects_empty_series() -> None:
    payload = {
        "data": {
            "dataSets": [{"series": {}}],
            "structures": [
                {
                    "dimensions": {
                        "series": [
                            {"id": "COUNTRY", "values": [{"id": "USA"}]},
                            {"id": "INDICATOR", "values": [{"id": CB_RESERVES_INDICATOR}]},
                            {"id": "SECTOR", "values": [{"id": "S1XS1311"}]},
                            {"id": "FREQUENCY", "values": [{"id": "M"}]},
                        ],
                        "observation": [
                            {"id": "TIME_PERIOD", "values": [{"value": "2026-M11"}]}
                        ],
                    }
                }
            ],
        }
    }

    with pytest.raises(IntelProviderError, match="no series"):
        parse_irfcl_payload(payload, as_of=NOW)


def _mock_provider(
    handler,
    *,
    now: datetime = NOW,
    **kwargs: object,
) -> tuple[ImfIrfclProvider, list[httpx.Request]]:
    captured: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return handler(request)

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    provider = ImfIrfclProvider(
        client=client,
        now=lambda: now,
        **kwargs,
    )
    return provider, captured


def test_provider_requests_encoded_time_filter_and_parses() -> None:
    payload = _base_payload()
    provider, captured = _mock_provider(
        lambda request: httpx.Response(
            200,
            json=payload,
            headers={"content-type": "application/json"},
        )
    )

    section = provider.fetch()
    provider.close()

    assert section.state is DataState.OK
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "GET"
    assert request.url.host == "api.imf.org"
    assert "IRFCL/+/*." in request.url.path
    assert "IRFCLDT1_IRFCL56V_FTO" in request.url.path
    assert "IRFCLDT1_IRFCL56_USD" in request.url.path
    assert "IRFCLDT1_IRFCL65_USD" in request.url.path
    assert "S1XS1311.M" in request.url.path
    assert "%5BTIME_PERIOD%5D" in str(request.url)
    expected_start = shift_month("2026-12", -15)
    assert request.url.params["c[TIME_PERIOD]"] == f"ge:{expected_start}"
    assert request.headers["accept"] == "application/json"
    assert not provider._client.is_closed  # noqa: SLF001


def test_provider_never_sends_optional_imf_key(monkeypatch) -> None:
    monkeypatch.setenv("IMF_API_KEY", "super-secret-imf-key")
    provider, captured = _mock_provider(
        lambda request: httpx.Response(
            200,
            json=_base_payload(),
            headers={"content-type": "application/json"},
        )
    )

    provider.fetch()
    provider.close()

    text = str(captured[0].url) + " " + " ".join(
        f"{key}:{value}" for key, value in captured[0].headers.items()
    )
    assert "super-secret-imf-key" not in text
    assert "authorization" not in text.lower()
    assert "IMF_API_KEY" not in text


@pytest.mark.parametrize(
    ("handler", "match"),
    [
        (
            lambda request: httpx.Response(429, json={}),
            "HTTP 429",
        ),
        (
            lambda request: httpx.Response(500, text="error"),
            "HTTP 500",
        ),
        (
            lambda request: httpx.Response(
                200, text="<html>oops</html>", headers={"content-type": "text/html"}
            ),
            "non-JSON",
        ),
        (
            lambda request: httpx.Response(
                200, text="not json", headers={"content-type": "application/json"}
            ),
            "invalid JSON",
        ),
        (
            lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=request)),
            "timed out",
        ),
        (
            lambda request: (_ for _ in ()).throw(httpx.ConnectError("refused", request=request)),
            "request failed",
        ),
    ],
)
def test_provider_maps_transport_and_http_failures(handler, match: str) -> None:
    provider, _ = _mock_provider(handler)

    with pytest.raises(IntelProviderError, match=match):
        provider.fetch()
    provider.close()


def test_provider_enforces_response_size_limit() -> None:
    big = b"x" * 3000
    provider, _ = _mock_provider(
        lambda request: httpx.Response(
            200,
            content=big,
            headers={"content-type": "application/json"},
        ),
        max_response_bytes=1024,
    )

    with pytest.raises(IntelProviderError, match="size limit"):
        provider.fetch()
    provider.close()


def test_provider_validates_configuration() -> None:
    with pytest.raises(ValueError):
        ImfIrfclProvider(timeout_seconds=0)
    with pytest.raises(ValueError):
        ImfIrfclProvider(max_response_bytes=10)
    with pytest.raises(ValueError):
        ImfIrfclProvider(stale_after_days=0)


def test_error_section_redacts_and_omits_numbers() -> None:
    section = error_cb_reserves(
        "failed with Bearer abcdefghijklmnop",
        fetched_at=NOW,
    )

    assert section.state is DataState.ERROR
    assert section.as_of_month is None
    assert section.total_tonnes is None
    assert section.top_holders == ()
    assert "abcdefghijklmnop" not in section.warnings[0]
    assert "Bearer ***" in section.warnings[0]


def test_cache_round_trip_and_errors(tmp_path: Path) -> None:
    section = _section()
    path = tmp_path / "intel" / "cb_reserves.json"

    saved = save_cb_reserves(section, path)
    loaded = load_cb_reserves(path)

    assert saved == path
    assert loaded == section
    record = load_intel_cache(path)
    assert record is not None
    assert record.version == INTEL_CACHE_VERSION
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == INTEL_CACHE_VERSION
    assert raw["cb_reserves"]["state"] == "ok"
    assert load_cb_reserves(tmp_path / "missing.json") is None


def test_cache_rejects_error_sections_and_bad_files(tmp_path: Path) -> None:
    with pytest.raises(IntelCacheError, match="refusing"):
        save_cb_reserves(
            error_cb_reserves("boom", fetched_at=NOW),
            tmp_path / "cb.json",
        )
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    with pytest.raises(IntelCacheError, match="could not be read"):
        load_cb_reserves(corrupt)
    unsupported = tmp_path / "unsupported.json"
    unsupported.write_text(
        json.dumps({"version": 99, "saved_at": "", "cb_reserves": {}}),
        encoding="utf-8",
    )
    with pytest.raises(IntelCacheError, match="invalid"):
        load_intel_cache(unsupported)
    wrong_shape = tmp_path / "wrong.json"
    wrong_shape.write_text(
        json.dumps({"version": 1, "saved_at": "x", "cb_reserves": {}}),
        encoding="utf-8",
    )
    with pytest.raises(IntelCacheError, match="invalid"):
        load_intel_cache(wrong_shape)


def test_cache_paths_resolve_env_and_reject_repo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(tmp_path / "intel"))
    assert default_cb_reserves_cache_path() == (
        (tmp_path / "intel").resolve() / "cb_reserves.json"
    )
    config_dir = tmp_path / "configured"
    assert default_cb_reserves_cache_path(config_dir) == (
        config_dir.resolve() / "cb_reserves.json"
    )
    repo_path = Path(__file__).resolve().parents[1] / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(repo_path))
    with pytest.raises(IntelCacheError, match="inside the repository"):
        default_cb_reserves_cache_path()
    with pytest.raises(IntelCacheError, match="inside the repository"):
        save_cb_reserves(_section(), repo_path / "cb_reserves.json")
    with pytest.raises(IntelCacheError, match="inside the repository"):
        load_cb_reserves(repo_path / "cb_reserves.json")


def test_load_intel_config_defaults_and_repo_config() -> None:
    defaults = load_intel_gold_config(CONFIG_PATH)

    assert defaults == IntelGoldConfig()
    assert load_intel_gold_config(Path("missing-config.toml")) == (
        IntelGoldConfig()
    )


def test_load_intel_config_custom_values(tmp_path: Path) -> None:
    config = tmp_path / "jarvis.toml"
    config.write_text(
        "[intel.gold]\n"
        "enabled = false\n"
        "cb_reserves = false\n"
        "timeout_seconds = 12.5\n"
        "max_response_bytes = 4096\n"
        "stale_after_days = 30\n"
        'cache_dir = "C:/cache/intel"\n',
        encoding="utf-8",
    )

    loaded = load_intel_gold_config(config)

    assert loaded.enabled is False
    assert loaded.cb_reserves is False
    assert loaded.timeout_seconds == 12.5
    assert loaded.max_response_bytes == 4096
    assert loaded.stale_after_days == 30
    assert loaded.cache_dir == "C:/cache/intel"


@pytest.mark.parametrize(
    "text",
    [
        "[intel]\ngold = 1\n",
        "[intel]\nother = true\n",
        "[intel.gold]\nunknown = true\n",
        "[intel.gold]\nenabled = \"yes\"\n",
        "[intel.gold]\ntimeout_seconds = 0\n",
        "[intel.gold]\ntimeout_seconds = true\n",
        "[intel.gold]\nmax_response_bytes = 10\n",
        "[intel.gold]\nstale_after_days = 0\n",
        "[intel.gold]\ncache_dir = \"  \"\n",
        "not toml = [",
    ],
)
def test_load_intel_config_rejects_invalid(
    tmp_path: Path,
    text: str,
) -> None:
    config = tmp_path / "bad.toml"
    config.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError):
        load_intel_gold_config(config)


class _FakeProvider:
    def __init__(self, result: CbReserves) -> None:
        self.result = result
        self.calls = 0

    def fetch(self) -> CbReserves:
        self.calls += 1
        return self.result


class _FailingProvider:
    def fetch(self) -> CbReserves:
        raise IntelProviderError("IMF IRFCL request failed with HTTP 429.")


def test_service_refresh_builds_report_with_provenance() -> None:
    provider = _FakeProvider(_section())
    service = GoldContextService(provider=provider, now=lambda: NOW)

    report = service.build(refresh=True)

    assert provider.calls == 1
    assert report.as_of == "2026-12-17T09:00:00+00:00"
    assert report.cb_reserves is not None
    assert report.cb_reserves.state is DataState.OK
    assert report.provenance.state is DataState.OK
    assert report.provenance.sources[0].name == IMF_IRFCL_SOURCE
    assert report.provenance.sources[0].as_of == "2026-11"
    assert report.provenance.sources[0].retrieved_at == "2026-12-17T09:00:00+00:00"
    assert "IMF Copyright" in report.provenance.sources[0].license_note
    assert report.to_dict()["cb_reserves"]["state"] == "ok"


def test_service_refresh_failure_returns_error_section() -> None:
    service = GoldContextService(provider=_FailingProvider(), now=lambda: NOW)

    report = service.build(refresh=True)

    assert report.cb_reserves is not None
    assert report.cb_reserves.state is DataState.ERROR
    assert report.provenance.state is DataState.ERROR
    assert "HTTP 429" in report.cb_reserves.warnings[0]
    assert report.cb_reserves.total_tonnes is None


def test_service_without_provider_returns_error() -> None:
    report = GoldContextService(now=lambda: NOW).build(refresh=True)

    assert report.cb_reserves is not None
    assert report.cb_reserves.state is DataState.ERROR
    assert "No IMF IRFCL provider" in report.cb_reserves.warnings[0]


def test_service_reads_cache_and_recomputes_staleness(tmp_path: Path) -> None:
    section = _section()
    path = tmp_path / "cb_reserves.json"
    save_cb_reserves(section, path)

    fresh = GoldContextService(cb_reserves_path=path, now=lambda: NOW).build()
    assert fresh.cb_reserves == section
    assert fresh.provenance.state is DataState.OK

    later = datetime(2027, 2, 1, tzinfo=timezone.utc)
    stale = GoldContextService(
        cb_reserves_path=path,
        now=lambda: later,
    ).build()
    assert stale.cb_reserves is not None
    assert stale.cb_reserves.state is DataState.STALE
    assert stale.provenance.state is DataState.STALE


def test_service_missing_cache_reports_missing(tmp_path: Path) -> None:
    report = GoldContextService(
        cb_reserves_path=tmp_path / "missing.json",
        now=lambda: NOW,
    ).build()

    assert report.cb_reserves is None
    assert report.provenance.state is DataState.MISSING
    assert "jarvis intel gold --refresh --save" in (
        report.provenance.warnings[0]
    )


def test_render_gold_text_for_ok_stale_error_and_missing(tmp_path: Path) -> None:
    ok_report = GoldContextService(
        provider=_FakeProvider(_section()),
        now=lambda: NOW,
    ).build(refresh=True)
    text = render_gold_text(ok_report)
    assert "Central-bank reserves (IMF IRFCL)" in text
    assert "As of 2026-11 | state ok" in text
    assert "USA United States: 8,133.53 t (4.40% of reserves (2026-11))" in text
    assert "12-month buyers:" in text
    assert "USA United States: +" in text
    assert "Source URL: https://data.imf.org/en/datasets/IMF.STA:IRFCL" in text
    assert "not a decision input" in text

    stale_report = GoldContextService(
        provider=_FakeProvider(_section()),
        now=lambda: datetime(2027, 2, 1, tzinfo=timezone.utc),
    ).build(refresh=True)
    stale_text = render_gold_text(stale_report)
    assert "state stale" in stale_text
    assert "8,133.53" in stale_text

    error_report = GoldContextService(
        provider=_FailingProvider(),
        now=lambda: NOW,
    ).build(refresh=True)
    error_text = render_gold_text(error_report)
    assert "State: error" in error_text
    assert "No numeric values are shown" in error_text
    assert "Top holders" not in error_text

    missing_report = GoldContextService(
        cb_reserves_path=tmp_path / "missing.json",
        now=lambda: NOW,
    ).build()
    missing_text = render_gold_text(missing_report)
    assert "missing" in missing_text
    assert "jarvis intel gold --refresh --save" in missing_text


def test_cli_refresh_save_json_then_cache_read_text(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    section = _section()

    class FakeProvider:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs
            self.closed = False

        def fetch(self) -> CbReserves:
            return section

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(gold_package, "ImfIrfclProvider", FakeProvider)

    code = main(["intel", "gold", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["cb_reserves"]["state"] == "ok"
    assert payload["cb_reserves"]["top_holders"][0]["iso3"] == "USA"
    assert payload["provenance"]["state"] == "ok"
    assert payload["saved_path"] == str(cache_dir.resolve() / "cb_reserves.json")
    assert "saved central-bank reserves" in captured.err
    assert load_cb_reserves(cache_dir / "cb_reserves.json") == section

    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Central-bank reserves (IMF IRFCL)" in captured.out
    assert "USA United States: 8,133.53 t" in captured.out


def test_cli_refresh_save_uses_configured_cache_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    config = tmp_path / "jarvis.toml"
    config.write_text(
        f"[intel.gold]\ncache_dir = \"{(tmp_path / 'from-config').as_posix()}\"\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    monkeypatch.delenv("JARVIS_INTEL_CACHE_DIR", raising=False)

    class FakeProvider:
        def __init__(self, **kwargs: object) -> None:
            pass

        def fetch(self) -> CbReserves:
            return _section()

        def close(self) -> None:
            pass

    monkeypatch.setattr(gold_package, "ImfIrfclProvider", FakeProvider)

    code = main(["intel", "gold", "--refresh", "--save"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Central-bank reserves (IMF IRFCL)" in captured.out
    assert (tmp_path / "from-config" / "cb_reserves.json").exists()


def test_cli_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))

    code = main(["intel", "gold", "--save"])
    captured = capsys.readouterr()
    assert code == 1
    assert "--save requires --refresh" in captured.err

    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 1
    assert "no cached central-bank reserves" in captured.err
    assert not (cache_dir / "cb_reserves.json").exists()

    class FailingProvider:
        def __init__(self, **kwargs: object) -> None:
            pass

        def fetch(self) -> CbReserves:
            raise IntelProviderError("IMF IRFCL request failed with HTTP 429.")

        def close(self) -> None:
            pass

    monkeypatch.setattr(gold_package, "ImfIrfclProvider", FailingProvider)
    code = main(["intel", "gold", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    assert code == 1
    assert "HTTP 429" in captured.err
    assert captured.out == ""
    assert not (cache_dir / "cb_reserves.json").exists()


def test_cli_rejects_disabled_and_invalid_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    disabled = tmp_path / "disabled.toml"
    disabled.write_text("[intel.gold]\nenabled = false\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(disabled))
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(tmp_path / "cache"))

    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 1
    assert "disabled" in captured.err

    invalid = tmp_path / "invalid.toml"
    invalid.write_text("[intel.gold]\nunknown = 1\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(invalid))
    code = main(["intel", "gold"])
    captured = capsys.readouterr()
    assert code == 1
    assert "unknown [intel.gold] key" in captured.err


def test_cli_saves_insufficient_history_without_numbers(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.gold as gold_package

    months = MONTHS[:4]
    short_section = parse_irfcl_payload(
        _payload_from(
            {("USA", CB_RESERVES_INDICATOR): _monthly(months, 261_499_000.0)}
        ),
        as_of=NOW,
    )
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))

    class ShortProvider:
        def __init__(self, **kwargs: object) -> None:
            pass

        def fetch(self) -> CbReserves:
            return short_section

        def close(self) -> None:
            pass

    monkeypatch.setattr(gold_package, "ImfIrfclProvider", ShortProvider)

    code = main(["intel", "gold", "--refresh", "--save"])
    captured = capsys.readouterr()
    assert code == 0
    assert "No numeric values are shown" in captured.out
    assert "insufficient_history" in captured.out
    cached = load_cb_reserves(cache_dir / "cb_reserves.json")
    assert cached is not None
    assert cached.state is DataState.INSUFFICIENT_HISTORY
    assert cached.total_tonnes is None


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


def test_dashboard_renders_cb_reserves_panel_and_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(tmp_path / "empty"))
    section = _section()

    data = _dashboard(cb_reserves_loader=lambda: section)
    text = render_dashboard(data)

    assert data.cb_reserves == section
    assert "Central-bank reserves (IMF IRFCL)" in text
    assert "USA United States" in text
    assert "8,133.53" in text
    assert "4.40% (2026-11)" in text
    assert "Top 12m buyers:" in text
    assert "Top 12m sellers:" in text
    assert IMF_IRFCL_SOURCE in text
    assert "Official free data; context only" in text
    payload = data.to_dict()
    assert payload["cb_reserves"]["state"] == "ok"
    assert payload["cb_reserves"]["top_holders"][0]["iso3"] == "USA"


def test_dashboard_cb_reserves_loader_failure_and_escape(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(tmp_path / "empty"))

    def broken() -> CbReserves | None:
        raise IntelCacheError("bad cache")

    data = _dashboard(cb_reserves_loader=broken)
    assert data.cb_reserves is None
    assert any("Central-bank reserves are unavailable: bad cache" in item for item in data.warnings)
    text = render_dashboard(data)
    assert "No cached central-bank reserves" in text
    assert "jarvis intel gold --refresh --save" in text

    hostile = CbReserves(
        as_of_month="2026-11",
        indicator=CB_RESERVES_INDICATOR,
        value_is_ounces=True,
        total_tonnes=10.0,
        holders_count=1,
        top_holders=(
            CbHolder(
                iso3="USA",
                name="<script>alert(1)</script>",
                tonnes=10.0,
                pct_of_reserves=1.0,
                as_of_month="2026-11",
                pct_as_of_month="2026-11",
            ),
        ),
        top_buyers_12m=(
            CbMover(
                iso3="USA",
                name="<b>buyer</b>",
                delta_tonnes_12m=1.0,
                from_month="2025-11",
                to_month="2026-11",
            ),
        ),
        top_sellers_12m=(),
        state=DataState.OK,
        source=IMF_IRFCL_SOURCE,
        source_url="https://data.imf.org/en/datasets/IMF.STA:IRFCL",
        fetched_at="2026-12-17T09:00:00+00:00",
        methodology_version="cb-reserves-v1",
        warnings=("<i>warn</i>",),
    )
    data = _dashboard(cb_reserves_loader=lambda: hostile)
    text = render_dashboard(data)
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<b>buyer</b>" not in text
    assert "&lt;b&gt;buyer&lt;/b&gt;" in text
    assert "&lt;i&gt;warn&lt;/i&gt;" in text


def test_dashboard_defaults_to_cached_cb_reserves_with_staleness(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    section = _section()
    save_cb_reserves(section, cache_dir / "cb_reserves.json")

    data = _dashboard()
    assert data.cb_reserves is not None
    assert data.cb_reserves.state is DataState.OK

    later = datetime(2027, 2, 1, tzinfo=timezone.utc)
    data = _dashboard(now=lambda: later)
    assert data.cb_reserves is not None
    assert data.cb_reserves.state is DataState.STALE
    text = render_dashboard(data)
    assert "stale" in text
    assert "Latest IMF IRFCL month 2026-11" in text


def test_dashboard_ignores_unsupported_intel_enabled_flag(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    save_cb_reserves(_section(), cache_dir / "cb_reserves.json")
    config = tmp_path / "jarvis.toml"
    config.write_text(
        "[intel.gold]\nenabled = false\nstale_after_days = 10\n",
        encoding="utf-8",
    )

    data = _dashboard(config_path=config)

    assert data.cb_reserves is not None
    assert data.cb_reserves.state is DataState.STALE


def test_dashboard_corrupt_cb_cache_warns_and_renders_empty(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    cache_dir.mkdir(parents=True)
    (cache_dir / "cb_reserves.json").write_text("{bad", encoding="utf-8")

    data = _dashboard()

    assert data.cb_reserves is None
    assert any("Central-bank reserves are unavailable" in item for item in data.warnings)
    text = render_dashboard(data)
    assert "No cached central-bank reserves" in text


def test_dashboard_renders_error_and_insufficient_states(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(tmp_path / "empty"))

    error_section = error_cb_reserves("IMF IRFCL request failed.", fetched_at=NOW)
    data = _dashboard(cb_reserves_loader=lambda: error_section)
    text = render_dashboard(data)
    assert "Numeric values are omitted for this state." in text
    assert "Top 12m buyers" not in text
    assert "IMF IRFCL request failed." in text

    months = MONTHS[:4]
    short = parse_irfcl_payload(
        _payload_from(
            {("USA", CB_RESERVES_INDICATOR): _monthly(months, 261_499_000.0)}
        ),
        as_of=NOW,
    )
    data = _dashboard(cb_reserves_loader=lambda: short)
    text = render_dashboard(data)
    assert "insufficient_history" in text
    assert "Top 12m buyers" not in text
    assert "No cached central-bank reserves" not in text


def test_intel_public_types_export_methodology() -> None:
    assert CbMover(
        iso3="USA",
        name="United States",
        delta_tonnes_12m=1.0,
        from_month="2025-11",
        to_month="2026-11",
    ).to_dict()["from_month"] == "2025-11"
    assert DataState("ok") is DataState.OK
    with pytest.raises(SystemExit) as excinfo:
        main(["intel", "gold", "--help"])
    assert excinfo.value.code == 0
