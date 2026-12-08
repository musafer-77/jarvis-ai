"""Deterministic outcome measurement for saved snapshots."""

from __future__ import annotations

import json
import statistics
from datetime import date
from typing import Iterable

from jarvis_ext.data.price import PriceBar, PriceProvider, PriceSeries, utc_now
from jarvis_ext.history.types import (
    OutcomeStatus,
    SnapshotHistoryRecord,
    SnapshotOutcome,
)
from jarvis_ext.review.types import (
    OUTCOME_GROUP_NAMES,
    OutcomeParameters,
    OutcomeReport,
    OutcomeStats,
)

SUPPORTED_INTERVAL = "1day"


class OutcomeEngine:
    def __init__(
        self,
        provider: PriceProvider,
        params: OutcomeParameters | None = None,
    ) -> None:
        self.provider = provider
        self.params = params or OutcomeParameters()

    def compute(
        self,
        records: Iterable[SnapshotHistoryRecord],
        *,
        computed_at: str | None = None,
    ) -> OutcomeReport:
        rows = tuple(records)
        if not rows:
            return OutcomeReport((), ())
        timestamp = computed_at or utc_now()
        outcomes: list[SnapshotOutcome] = []
        warnings: list[str] = []
        series_cache: dict[str, PriceSeries | Exception] = {}

        for record in rows:
            if record.id is None:
                warnings.append(
                    f"{record.symbol}: snapshot record has no database id."
                )
                continue
            if record.interval != SUPPORTED_INTERVAL:
                warnings.append(
                    f"{record.symbol}: interval {record.interval} is not "
                    f"supported by outcome review (expected {SUPPORTED_INTERVAL})."
                )
                continue
            if record.symbol not in series_cache:
                try:
                    series_cache[record.symbol] = self.provider.time_series(
                        record.symbol,
                        interval=SUPPORTED_INTERVAL,
                        outputsize=self.params.outputsize,
                    )
                except Exception as exc:
                    series_cache[record.symbol] = exc
                    warnings.append(
                        f"{record.symbol}: price series unavailable: {exc}"
                    )
            series = series_cache[record.symbol]
            if isinstance(series, Exception):
                for horizon in self.params.horizons:
                    outcomes.append(
                        _outcome(
                            record,
                            horizon,
                            timestamp,
                            status="unavailable",
                            source=self.provider.name,
                            baseline_date=_baseline_date(record),
                            error=f"price series unavailable: {series}",
                        )
                    )
                continue
            for horizon in self.params.horizons:
                outcomes.append(
                    _measure(record, horizon, series, timestamp)
                )

        return OutcomeReport(tuple(outcomes), tuple(warnings))


def summarize_outcomes(
    outcomes: Iterable[SnapshotOutcome],
) -> dict[int, OutcomeStats]:
    grouped: dict[int, list[SnapshotOutcome]] = {}
    for outcome in outcomes:
        grouped.setdefault(outcome.horizon_days, []).append(outcome)
    return {
        horizon: _stats(rows)
        for horizon, rows in sorted(grouped.items())
    }


def group_outcomes(
    outcomes: Iterable[SnapshotOutcome],
    field: str,
    *,
    horizon_days: int | None = None,
) -> dict[str, OutcomeStats]:
    if field not in OUTCOME_GROUP_NAMES:
        raise ValueError(
            "field must be one of: " + ", ".join(OUTCOME_GROUP_NAMES) + "."
        )
    grouped: dict[str, list[SnapshotOutcome]] = {}
    for outcome in outcomes:
        if horizon_days is not None and outcome.horizon_days != horizon_days:
            continue
        value = getattr(outcome, field)
        key = value if isinstance(value, str) and value else "unknown"
        grouped.setdefault(key, []).append(outcome)
    return {
        key: _stats(rows) for key, rows in sorted(grouped.items())
    }


def _measure(
    record: SnapshotHistoryRecord,
    horizon: int,
    series: PriceSeries,
    computed_at: str,
) -> SnapshotOutcome:
    baseline_date = _baseline_date(record)
    if baseline_date is None:
        return _outcome(
            record,
            horizon,
            computed_at,
            status="unavailable",
            source=series.source,
            baseline_date=None,
            error="baseline date is unavailable.",
        )
    bars = _completed_bars(series)
    index = _find_bar_index(bars, baseline_date)
    if index is None:
        if not bars:
            fetched_date = _parse_date(series.fetched_at)
            if fetched_date is not None and baseline_date >= fetched_date:
                return _outcome(
                    record,
                    horizon,
                    computed_at,
                    status="pending",
                    source=series.source,
                    baseline_date=baseline_date,
                    error="baseline bar is not available yet.",
                )
            return _outcome(
                record,
                horizon,
                computed_at,
                status="unavailable",
                source=series.source,
                baseline_date=baseline_date,
                error="price series has no completed bars.",
            )
        first = _bar_date(bars[0])
        last = _bar_date(bars[-1])
        if first is not None and baseline_date < first:
            return _outcome(
                record,
                horizon,
                computed_at,
                status="unavailable",
                source=series.source,
                baseline_date=baseline_date,
                error="baseline bar is older than the fetched window.",
            )
        if last is not None and baseline_date > last:
            return _outcome(
                record,
                horizon,
                computed_at,
                status="pending",
                source=series.source,
                baseline_date=baseline_date,
                error="baseline bar is not available yet.",
            )
        return _outcome(
            record,
            horizon,
            computed_at,
            status="unavailable",
            source=series.source,
            baseline_date=baseline_date,
            error="baseline bar was not found in the price series.",
        )
    target_index = index + horizon
    if target_index < len(bars):
        target = bars[target_index]
        target_date = _bar_date(target)
        baseline_close = record.close
        return _outcome(
            record,
            horizon,
            computed_at,
            status="complete",
            source=series.source,
            baseline_date=baseline_date,
            target_date=target_date.isoformat() if target_date else None,
            target_close=target.close,
            return_pct=(target.close - baseline_close) / baseline_close * 100.0,
        )
    return _outcome(
        record,
        horizon,
        computed_at,
        status="pending",
        source=series.source,
        baseline_date=baseline_date,
        error="target bar is not available yet.",
    )


def _outcome(
    record: SnapshotHistoryRecord,
    horizon: int,
    computed_at: str,
    *,
    status: OutcomeStatus,
    source: str | None,
    baseline_date: date | None,
    target_date: str | None = None,
    target_close: float | None = None,
    return_pct: float | None = None,
    error: str | None = None,
) -> SnapshotOutcome:
    return SnapshotOutcome(
        id=None,
        snapshot_id=record.id or 0,
        payload_sha256=record.payload_sha256,
        symbol=record.symbol,
        interval=record.interval,
        generated_at=record.generated_at,
        baseline_date=baseline_date.isoformat() if baseline_date else None,
        horizon_days=horizon,
        status=status,
        target_date=target_date,
        baseline_close=record.close,
        target_close=target_close,
        return_pct=return_pct,
        bias=record.bias,
        confidence=record.confidence,
        regime=record.regime,
        event_risk_level=record.event_risk_level,
        source=source,
        error=error,
        computed_at=computed_at,
    )


def _baseline_date(record: SnapshotHistoryRecord) -> date | None:
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, ValueError):
        payload = None
    if isinstance(payload, dict):
        technical = payload.get("technical")
        if isinstance(technical, dict):
            value = technical.get("as_of")
            parsed = _parse_date(value)
            if parsed is not None:
                return parsed
    return _parse_date(record.generated_at)


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _bar_date(bar: PriceBar) -> date | None:
    return _parse_date(bar.datetime)


def _sorted_bars(bars: Iterable[PriceBar]) -> list[PriceBar]:
    return sorted(bars, key=lambda bar: bar.datetime)


def _completed_bars(series: PriceSeries) -> list[PriceBar]:
    bars = _sorted_bars(series.bars)
    fetched_date = _parse_date(series.fetched_at)
    if fetched_date is None:
        return bars
    return [
        bar
        for bar in bars
        if (bar_date := _bar_date(bar)) is None or bar_date < fetched_date
    ]


def _find_bar_index(bars: list[PriceBar], target: date) -> int | None:
    for index, bar in enumerate(bars):
        if _bar_date(bar) == target:
            return index
    return None


def _stats(outcomes: Iterable[SnapshotOutcome]) -> OutcomeStats:
    rows = tuple(outcomes)
    complete = [row for row in rows if row.status == "complete"]
    pending = sum(1 for row in rows if row.status == "pending")
    unavailable = sum(1 for row in rows if row.status == "unavailable")
    returns = [
        row.return_pct
        for row in complete
        if row.return_pct is not None
    ]
    directional = [
        row for row in complete if row.directional_correct is not None
    ]
    hits = sum(1 for row in directional if row.directional_correct)
    average = statistics.mean(returns) if returns else None
    median = statistics.median(returns) if returns else None
    return OutcomeStats(
        complete=len(complete),
        pending=pending,
        unavailable=unavailable,
        directional_samples=len(directional),
        directional_hits=hits,
        average_return_pct=average,
        median_return_pct=median,
    )


__all__ = [
    "OutcomeEngine",
    "SUPPORTED_INTERVAL",
    "group_outcomes",
    "summarize_outcomes",
]
