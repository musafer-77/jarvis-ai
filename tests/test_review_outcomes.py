from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from types import SimpleNamespace

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.data.price import PriceBar, PriceSeries
from jarvis_ext.history import (
    HistoryParameters,
    SnapshotHistoryRecord,
    SnapshotStore,
)
from jarvis_ext.review import (
    OutcomeEngine,
    OutcomeParameters,
    group_outcomes,
    parse_horizons,
    summarize_outcomes,
)


def _bar(day: str, close: float) -> PriceBar:
    return PriceBar(
        datetime=day,
        open=close,
        high=close,
        low=close,
        close=close,
    )


def _series(
    *bars: PriceBar,
    symbol: str = "XAU/USD",
    fetched_at: str = "2026-12-09T00:00:00+00:00",
) -> PriceSeries:
    return PriceSeries(
        symbol=symbol,
        interval="1day",
        source="fake",
        fetched_at=fetched_at,
        bars=bars,
    )


def _record(**overrides: object) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": 1,
        "recorded_at": "2026-12-01T00:00:00+00:00",
        "generated_at": "2026-12-01T00:00:00+00:00",
        "rules_version": "gold_snapshot_v5",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "trending_up",
        "close": 100.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 0,
        "reaction_events": 0,
        "payload_sha256": "hash",
        "payload_json": json.dumps(
            {"technical": {"as_of": "2026-12-01", "close": 100.0}}
        ),
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


class _Provider:
    name = "fake"

    def __init__(
        self, series: PriceSeries | None = None, error: Exception | None = None
    ) -> None:
        self.series = series
        self.error = error
        self.calls: list[tuple[str, str, int]] = []

    def time_series(
        self, symbol: str, *, interval: str, outputsize: int
    ) -> PriceSeries:
        self.calls.append((symbol, interval, outputsize))
        if self.error is not None:
            raise self.error
        if self.series is None:
            raise AssertionError("series was not configured")
        return self.series


def test_engine_measures_complete_horizons_by_trading_bars() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
            _bar("2026-12-03", 103.0),
            _bar("2026-12-04", 104.0),
            _bar("2026-12-05", 104.5),
            _bar("2026-12-08", 105.0),
            _bar("2026-12-09", 106.0),
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1, 5))
    ).compute([_record()], computed_at="2026-12-09T12:00:00+00:00")

    assert provider.calls == [("XAU/USD", "1day", 5000)]
    assert [outcome.status for outcome in report.outcomes] == [
        "complete",
        "complete",
    ]
    one_day, five_day = report.outcomes
    assert one_day.baseline_date == "2026-12-01"
    assert one_day.target_date == "2026-12-02"
    assert one_day.return_pct == pytest.approx(2.0)
    assert one_day.directional_correct is True
    assert five_day.target_date == "2026-12-08"
    assert five_day.return_pct == pytest.approx(5.0)
    assert five_day.computed_at == "2026-12-09T12:00:00+00:00"
    assert report.warnings == ()


def test_engine_marks_missing_future_bars_pending() -> None:
    provider = _Provider(_series(_bar("2026-12-01", 100.0)))

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1, 5))
    ).compute([_record()])

    assert [outcome.status for outcome in report.outcomes] == [
        "pending",
        "pending",
    ]
    assert all(
        outcome.error == "target bar is not available yet."
        for outcome in report.outcomes
    )
    assert all(outcome.return_pct is None for outcome in report.outcomes)
    assert len(provider.calls) == 1


def test_engine_marks_baseline_older_than_window_unavailable() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-02", 102.0),
            _bar("2026-12-03", 103.0),
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([_record()])

    outcome = report.outcomes[0]
    assert outcome.status == "unavailable"
    assert outcome.error == "baseline bar is older than the fetched window."


def test_engine_marks_provider_failure_unavailable() -> None:
    provider = _Provider(error=RuntimeError("no data"))

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([_record()])

    outcome = report.outcomes[0]
    assert outcome.status == "unavailable"
    assert outcome.source == "fake"
    assert "price series unavailable" in (outcome.error or "")
    assert report.warnings == (
        "XAU/USD: price series unavailable: no data",
    )


def test_engine_marks_missing_target_pending() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(5,))
    ).compute([_record()])

    outcome = report.outcomes[0]
    assert outcome.status == "pending"
    assert outcome.error == "target bar is not available yet."
    assert report.warnings == ()


def test_engine_excludes_current_partial_daily_bar() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 999.0),
            fetched_at="2026-12-02T12:00:00+00:00",
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([_record()])

    outcome = report.outcomes[0]
    assert outcome.status == "pending"
    assert outcome.target_close is None
    assert outcome.error == "target bar is not available yet."


def test_engine_marks_current_day_baseline_pending_without_completed_bars() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-02", 999.0),
            fetched_at="2026-12-02T12:00:00+00:00",
        )
    )
    record = _record(
        payload_json=json.dumps(
            {"technical": {"as_of": "2026-12-02", "close": 100.0}}
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([record])

    outcome = report.outcomes[0]
    assert outcome.status == "pending"
    assert outcome.baseline_date == "2026-12-02"
    assert outcome.error == "baseline bar is not available yet."


def test_engine_reads_generated_at_when_technical_as_of_is_missing() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 101.0),
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([_record(payload_json="{}")])

    outcome = report.outcomes[0]
    assert outcome.status == "complete"
    assert outcome.baseline_date == "2026-12-01"
    assert outcome.return_pct == pytest.approx(1.0)


def test_engine_skips_non_daily_and_unsaved_records() -> None:
    provider = _Provider(_series(_bar("2026-12-01", 100.0)))

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute(
        [
            _record(interval="4h"),
            _record(id=None),
        ]
    )

    assert report.outcomes == ()
    assert report.warnings == (
        "XAU/USD: interval 4h is not supported by outcome review "
        "(expected 1day).",
        "XAU/USD: snapshot record has no database id.",
    )
    assert provider.calls == []


def test_engine_summarizes_directional_and_grouped_outcomes() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 98.0),
        )
    )
    records = [
        _record(id=1, bias="sell_bias", confidence="high"),
        _record(
            id=2,
            bias="buy_bias",
            confidence="medium",
            payload_sha256="hash-2",
        ),
        _record(
            id=3,
            bias="wait",
            confidence="low",
            payload_sha256="hash-3",
        ),
    ]

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute(records)

    stats = summarize_outcomes(report.outcomes)[1]
    assert stats.complete == 3
    assert stats.directional_samples == 2
    assert stats.directional_hits == 1
    assert stats.hit_rate == pytest.approx(0.5)
    assert stats.average_return_pct == pytest.approx(-2.0)
    assert stats.median_return_pct == pytest.approx(-2.0)

    by_bias = group_outcomes(report.outcomes, "bias")
    assert by_bias["sell_bias"].directional_hits == 1
    assert by_bias["buy_bias"].directional_hits == 0
    assert by_bias["wait"].directional_samples == 0

    by_confidence = group_outcomes(
        report.outcomes, "confidence", horizon_days=1
    )
    assert by_confidence["high"].directional_samples == 1
    assert by_confidence["medium"].directional_samples == 1
    assert by_confidence["low"].directional_samples == 0


def test_engine_marks_future_baseline_pending() -> None:
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 101.0),
        )
    )

    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute(
        [
            _record(
                payload_json=json.dumps(
                    {"technical": {"as_of": "2026-12-10"}}
                )
            )
        ]
    )

    outcome = report.outcomes[0]
    assert outcome.status == "pending"
    assert outcome.error == "baseline bar is not available yet."


def test_missing_baseline_date_is_unavailable_and_saveable(tmp_path) -> None:
    provider = _Provider(_series(_bar("2026-12-01", 100.0)))
    record = _record(
        id=1,
        generated_at="not-a-date",
        payload_json="{}",
    )
    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([record])

    outcome = report.outcomes[0]
    assert outcome.status == "unavailable"
    assert outcome.baseline_date is None
    assert outcome.error == "baseline date is unavailable."

    store = SnapshotStore(tmp_path / "history.sqlite3")
    saved, _ = store.save(
        replace(record, id=None, payload_sha256="missing-date")
    )
    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([replace(saved, id=saved.id)])
    assert store.save_outcomes(report.outcomes) == 1
    assert store.list_outcomes()[0].baseline_date is None


def test_parse_horizons_validates_and_deduplicates() -> None:
    assert parse_horizons("1, 5") == (1, 5)
    with pytest.raises(ValueError):
        parse_horizons("")
    with pytest.raises(ValueError):
        parse_horizons("1,1")
    with pytest.raises(ValueError):
        parse_horizons("0")
    with pytest.raises(ValueError):
        parse_horizons("31")


def test_store_upserts_and_lists_outcomes(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    saved, _ = store.save(
        _record(id=None, payload_sha256="history-hash")
    )
    record = replace(saved, id=saved.id)
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
            _bar("2026-12-03", 103.0),
            _bar("2026-12-04", 104.0),
            _bar("2026-12-05", 105.0),
            _bar("2026-12-08", 108.0),
        )
    )
    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1, 5))
    ).compute([record], computed_at="2026-12-08T12:00:00+00:00")

    assert store.save_outcomes(report.outcomes) == 2
    assert store.count_outcomes() == 2
    listed = store.list_outcomes(horizon=1)
    assert len(listed) == 1
    assert listed[0].snapshot_id == saved.id
    assert listed[0].return_pct == pytest.approx(2.0)

    updated = replace(listed[0], return_pct=9.9)
    assert store.save_outcomes([updated]) == 1
    assert store.count_outcomes() == 2
    assert store.list_outcomes(horizon=1)[0].return_pct == pytest.approx(9.9)


def test_store_does_not_downgrade_outcomes_to_unavailable(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    saved, _ = store.save(_record(id=None, payload_sha256="preserve-hash"))
    record = replace(saved, id=saved.id)
    good = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
            _bar("2026-12-03", 103.0),
        )
    )
    complete = OutcomeEngine(
        good, OutcomeParameters(horizons=(1,))
    ).compute([record], computed_at="2026-12-03T12:00:00+00:00")
    assert complete.outcomes[0].status == "complete"
    store.save_outcomes(complete.outcomes)

    failed = _Provider(error=RuntimeError("timeout"))
    unavailable = OutcomeEngine(
        failed, OutcomeParameters(horizons=(1,))
    ).compute([record], computed_at="2026-12-04T12:00:00+00:00")
    assert unavailable.outcomes[0].status == "unavailable"
    assert store.save_outcomes(unavailable.outcomes) == 0

    listed = store.list_outcomes(horizon=1)[0]
    assert listed.status == "complete"
    assert listed.return_pct == pytest.approx(2.0)


def test_store_migrates_schema_v1_and_keeps_snapshots_readable(
    tmp_path,
) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    first, _ = store.save(_record(id=None, payload_sha256="first"))

    connection = sqlite3.connect(path)
    connection.execute("DROP TABLE snapshot_outcomes")
    connection.execute("PRAGMA user_version = 1")
    connection.close()
    assert store.list_outcomes() == ()
    assert store.list()[0].id == first.id

    store.save(_record(id=None, payload_sha256="second"))
    connection = sqlite3.connect(path)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    assert connection.execute(
        "SELECT 1 FROM sqlite_master "
        "WHERE type = 'table' AND name = 'snapshot_outcomes'"
    ).fetchone() is not None
    connection.close()


def test_store_prunes_outcomes_with_snapshots(tmp_path) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path, HistoryParameters(retention=1))
    first, _ = store.save(_record(id=None, payload_sha256="first"))
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
        )
    )
    report = OutcomeEngine(
        provider, OutcomeParameters(horizons=(1,))
    ).compute([first])
    store.save_outcomes(report.outcomes)
    assert store.count_outcomes() == 1

    store.save(_record(id=None, payload_sha256="second"))
    assert store.count_outcomes() == 0
    assert store.list_outcomes() == ()


def test_store_list_outcomes_validates_limit_and_filters(tmp_path) -> None:
    store = SnapshotStore(tmp_path / "history.sqlite3")
    with pytest.raises(ValueError):
        store.list_outcomes(limit=0)
    with pytest.raises(ValueError):
        store.list_outcomes(horizon=0)
    with pytest.raises(ValueError):
        store.list_outcomes(snapshot_id=0)


def test_review_cli_emits_json_and_saves(monkeypatch, tmp_path, capsys) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    saved, _ = store.save(_record(id=None, payload_sha256="cli-hash"))
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
        )
    )
    monkeypatch.setattr("jarvis_ext.data.get_price_provider", lambda: provider)
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=True,
        format="text",
        horizons="1",
        limit=10,
        save=True,
    )

    assert cli._cmd_review(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["outcomes"][0]["snapshot_id"] == saved.id
    assert payload["summary"][0]["horizon_days"] == 1
    assert payload["summary"][0]["directional_hits"] == 1
    assert store.count_outcomes() == 1


def test_review_cli_supports_format_json(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    store = SnapshotStore(path)
    saved, _ = store.save(_record(id=None, payload_sha256="format-hash"))
    provider = _Provider(
        _series(
            _bar("2026-12-01", 100.0),
            _bar("2026-12-02", 102.0),
        )
    )
    monkeypatch.setattr("jarvis_ext.data.get_price_provider", lambda: provider)
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=False,
        format="json",
        horizons="1",
        limit=10,
        save=False,
    )

    assert cli._cmd_review(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["outcomes"][0]["snapshot_id"] == saved.id
    assert payload["outcomes"][0]["status"] == "complete"
    assert store.count_outcomes() == 0


def test_review_cli_reports_no_saved_snapshots(
    monkeypatch, tmp_path, capsys
) -> None:
    path = tmp_path / "history.sqlite3"
    monkeypatch.setattr(
        "jarvis_ext.history.default_history_path", lambda: path
    )
    args = SimpleNamespace(
        json=False,
        format="text",
        horizons="1",
        limit=10,
        save=False,
    )

    assert cli._cmd_review(args) == 0
    assert "No saved snapshots to review." in capsys.readouterr().out
