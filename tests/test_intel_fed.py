from __future__ import annotations

import io
import json
import zipfile
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.intel.config import (
    IntelFedConfig,
    load_intel_fed_config,
    load_intel_gold_config,
)
from jarvis_ext.intel.errors import IntelCacheError, IntelProviderError
from jarvis_ext.intel.fed import (
    FED_MARKET_PATH_METHODOLOGY_VERSION,
    MPT_DATA_URL,
    NY_FED_SOURCE_URL,
    AtlantaFedMptProvider,
    EffrSnapshot,
    FedMarketPath,
    FedMarketReport,
    FedMarketService,
    NyFedEffrProvider,
    apply_fed_market_path_staleness,
    build_fed_market_path,
    error_fed_market_path,
    load_fed_market_path,
    parse_effr_csv,
    parse_mpt_xlsx,
    render_fed_market_text,
    save_fed_market_path,
)
from jarvis_ext.intel.fed.service import MISSING_FED_PATH_WARNING
from jarvis_ext.intel.paths import default_fed_market_path_cache_path
from jarvis_ext.intel.types import DataState, Provenance
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.render import render_dashboard

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
OBSERVATION_DATE = "2026-12-18"
PREVIOUS_DATE = "2026-12-17"
TARGET_RANGE = "400bps - 425bps"
STARTS = (
    date(2027, 3, 17),
    date(2027, 6, 16),
    date(2027, 9, 15),
    date(2027, 12, 15),
    date(2028, 3, 15),
)


def _serial(value: date) -> int:
    return (value - date(1899, 12, 30)).days


def _observation_rows(
    observation_date: str,
    *,
    base: float,
) -> list[list[str]]:
    rows: list[list[str]] = []
    for index, start in enumerate(STARTS):
        mean = round(460.95 + index * 5 + base, 2)
        p25 = round(mean - 10.0, 2)
        p75 = round(mean + 15.0 + index, 2)
        mode = round(mean + 7.0, 2)
        p_cut = round(3.01 + index * 2 + base, 2)
        p_in_range = round(3.52 + index * 0.5 + base, 2)
        p_hike = round(100.0 - p_cut - p_in_range, 2)
        reference = str(_serial(start))
        values = (
            ("Rate: 25th percentile", p25),
            ("Rate: mean", mean),
            ("Rate: mode", mode),
            ("Rate: 75th percentile", p75),
            ("Prob: cut", p_cut),
            ("Prob: hike", p_hike),
            (f"Prob: {TARGET_RANGE}", p_in_range),
        )
        for field, value in values:
            rows.append(
                [
                    observation_date,
                    reference,
                    TARGET_RANGE,
                    field,
                    f"{value:.2f}",
                ]
            )
    return rows


def _fixture_rows() -> list[list[str]]:
    header = ["date", "reference_start", "target_range", "field", "value"]
    rows = [header]
    rows.extend(
        _observation_rows("2026-12-04", base=-5.0)
    )
    rows.extend(_observation_rows(PREVIOUS_DATE, base=1.0))
    rows.extend(_observation_rows(OBSERVATION_DATE, base=0.0))
    return rows


def _xlsx(rows: list[list[str]]) -> bytes:
    shared: list[str] = []
    shared_index: dict[str, int] = {}

    def string_id(value: str) -> int:
        if value not in shared_index:
            shared_index[value] = len(shared)
            shared.append(value)
        return shared_index[value]

    sheet_rows: list[str] = []
    for row_index, row in enumerate(rows, start=1):
        cells: list[str] = []
        for column_index, value in enumerate(row):
            column = chr(ord("A") + column_index)
            cells.append(
                f'<c r="{column}{row_index}" t="s">'
                f"<v>{string_id(str(value))}</v></c>"
            )
        sheet_rows.append(
            f'<row r="{row_index}">' + "".join(cells) + "</row>"
        )
    shared_xml = (
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        f' count="{len(shared)}" uniqueCount="{len(shared)}">'
        + "".join(
            f"<si><t>{escape(value)}</t></si>" for value in shared
        )
        + "</sst>"
    )
    workbook_xml = (
        '<workbook xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships"><sheets><sheet name="DATA" '
        'sheetId="1" r:id="rId3"/></sheets></workbook>'
    )
    rels_xml = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships"><Relationship Id="rId3" Type="http://schemas.'
        'openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet3.xml"/></Relationships>'
    )
    sheet_xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main"><sheetData>'
        + "".join(sheet_rows)
        + "</sheetData></worksheet>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/sharedStrings.xml", shared_xml)
        archive.writestr("xl/worksheets/sheet3.xml", sheet_xml)
    return buffer.getvalue()


def _snapshot():
    return parse_mpt_xlsx(_xlsx(_fixture_rows()))


def _effr() -> EffrSnapshot:
    return EffrSnapshot(
        effective_date="2026-12-18",
        rate_pct=4.14,
        target_lower_pct=4.00,
        target_upper_pct=4.25,
    )


def _section() -> FedMarketPath:
    return build_fed_market_path(
        _snapshot(),
        _effr(),
        fetched_at=NOW,
    )


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fed_config_defaults_custom_and_invalid(tmp_path: Path) -> None:
    assert load_intel_fed_config(CONFIG_PATH) == IntelFedConfig()
    assert load_intel_fed_config(tmp_path / "missing.toml") == IntelFedConfig()
    custom = tmp_path / "custom.toml"
    custom.write_text(
        '[intel.gold]\nenabled = true\n\n'
        "[intel.fed]\n"
        "enabled = false\n"
        "timeout_seconds = 12.5\n"
        "max_response_bytes = 5000000\n"
        "stale_after_days = 3\n"
        'cache_dir = "C:/tmp/fed-cache"\n',
        encoding="utf-8",
    )
    loaded = load_intel_fed_config(custom)
    assert loaded == IntelFedConfig(
        enabled=False,
        timeout_seconds=12.5,
        max_response_bytes=5_000_000,
        stale_after_days=3,
        cache_dir="C:/tmp/fed-cache",
    )
    assert load_intel_gold_config(custom).enabled is True
    unknown = tmp_path / "unknown.toml"
    unknown.write_text("[intel.fed]\nbad_key = true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown \\[intel.fed\\] key"):
        load_intel_fed_config(unknown)
    with pytest.raises(ValueError, match="stale_after_days"):
        IntelFedConfig(stale_after_days=0)


def test_fed_cache_paths_round_trip_and_refuses_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    assert default_fed_market_path_cache_path() == (
        cache_dir.resolve() / "fed_market_path.json"
    )
    assert default_fed_market_path_cache_path(tmp_path / "other") == (
        (tmp_path / "other").resolve() / "fed_market_path.json"
    )
    section = _section()
    path = tmp_path / "fed_market_path.json"
    assert save_fed_market_path(section, path) == path
    assert load_fed_market_path(path) == section
    error = error_fed_market_path("upstream failed", fetched_at=NOW)
    with pytest.raises(IntelCacheError, match="refusing to cache"):
        save_fed_market_path(error, tmp_path / "error.json")
    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(IntelCacheError, match="could not be read"):
        load_fed_market_path(path)
    with pytest.raises(IntelCacheError, match="inside the repository"):
        save_fed_market_path(
            section,
            Path(__file__).with_name("forbidden-fed-cache.json"),
        )


def test_parse_mpt_xlsx_selects_latest_two_and_builds_path() -> None:
    snapshot = _snapshot()
    assert snapshot.latest.observation_date == OBSERVATION_DATE
    assert snapshot.previous is not None
    assert snapshot.previous.observation_date == PREVIOUS_DATE
    assert len(snapshot.latest.windows) == 5
    first = snapshot.latest.windows[0]
    assert first.reference_start == "2027-03-17"
    assert first.target_range == TARGET_RANGE
    assert first.mean_rate_bps == 460.95
    assert first.p25_bps == 450.95
    assert first.p75_bps == 475.95
    assert first.mode_bps == 467.95
    assert first.p_cut == 3.01
    assert first.p_in_range == 3.52
    assert first.p_hike == 93.47

    section = build_fed_market_path(snapshot, _effr(), fetched_at=NOW)
    assert len(section.windows) == 4
    assert [item.reference_start for item in section.windows] == [
        "2027-03-17",
        "2027-06-16",
        "2027-09-15",
        "2027-12-15",
    ]
    assert section.previous_observation_date == PREVIOUS_DATE
    assert section.target_range == TARGET_RANGE
    assert section.windows[0].delta_mean_bps == -1.0
    assert section.windows[0].delta_p_cut == -1.0
    assert section.windows[0].delta_p_in_range == -1.0
    assert section.windows[0].delta_p_hike == 2.0
    assert section.windows[0].quarter_label == "2027Q1"
    rebuilt = build_fed_market_path(snapshot, _effr(), fetched_at=NOW)
    assert rebuilt == section


def test_build_fed_market_path_reprices_only_matching_previous_windows() -> None:
    snapshot = _snapshot()
    assert snapshot.previous is not None
    missing_start = snapshot.latest.windows[1].reference_start
    previous = replace(
        snapshot.previous,
        windows=tuple(
            window
            for window in snapshot.previous.windows
            if window.reference_start != missing_start
        ),
    )
    section = build_fed_market_path(
        replace(snapshot, previous=previous),
        _effr(),
        fetched_at=NOW,
    )
    assert section.previous_observation_date == PREVIOUS_DATE
    assert section.windows[0].delta_mean_bps == -1.0
    assert section.windows[1].delta_mean_bps is None
    assert section.windows[1].delta_p_cut is None
    assert section.windows[1].delta_p_in_range is None
    assert section.windows[1].delta_p_hike is None
    assert any("3 of 4" in item for item in section.warnings)


def test_parse_mpt_xlsx_rejects_invalid_payloads() -> None:
    with pytest.raises(IntelProviderError, match="invalid XLSX payload"):
        parse_mpt_xlsx(b"not an xlsx")
    rows = _fixture_rows()
    reference = str(_serial(STARTS[0]))
    for row in rows:
        if (
            row[0] == OBSERVATION_DATE
            and row[1] == reference
            and row[3] == "Prob: cut"
        ):
            row[4] = "20.00"
            break
    with pytest.raises(IntelProviderError, match="sum to 100"):
        parse_mpt_xlsx(_xlsx(rows))
    rows = _fixture_rows()
    filtered = [
        row
        for row in rows
        if not (
            row[0] == OBSERVATION_DATE
            and row[1] == reference
            and row[3] == f"Prob: {TARGET_RANGE}"
        )
    ]
    with pytest.raises(IntelProviderError, match="missing MPT fields"):
        parse_mpt_xlsx(_xlsx(filtered))
    rows = _fixture_rows()
    duplicate = next(
        row
        for row in rows
        if row[0] == OBSERVATION_DATE
        and row[1] == reference
        and row[3] == "Rate: mean"
    )
    rows.append(list(duplicate))
    with pytest.raises(IntelProviderError, match="duplicate field"):
        parse_mpt_xlsx(_xlsx(rows))


def test_mpt_provider_fetches_with_expected_headers() -> None:
    seen: dict[str, str] = {}
    payload = _xlsx(_fixture_rows())

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["accept"] = request.headers.get("accept", "")
        seen["user_agent"] = request.headers.get("user-agent", "")
        return httpx.Response(
            200,
            content=payload,
            headers={
                "content-type": (
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                )
            },
        )

    with _mock_client(handler) as client:
        provider = AtlantaFedMptProvider(client=client)
        snapshot = provider.fetch()
    assert snapshot.latest.observation_date == OBSERVATION_DATE
    assert seen["url"] == MPT_DATA_URL
    assert "spreadsheetml" in seen["accept"]
    assert seen["user_agent"].startswith("JARVIS/0.1")


def test_mpt_provider_rejects_http_content_and_size_failures() -> None:
    def status_failure(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    with _mock_client(status_failure) as client:
        with pytest.raises(IntelProviderError, match="HTTP 503"):
            AtlantaFedMptProvider(client=client).fetch()

    def html_response(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"<html></html>",
            headers={"content-type": "text/html"},
        )

    with _mock_client(html_response) as client:
        with pytest.raises(IntelProviderError, match="non-XLSX"):
            AtlantaFedMptProvider(client=client).fetch()

    def oversized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"PK\x03\x04" + b"x" * 2_000,
            headers={"content-type": "application/octet-stream"},
        )

    with _mock_client(oversized) as client:
        with pytest.raises(IntelProviderError, match="size limit"):
            AtlantaFedMptProvider(
                client=client, max_response_bytes=1_024
            ).fetch()


def test_effr_parser_selects_latest_and_rejects_bad_rows() -> None:
    payload = (
        "Effective Date,Rate Type,Rate (%),Target Rate From (%),"
        "Target Rate To (%)\n"
        "12/17/2026,EFFR,4.14,4.00,4.25\n"
        "12/18/2026,OBFR,4.10,4.00,4.25\n"
        "12/18/2026,EFFR,4.14,4.00,4.25\n"
    ).encode("utf-8")
    assert parse_effr_csv(payload) == _effr()
    with pytest.raises(IntelProviderError, match="no EFFR rows"):
        parse_effr_csv(
            b"Effective Date,Rate Type,Rate (%),Target Rate From (%),"
            b"Target Rate To (%)\n12/21/2026,OBFR,4.10,4.00,4.25\n"
        )
    with pytest.raises(IntelProviderError, match="invalid"):
        parse_effr_csv(
            b"Effective Date,Rate Type,Rate (%),Target Rate From (%),"
            b"Target Rate To (%)\n12/21/2026,EFFR,4.14,4.25,4.00\n"
        )
    with pytest.raises(IntelProviderError, match="missing columns"):
        parse_effr_csv(b"Effective Date,Rate Type\n12/21/2026,EFFR\n")


def test_effr_provider_checks_request_contract() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url).split("?")[0]
        seen["start"] = request.url.params.get("startDate", "")
        seen["end"] = request.url.params.get("endDate", "")
        seen["accept"] = request.headers.get("accept", "")
        seen["user_agent"] = request.headers.get("user-agent", "")
        return httpx.Response(
            200,
            content=(
                "Effective Date,Rate Type,Rate (%),Target Rate From (%),"
                "Target Rate To (%)\n"
                "12/18/2026,EFFR,4.14,4.00,4.25\n"
            ).encode("utf-8"),
            headers={"content-type": "text/csv;charset=utf-8"},
        )

    with _mock_client(handler) as client:
        provider = NyFedEffrProvider(client=client, now=lambda: NOW)
        assert provider.fetch(date(2026, 12, 18)) == _effr()
    assert seen["url"] == NY_FED_SOURCE_URL
    assert seen["start"] == "2026-12-04"
    assert seen["end"] == "2026-12-18"
    assert seen["accept"] == "text/csv"
    assert seen["user_agent"].startswith("JARVIS/0.1")

    def bad_type(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"{}",
            headers={"content-type": "application/json"},
        )

    with _mock_client(bad_type) as client:
        with pytest.raises(IntelProviderError, match="non-CSV"):
            NyFedEffrProvider(client=client, now=lambda: NOW).fetch()


def test_service_refresh_cache_missing_error_and_staleness(
    tmp_path: Path,
) -> None:
    snapshot = _snapshot()

    class FakeMpt:
        def fetch(self):
            return snapshot

    class FakeEffr:
        def __init__(self) -> None:
            self.dates: list[date | None] = []

        def fetch(self, observation_date: date | None = None) -> EffrSnapshot:
            self.dates.append(observation_date)
            return _effr()

    fake_effr = FakeEffr()
    cache_path = tmp_path / "fed_market_path.json"
    service = FedMarketService(
        mpt_provider=FakeMpt(),
        effr_provider=fake_effr,
        cache_path=cache_path,
        stale_after_days=5,
        now=lambda: NOW,
    )
    report = service.build(refresh=True)
    assert fake_effr.dates == [date(2026, 12, 18)]
    assert report.market_path == _section()
    assert report.provenance.state is DataState.OK
    assert report.market_path is not None
    saved = save_fed_market_path(report.market_path, cache_path)
    assert saved == cache_path
    read_back = FedMarketService(
        cache_path=cache_path,
        stale_after_days=5,
        now=lambda: NOW,
    ).build()
    assert read_back.market_path == section_from_report(report)

    missing = FedMarketService(
        cache_path=tmp_path / "missing.json",
        now=lambda: NOW,
    ).build()
    assert missing.market_path is None
    assert missing.provenance.state is DataState.MISSING
    assert missing.provenance.warnings == (MISSING_FED_PATH_WARNING,)

    class FailingMpt:
        def fetch(self):
            raise RuntimeError("upstream boom")

    failed = FedMarketService(
        mpt_provider=FailingMpt(),
        effr_provider=FakeEffr(),
        cache_path=cache_path,
        now=lambda: NOW,
    ).build(refresh=True)
    assert failed.market_path is not None
    assert failed.market_path.state is DataState.ERROR
    assert failed.market_path.windows == ()
    assert failed.market_path.effr is None
    assert "upstream boom" in failed.market_path.warnings[0]
    assert failed.provenance.state is DataState.ERROR

    section = _section()
    stale = apply_fed_market_path_staleness(
        section,
        now=NOW + timedelta(days=6),
        stale_after_days=5,
    )
    assert stale.state is DataState.STALE
    assert any("MPT observation 2026-12-18" in item for item in stale.warnings)
    fresh = apply_fed_market_path_staleness(
        stale,
        now=NOW,
        stale_after_days=5,
    )
    assert fresh.state is DataState.OK
    assert not any("staleness" in item for item in fresh.warnings)

    mismatch_effr = EffrSnapshot(
        effective_date="2026-12-21",
        rate_pct=4.14,
        target_lower_pct=4.25,
        target_upper_pct=4.50,
    )
    mismatch = build_fed_market_path(
        snapshot,
        mismatch_effr,
        fetched_at=NOW,
    )
    checked = apply_fed_market_path_staleness(
        mismatch,
        now=NOW,
        stale_after_days=5,
    )
    assert checked.state is DataState.STALE
    assert any(
        "differs from NY Fed target range 4.25%-4.50%" in item
        for item in checked.warnings
    )


def section_from_report(report: FedMarketReport) -> FedMarketPath:
    assert report.market_path is not None
    return report.market_path


def test_render_fed_text_includes_sources_caveat_and_error_state(
    tmp_path: Path,
) -> None:
    snapshot = _snapshot()

    class FakeMpt:
        def fetch(self):
            return snapshot

    class FakeEffr:
        def fetch(self, observation_date: date | None = None) -> EffrSnapshot:
            return _effr()

    report = FedMarketService(
        mpt_provider=FakeMpt(),
        effr_provider=FakeEffr(),
        cache_path=tmp_path / "fed.json",
        now=lambda: NOW,
    ).build(refresh=True)
    text = render_fed_market_text(report)
    assert "Fed market path (quarterly SOFR-implied)" in text
    assert "As of 2026-12-18" in text
    assert "2027Q1 (starts 2027-03-17)" in text
    assert "P(in range) 3.52%" in text
    assert (
        "repricing mean -1.00 bps, cut -1.00 pp, in-range -1.00 pp, "
        "hike +2.00 pp"
    ) in text
    assert "NY Fed EFFR 4.14%" in text
    assert "not single-meeting FedWatch odds" in text
    assert "Not a decision input" in text
    assert "Source: Federal Reserve Bank of Atlanta" in text
    assert "License:" in text

    error_section = error_fed_market_path("upstream boom", fetched_at=NOW)
    error_report = FedMarketReport(
        as_of=NOW.isoformat(timespec="seconds"),
        methodology_version=FED_MARKET_PATH_METHODOLOGY_VERSION,
        market_path=error_section,
        provenance=Provenance(
            sources=(),
            state=DataState.ERROR,
            warnings=error_section.warnings,
        ),
    )
    error_text = render_fed_market_text(error_report)
    assert "State: error" in error_text
    assert "No numeric values are shown" in error_text
    assert "upstream boom" in error_text
    missing_report = FedMarketService(
        cache_path=tmp_path / "missing.json",
        now=lambda: NOW,
    ).build()
    missing_text = render_fed_market_text(missing_report)
    assert "State: missing" in missing_text
    assert MISSING_FED_PATH_WARNING in missing_text


def test_cli_intel_fed_refreshes_saves_reads_and_rejects_bad_usage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import jarvis_ext.intel.fed as fed_package

    real_service = fed_package.FedMarketService

    def fake_service(**kwargs: object):
        kwargs.setdefault("now", lambda: NOW)
        return real_service(**kwargs)

    monkeypatch.setattr(fed_package, "FedMarketService", fake_service)
    snapshot = _snapshot()
    created: dict[str, object] = {}
    closed: list[str] = []

    class FakeMpt:
        def __init__(self, **kwargs: object) -> None:
            created["mpt"] = kwargs

        def fetch(self):
            return snapshot

        def close(self) -> None:
            closed.append("mpt")

    class FakeEffr:
        def __init__(self, **kwargs: object) -> None:
            created["effr"] = kwargs

        def fetch(self, observation_date: date | None = None) -> EffrSnapshot:
            return _effr()

        def close(self) -> None:
            closed.append("effr")

    monkeypatch.setattr(fed_package, "AtlantaFedMptProvider", FakeMpt)
    monkeypatch.setattr(fed_package, "NyFedEffrProvider", FakeEffr)
    cache_dir = tmp_path / "cache"
    config = tmp_path / "jarvis.toml"
    config.write_text(
        "[intel.fed]\n"
        f'cache_dir = "{cache_dir.as_posix()}"\n'
        "timeout_seconds = 12\n"
        "max_response_bytes = 1000000\n"
        "stale_after_days = 5\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config))
    monkeypatch.delenv("JARVIS_INTEL_CACHE_DIR", raising=False)

    code = main(["intel", "fed", "--refresh", "--save", "--format", "json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["market_path"]["state"] == "ok"
    assert len(payload["market_path"]["windows"]) == 4
    assert payload["saved_path"] == str(
        (cache_dir / "fed_market_path.json").resolve()
    )
    assert "saved Fed market path" in captured.err
    assert created["mpt"] == {
        "timeout_seconds": 12.0,
        "max_response_bytes": 1_000_000,
    }
    assert created["effr"] == {
        "timeout_seconds": 12.0,
        "max_response_bytes": 1_000_000,
    }
    assert sorted(closed) == ["effr", "mpt"]
    assert load_fed_market_path(cache_dir / "fed_market_path.json") is not None

    code = main(["intel", "fed"])
    captured = capsys.readouterr()
    assert code == 0
    assert "Fed market path (quarterly SOFR-implied)" in captured.out
    assert "2027Q1" in captured.out

    code = main(["intel", "fed", "--save"])
    captured = capsys.readouterr()
    assert code == 1
    assert "requires --refresh" in captured.err

    disabled = tmp_path / "disabled.toml"
    disabled.write_text("[intel.fed]\nenabled = false\n", encoding="utf-8")
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(disabled))
    code = main(["intel", "fed"])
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


def test_dashboard_loads_fed_panel_read_only_and_escapes_warnings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "home"))
    cache_dir = tmp_path / "intel-cache"
    monkeypatch.setenv("JARVIS_INTEL_CACHE_DIR", str(cache_dir))
    section = _section()
    save_fed_market_path(section, cache_dir / "fed_market_path.json")
    data = _dashboard()
    assert data.fed_market_path == section
    payload = data.to_dict()
    assert payload["fed_market_path"]["windows"][0]["reference_start"] == (
        "2027-03-17"
    )
    html = render_dashboard(data)
    assert "Fed market path (SOFR-implied)" in html
    assert "2027Q1" in html
    assert "3.52%" in html
    assert "not single-meeting FedWatch odds" in html

    disabled_path = tmp_path / "disabled.toml"
    disabled_path.write_text(
        "[intel.fed]\nenabled = false\n",
        encoding="utf-8",
    )
    disabled = _dashboard(config_path=disabled_path)
    assert disabled.fed_market_path is None

    hostile = replace(
        section,
        warnings=("<script>alert(1)</script>",),
    )
    hostile_html = render_dashboard(
        _dashboard(fed_market_path_loader=lambda: hostile)
    )
    assert "<script>" not in hostile_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in hostile_html

    (cache_dir / "fed_market_path.json").write_text("{bad", encoding="utf-8")
    broken = _dashboard()
    assert broken.fed_market_path is None
    assert any(
        "Fed market path is unavailable" in item
        for item in broken.warnings
    )
