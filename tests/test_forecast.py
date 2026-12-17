from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.data.price import PriceBar, PriceSeries
from jarvis_ext.forecast import (
    GOLD_DIRECTION_5D,
    Forecast,
    ForecastError,
    ForecastResolver,
    ForecastStore,
    Resolution,
    Rule,
    build_forecast,
    build_scorecard,
    default_forecast_path,
    issue_forecasts,
    load_forecast_config,
    load_scorecard,
    render_forecast_list,
    render_resolution_report,
    render_scorecard,
    validate_forecast_for_rule,
)
from jarvis_ext.history import SnapshotHistoryRecord, SnapshotStore

NOW = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)


def _record(**overrides: object) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": 1,
        "recorded_at": "2026-12-01T00:00:00+00:00",
        "generated_at": "2026-12-01T00:00:00+00:00",
        "rules_version": "gold_snapshot_v6",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "bullish_trend",
        "close": 100.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 0,
        "reaction_events": 0,
        "payload_sha256": "a" * 64,
        "payload_json": json.dumps(
            {"technical": {"as_of": "2026-12-01", "close": 100.0}}
        ),
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


def _forecast(
    index: int,
    *,
    bias: str = "buy_bias",
    probability: float = 0.55,
    revision: int = 1,
    supersedes_id: int | None = None,
) -> Forecast:
    return Forecast(
        id=index,
        forecast_id=f"fc_test_{index:03d}",
        question="Will XAU/USD close higher?",
        rule_id=GOLD_DIRECTION_5D.rule_id,
        rule_version=GOLD_DIRECTION_5D.rule_version,
        domain=GOLD_DIRECTION_5D.domain,
        probability=probability,
        deadline="2026-12-06",
        status="pending",
        evidence={"bias": bias},
        methodology_version=GOLD_DIRECTION_5D.methodology_version,
        symbol="XAU/USD",
        baseline_date="2026-12-01",
        baseline_close=100.0,
        horizon_days=5,
        issued_at="2026-12-01T00:00:00+00:00",
        revision=revision,
        supersedes_id=supersedes_id,
    )


def _resolution(
    index: int,
    status: str,
    *,
    probability: float = 0.55,
    bias: str = "buy_bias",
) -> tuple[Forecast, Resolution]:
    forecast = _forecast(index, bias=bias, probability=probability)
    resolution = Resolution(
        id=index,
        forecast_id=forecast.forecast_id,
        forecast_revision=forecast.revision,
        status=status,  # type: ignore[arg-type]
        resolved_at="2026-12-07T00:00:00+00:00",
        evidence={"outcome": status},
    )
    return forecast, resolution


def _bar(day: str, close: float) -> PriceBar:
    return PriceBar(
        datetime=day,
        open=close,
        high=close,
        low=close,
        close=close,
    )


def _series(*bars: PriceBar, fetched_at: str = "2026-12-10T00:00:00+00:00") -> PriceSeries:
    return PriceSeries(
        symbol="XAU/USD",
        interval="1day",
        source="fake",
        fetched_at=fetched_at,
        bars=bars,
    )


class _Provider:
    name = "fake"

    def __init__(
        self,
        series: PriceSeries | None = None,
        error: Exception | None = None,
    ) -> None:
        self.series = series
        self.error = error
        self.calls: list[tuple[str, str, int]] = []

    def time_series(
        self,
        symbol: str,
        *,
        interval: str = "1day",
        outputsize: int = 250,
    ) -> PriceSeries:
        self.calls.append((symbol, interval, outputsize))
        if self.error is not None:
            raise self.error
        if self.series is None:
            raise AssertionError("series was not configured")
        return self.series


def test_fixed_rule_probabilities_and_validation() -> None:
    assert GOLD_DIRECTION_5D.probability_for("buy_bias") == 0.55
    assert GOLD_DIRECTION_5D.probability_for("sell_bias") == 0.45
    assert GOLD_DIRECTION_5D.probability_for("wait_bias") is None
    with pytest.raises(ValueError):
        Rule(
            rule_id="bad",
            rule_version="v1",
            domain="gold",
            question="Bad?",
            horizon_days=5,
            probabilities=(("buy_bias", 1.1),),
        )
    with pytest.raises(ValueError):
        Rule(
            rule_id="bad",
            rule_version="v1",
            domain="gold",
            question="Bad?",
            horizon_days=5,
            probabilities=(("buy_bias", 0.5), ("buy_bias", 0.5)),
        )


def test_build_forecast_is_fixed_idempotent_and_eligibility_scoped() -> None:
    first = build_forecast(
        _record(id=1),
        issued_at="2026-12-01T01:00:00+00:00",
    )
    second = build_forecast(
        _record(id=2, close=101.0),
        issued_at="2026-12-01T02:00:00+00:00",
    )
    assert first is not None
    assert second is not None
    assert first.forecast_id == second.forecast_id
    assert first.probability == 0.55
    assert first.domain == "gold"
    assert first.deadline == "2026-12-06"
    assert first.baseline_date == "2026-12-01"
    assert "2026-12-06" in first.question
    assert build_forecast(_record(bias="wait_bias")) is None
    assert build_forecast(_record(interval="1h")) is None
    sell = build_forecast(_record(bias="sell_bias"))
    assert sell is not None
    assert sell.probability == 0.45
    assert sell.forecast_id == first.forecast_id
    validate_forecast_for_rule(first)
    with pytest.raises(ValueError):
        validate_forecast_for_rule(replace(first, probability=0.6))
    with pytest.raises(ValueError):
        validate_forecast_for_rule(replace(first, deadline="2026-12-07"))


def test_issue_forecasts_dry_run_does_not_create_store(tmp_path: Path) -> None:
    path = tmp_path / "forecast.sqlite3"
    store = ForecastStore(path)
    report = issue_forecasts(
        _record(),
        store,
        persist=False,
        issued_at="2026-12-01T00:00:00+00:00",
    )
    assert report.created == 0
    assert report.existing == 0
    assert len(report.forecasts) == 1
    assert not path.exists()

    empty = issue_forecasts(None, store)
    assert empty.forecasts == ()
    assert empty.warnings


def test_store_is_append_only_and_issuance_is_idempotent(tmp_path: Path) -> None:
    store = ForecastStore(tmp_path / "forecast.sqlite3")
    report = issue_forecasts(
        _record(),
        store,
        issued_at="2026-12-01T00:00:00+00:00",
    )
    assert report.created == 1
    saved = report.forecasts[0]
    assert saved.id is not None

    repeated = issue_forecasts(
        _record(id=2),
        store,
        issued_at="2026-12-01T01:00:00+00:00",
    )
    assert repeated.created == 0
    assert repeated.existing == 1
    assert repeated.forecasts[0].id == saved.id

    revised, created = store.revise(saved, supersedes_id=saved.id)
    assert created is True
    assert revised.revision == 2
    assert revised.supersedes_id == saved.id
    assert len(store.family_revisions(saved.forecast_id)) == 2
    assert store.list()[0].revision == 2
    assert len(store.latest()) == 1


def test_resolver_yes_no_void_and_pending_paths() -> None:
    forecast = build_forecast(
        _record(),
        issued_at="2026-12-01T00:00:00+00:00",
    )
    assert forecast is not None

    yes_provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-06", 101.0),
            _bar("2026-12-07", 102.0),
            _bar("2026-12-10", 200.0),
        )
    )
    report = ForecastResolver(yes_provider, now=lambda: NOW).resolve([forecast])
    assert len(report.resolutions) == 1
    assert report.resolutions[0].status == "yes"
    assert report.resolutions[0].evidence["target_date"] == "2026-12-06"
    assert report.resolutions[0].evidence["target_close"] == 101.0
    assert yes_provider.calls == [("XAU/USD", "1day", 250)]

    no_provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-06", 100.0),
        )
    )
    no_report = ForecastResolver(no_provider, now=lambda: NOW).resolve([forecast])
    assert no_report.resolutions[0].status == "no"

    aged_provider = _Provider(
        _series(
            _bar("2026-12-03", 100.0),
            _bar("2026-12-06", 101.0),
        )
    )
    aged_report = ForecastResolver(aged_provider, now=lambda: NOW).resolve(
        [forecast]
    )
    assert aged_report.resolutions[0].status == "yes"
    assert aged_report.resolutions[0].evidence["baseline_bar_close"] is None
    assert aged_report.resolutions[0].evidence["target_close"] == 101.0

    unsigned_provider = _Provider(
        _series(
            _bar("2026-12-02", 100.0),
            _bar("2026-12-03", 100.0),
            _bar("2026-12-06", 99.0),
        )
    )
    unsigned_report = ForecastResolver(
        unsigned_provider,
        now=lambda: NOW,
    ).resolve([forecast])
    assert unsigned_report.resolutions[0].status == "no"
    assert unsigned_report.resolutions[0].evidence["target_close"] == 99.0

    pending_provider = _Provider(
        _series(_bar("2026-12-01", 100.0))
    )
    pending_report = ForecastResolver(pending_provider, now=lambda: NOW).resolve(
        [forecast]
    )
    assert pending_report.resolutions == ()
    assert pending_report.warnings
    assert "remains pending" in pending_report.warnings[0]

    future_provider = _Provider(
        _series(_bar("2026-12-01", 100.0), _bar("2026-12-02", 101.0))
    )
    future_report = ForecastResolver(
        future_provider,
        now=lambda: NOW.replace(day=2),
    ).resolve([forecast])
    assert future_report.resolutions == ()
    assert future_report.warnings == ()

    error_provider = _Provider(
        error=RuntimeError("temporary outage api_key=abc123")
    )
    error_report = ForecastResolver(
        error_provider,
        now=lambda: NOW,
    ).resolve([forecast])
    assert error_report.resolutions == ()
    assert "temporary outage" in error_report.warnings[0]
    assert "abc123" not in error_report.warnings[0]


def test_store_resolution_roundtrip_and_pending_updates(tmp_path: Path) -> None:
    store = ForecastStore(tmp_path / "forecast.sqlite3")
    forecast = issue_forecasts(
        _record(),
        store,
        issued_at="2026-12-01T00:00:00+00:00",
    ).forecasts[0]
    resolution = Resolution(
        forecast_id=forecast.forecast_id,
        forecast_revision=forecast.revision,
        status="yes",
        resolved_at="2026-12-07T00:00:00+00:00",
        evidence={"target_date": "2026-12-06", "target_close": 101.0},
    )
    saved, created = store.save_resolution(resolution)
    assert created is True
    assert saved.id is not None
    assert store.latest_resolution(forecast.forecast_id, 1) == saved
    assert store.pending() == ()
    assert store.latest()[0].status == "yes"
    assert store.resolutions()[0].status == "yes"
    repeated, repeated_created = store.save_resolution(
        replace(resolution, status="no")
    )
    assert repeated_created is False
    assert repeated == saved
    assert len(store.resolutions()) == 1
    with pytest.raises(ForecastError):
        store.save_resolution(
            replace(resolution, forecast_id="fc_missing")
        )


def test_forecast_and_resolution_evidence_is_redacted() -> None:
    forecast = _forecast(1)
    with_secret = replace(
        forecast,
        evidence={"note": "api_key=abc123", "nested": ["password: hunter2"]},
    )
    assert with_secret.evidence == {
        "note": "api_key=***",
        "nested": ["password=***"],
    }
    assert with_secret.domain == "gold"
    resolution = Resolution(
        forecast_id=with_secret.forecast_id,
        forecast_revision=1,
        status="yes",
        resolved_at="2026-12-07T00:00:00+00:00",
        evidence={"note": "token=abc123"},
    )
    assert resolution.evidence == {"note": "token=***"}


def test_scorecard_minimums_and_void_exclusion() -> None:
    forecasts: list[Forecast] = []
    resolutions: list[Resolution] = []
    for index in range(1, 17):
        forecast, resolution = _resolution(
            index,
            "yes" if index <= 8 else "no",
            probability=0.55,
        )
        forecasts.append(forecast)
        resolutions.append(resolution)
    for index in range(17, 21):
        forecast, resolution = _resolution(index, "void")
        forecasts.append(forecast)
        resolutions.append(resolution)
    pending = _forecast(21)
    forecasts.append(pending)

    card = build_scorecard(
        forecasts,
        resolutions,
        min_families=10,
        min_yes=5,
        min_no=5,
        generated_at="2026-12-10T00:00:00+00:00",
    )
    assert len(card.slices) == 1
    item = card.slices[0]
    assert item.families == 21
    assert item.resolvable == 16
    assert item.pending == 1
    assert item.yes == 8
    assert item.no == 8
    assert item.void == 4
    assert item.measurable is True
    assert item.void_rate == 4 / 20
    assert item.brier == pytest.approx(
        (8 * (0.55 - 1) ** 2 + 8 * 0.55**2) / 16
    )
    assert item.wilson_low is not None
    assert item.wilson_high is not None
    assert 0.0 <= item.wilson_low < 0.5 < item.wilson_high <= 1.0

    strict = build_scorecard(
        forecasts,
        resolutions,
        min_families=30,
        min_yes=5,
        min_no=5,
    )
    assert strict.slices[0].measurable is False
    assert strict.slices[0].brier is None


def test_scorecard_uses_latest_family_revision_and_resolution() -> None:
    first = _forecast(1, probability=0.55)
    revised = replace(
        first,
        id=2,
        revision=2,
        supersedes_id=1,
        probability=0.45,
        evidence={"bias": "sell_bias"},
    )
    resolution = Resolution(
        id=3,
        forecast_id=first.forecast_id,
        forecast_revision=2,
        status="yes",
        resolved_at="2026-12-07T00:00:00+00:00",
        evidence={},
    )
    card = build_scorecard(
        [first, revised],
        [resolution],
        min_families=1,
        min_yes=1,
        min_no=0,
    )
    item = card.slices[0]
    assert item.families == 1
    assert item.yes == 1
    assert item.pending == 0
    assert item.brier == pytest.approx((0.45 - 1) ** 2)


def test_load_scorecard_reads_empty_store_without_creating_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "forecast.sqlite3"
    card = load_scorecard(ForecastStore(path))
    assert card.slices == ()
    assert not path.exists()


def test_forecast_config_loading(tmp_path: Path) -> None:
    target = tmp_path / "jarvis.toml"
    target.write_text(
        "[forecast]\nenabled = false\ndb_path = \"  \"\n",
        encoding="utf-8",
    )
    config = load_forecast_config(target)
    assert config.enabled is False
    assert config.db_path is None
    target.write_text("[forecast]\nwat = 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_forecast_config(target)
    target.write_text("[forecast]\nenabled = \"no\"\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_forecast_config(target)


def test_default_forecast_path_rejects_repository(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JARVIS_FORECAST_DB", str(tmp_path / "forecast.sqlite3"))
    assert default_forecast_path() == (tmp_path / "forecast.sqlite3").resolve()
    repo_path = Path(__file__).resolve().parents[1] / "forecast.sqlite3"
    with pytest.raises(ForecastError):
        default_forecast_path(repo_path)


def test_format_outputs_are_bounded_text_and_json() -> None:
    forecast = _forecast(1)
    assert "Forecast journal: 1 family" in render_forecast_list((forecast,))
    assert "p=0.55" in render_forecast_list((forecast,))
    report = ForecastResolver(
        _Provider(
            _series(
                _bar("2026-12-01", 100.0),
                _bar("2026-12-06", 101.0),
            )
        ),
        now=lambda: NOW,
    ).resolve([forecast])
    text = render_resolution_report(report)
    assert "YES" in text
    assert "target=2026-12-06" in text

    card = build_scorecard(
        [forecast],
        [report.resolutions[0]],
        min_families=1,
        min_yes=1,
        min_no=0,
    )
    score_text = render_scorecard(card)
    assert "Brier:" in score_text
    assert card.to_dict()["slices"][0]["rule_id"] == "gold_direction_5d"


def test_cli_issue_list_scorecard_json_and_read_only_paths(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    forecast_path = tmp_path / "forecast.sqlite3"
    history_path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("JARVIS_FORECAST_DB", str(forecast_path))
    monkeypatch.setenv("JARVIS_SNAPSHOT_DB", str(history_path))
    SnapshotStore(history_path).save(_record())

    assert cli.main(["forecast", "issue", "--save", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] == 1
    assert forecast_path.exists()

    assert cli.main(["forecast", "issue", "--save", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["created"] == 0
    assert payload["existing"] == 1

    assert cli.main(["forecast", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["count"] == 1

    assert cli.main(["forecast", "scorecard", "--json"]) == 0
    card = json.loads(capsys.readouterr().out)
    assert card["slices"][0]["families"] == 1


def test_cli_read_only_does_not_create_forecast_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    forecast_path = tmp_path / "missing.sqlite3"
    monkeypatch.setenv("JARVIS_FORECAST_DB", str(forecast_path))
    assert cli.main(["forecast", "list"]) == 0
    assert "No forecasts" in capsys.readouterr().out
    assert not forecast_path.exists()
    assert cli.main(["forecast", "scorecard"]) == 0
    assert "No forecasts" in capsys.readouterr().out
    assert not forecast_path.exists()
