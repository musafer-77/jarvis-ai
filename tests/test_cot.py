from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.cot import (
    CotCacheError,
    CotCacheRecord,
    build_cot_context,
    default_cot_cache_path,
    load_cot_cache,
    load_cot_context,
    render_cot_text,
    save_cot_context,
)
from jarvis_ext.data.cot import (
    COT_GOLD_CODE,
    CftcCotProvider,
    CotError,
    CotReport,
    CotResult,
)


def _row(
    report_date: str,
    *,
    open_interest: int = 349_733,
    noncommercial_long: int = 205_002,
    noncommercial_short: int = 53_764,
    noncommercial_spread: int = 53_635,
    commercial_long: int = 50_639,
    commercial_short: int = 222_229,
    nonreportable_long: int = 40_457,
    nonreportable_short: int = 20_105,
    code: str = COT_GOLD_CODE,
) -> dict[str, object]:
    return {
        "review_date_as_yyyy_mm_dd": report_date,
        "report_date_as_yyyy_mm_dd": report_date,
        "cftc_contract_market_code": code,
        "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
        "open_interest_all": str(open_interest),
        "noncomm_positions_long_all": str(noncommercial_long),
        "noncomm_positions_short_all": str(noncommercial_short),
        "noncomm_postions_spread_all": str(noncommercial_spread),
        "comm_positions_long_all": str(commercial_long),
        "comm_positions_short_all": str(commercial_short),
        "nonrept_positions_long_all": str(nonreportable_long),
        "nonrept_positions_short_all": str(nonreportable_short),
    }


def _client(handler) -> httpx.Client:
    return httpx.Client(
        base_url="https://publicreporting.cftc.gov",
        transport=httpx.MockTransport(handler),
    )


def _report(report_date: str, **overrides: int) -> CotReport:
    values = {
        "open_interest": 349_733,
        "noncommercial_long": 205_002,
        "noncommercial_short": 53_764,
        "noncommercial_spread": 53_635,
        "commercial_long": 50_639,
        "commercial_short": 222_229,
        "nonreportable_long": 40_457,
        "nonreportable_short": 20_105,
    }
    values.update(overrides)
    return CotReport(
        report_date=date.fromisoformat(report_date),
        contract_code=COT_GOLD_CODE,
        market="GOLD - COMMODITY EXCHANGE INC.",
        **values,
    )


def _result(*reports: CotReport) -> CotResult:
    return CotResult(
        reports=tuple(reports),
        fetched_at="2026-12-11T03:00:00+00:00",
    )


def test_cftc_provider_filters_parses_and_dedupes() -> None:
    seen: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["where"] = request.url.params.get("$where")
        seen["order"] = request.url.params.get("$order")
        seen["limit"] = request.url.params.get("$limit")
        return httpx.Response(
            200,
            json=[
                _row("2026-12-01T00:00:00.000"),
                _row("2026-12-01T00:00:00.000", open_interest=1),
                _row("2026-11-24T00:00:00.000", open_interest=373_563),
                _row("2026-11-17T00:00:00.000", code="999999"),
                {
                    **_row("2026-11-10T00:00:00.000"),
                    "open_interest_all": "not-a-number",
                },
            ],
        )

    provider = CftcCotProvider(client=_client(handler))
    result = provider.fetch(weeks=2)

    assert seen["where"] is not None
    assert COT_GOLD_CODE in seen["where"]
    assert "FutOnly" in seen["where"]
    assert seen["order"] == "report_date_as_yyyy_mm_dd DESC"
    assert seen["limit"] == "2"
    assert [report.report_date.isoformat() for report in result.reports] == [
        "2026-12-01",
        "2026-11-24",
    ]
    latest = result.reports[0]
    assert latest.open_interest == 349_733
    assert latest.noncommercial_net == 151_238
    assert latest.commercial_net == -171_590
    assert latest.nonreportable_net == 20_352
    assert result.warnings == (
        "Ignored 2 malformed CFTC report row(s).",
    )


def test_cftc_provider_rejects_http_and_empty_payloads() -> None:
    def failed(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    with pytest.raises(CotError, match="HTTP 503"):
        CftcCotProvider(client=_client(failed)).fetch()

    def empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    with pytest.raises(CotError, match="no usable"):
        CftcCotProvider(client=_client(empty)).fetch()


def test_build_cot_context_computes_latest_and_weekly_changes() -> None:
    context = build_cot_context(
        _result(
            _report("2026-12-01"),
            _report(
                "2026-11-24",
                open_interest=373_563,
                noncommercial_long=202_707,
                noncommercial_short=45_358,
                commercial_long=64_935,
                commercial_short=245_735,
                nonreportable_long=43_019,
                nonreportable_short=19_568,
            ),
        ),
        as_of="2026-12-11T02:00:00+00:00",
    )

    assert context.report_date == "2026-12-01"
    assert context.lag_days == 10
    assert context.noncommercial_net == 151_238
    assert context.noncommercial_net_change == -6_111
    assert context.open_interest_change == -23_830
    assert context.commercial_net == -171_590
    assert context.commercial_net_change == 9_210
    assert context.nonreportable_net == 20_352
    assert context.nonreportable_net_change == -3_099
    assert context.prior_report_date == "2026-11-24"
    assert context.noncommercial_long_short_ratio == pytest.approx(
        3.813, abs=0.0001
    )
    assert len(context.weeks) == 2
    assert context.weeks[0].report_date == "2026-12-01"
    assert context.warnings == ()
    assert "Context only" in render_cot_text(context)
    assert "GOLD" in render_cot_text(context)


def test_build_cot_context_filters_future_reports_and_warns_on_lag() -> None:
    context = build_cot_context(
        _result(
            _report("2026-12-08"),
            _report("2026-12-01"),
        ),
        as_of="2026-12-05T12:00:00+00:00",
    )

    assert context.report_date == "2026-12-01"
    assert context.prior_report_date is None
    assert context.noncommercial_net_change is None
    assert any("Prior CFTC week" in item for item in context.warnings)

    stale = build_cot_context(
        _result(_report("2026-12-01")),
        as_of="2026-12-20T12:00:00+00:00",
    )
    assert stale.lag_days == 19
    assert any("19 days old" in item for item in stale.warnings)


def test_cot_cache_round_trip_and_version_validation(tmp_path) -> None:
    context = build_cot_context(
        _result(_report("2026-12-01")),
        as_of="2026-12-11T02:00:00+00:00",
    )
    path = tmp_path / "cot.json"
    saved = save_cot_context(context, path)

    assert saved == path
    record = load_cot_cache(path)
    assert isinstance(record, CotCacheRecord)
    assert record.context == context
    assert load_cot_context(path) == context
    assert load_cot_cache(tmp_path / "missing.json") is None

    path.write_text('{"version": 99}', encoding="utf-8")
    with pytest.raises(CotCacheError, match="unsupported COT cache version"):
        load_cot_cache(path)


def test_cot_cache_rejects_repo_local_path(monkeypatch) -> None:
    monkeypatch.setenv("JARVIS_COT_CACHE_PATH", "cot.json")
    with pytest.raises(CotCacheError, match="inside the repository"):
        default_cot_cache_path()


def test_cot_cli_saves_and_reads_cache(
    tmp_path, monkeypatch, capsys
) -> None:
    context = build_cot_context(
        _result(_report("2026-12-01")),
        as_of="2026-12-11T02:00:00+00:00",
    )

    class FakeProvider:
        def fetch(self, *, weeks: int = 12) -> CotResult:
            assert weeks == 3
            return _result(_report("2026-12-01"))

    monkeypatch.setenv("JARVIS_COT_CACHE_PATH", str(tmp_path / "cot.json"))
    monkeypatch.setattr(
        "jarvis_ext.data.get_cot_provider",
        lambda: FakeProvider(),
    )

    assert main(["cot", "--weeks", "3", "--save", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["report_date"] == "2026-12-01"
    assert payload["saved_path"] == str(tmp_path / "cot.json")
    assert (tmp_path / "cot.json").exists()

    assert main(["cot", "--cache-only", "--format", "json"]) == 0
    cached = json.loads(capsys.readouterr().out)
    assert cached["report_date"] == context.report_date
    assert cached["noncommercial_net"] == context.noncommercial_net


def test_cot_cli_requires_cache_for_cache_only(
    tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.setenv("JARVIS_COT_CACHE_PATH", str(tmp_path / "missing.json"))

    assert main(["cot", "--cache-only"]) == 1
    assert "no cached COT context" in capsys.readouterr().err
