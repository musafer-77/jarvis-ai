"""Deterministic analytics over stored snapshot outcomes.

Everything here is read-only: it consumes :class:`SnapshotOutcome` rows and
never fetches data, writes state, or feeds the Gold Snapshot decision path.
Hit rates are descriptive only and are marked insufficient below a configurable
directional-sample threshold.
"""

from __future__ import annotations

import math
import statistics
from typing import Iterable

from jarvis_ext.history.types import SnapshotOutcome
from jarvis_ext.review.engine import summarize_outcomes
from jarvis_ext.review.types import (
    DEFAULT_MIN_DIRECTIONAL_SAMPLES,
    DEFAULT_PATTERN_FIELDS,
    OUTCOME_GROUP_NAMES,
    CalibrationBand,
    OutcomeAnalytics,
    OutcomeAnalyticsReport,
    PatternRow,
    _CONFIDENCE_ORDER,
)

WILSON_Z = 1.96


def wilson_interval(
    hits: int,
    samples: int,
    z: float = WILSON_Z,
) -> tuple[float | None, float | None]:
    """Return the Wilson score interval for a binomial proportion.

    Returns ``(None, None)`` when ``samples`` is zero. The bounds are clamped to
    ``[0, 1]`` and computed in closed form with the standard library only.
    """
    for name, value in (("hits", hits), ("samples", samples)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer.")
    if samples < 0:
        raise ValueError("samples must not be negative.")
    if hits < 0 or hits > samples:
        raise ValueError("hits must be between 0 and samples.")
    if (
        isinstance(z, bool)
        or not isinstance(z, (int, float))
        or not math.isfinite(z)
        or z <= 0
    ):
        raise ValueError("z must be a positive finite number.")
    if samples == 0:
        return None, None
    proportion = hits / samples
    z2 = z * z
    denominator = 1.0 + z2 / samples
    center = (proportion + z2 / (2.0 * samples)) / denominator
    margin = (
        z
        * math.sqrt(
            proportion * (1.0 - proportion) / samples
            + z2 / (4.0 * samples * samples)
        )
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def confidence_calibration(
    outcomes: Iterable[SnapshotOutcome],
    *,
    horizon_days: int | None = None,
    min_samples: int = DEFAULT_MIN_DIRECTIONAL_SAMPLES,
) -> tuple[CalibrationBand, ...]:
    """Report hit rate and Wilson bounds grouped by statement confidence."""
    _validate_min_samples(min_samples)
    rows = _complete_rows(_filter_horizon(outcomes, horizon_days))
    grouped: dict[str, list[SnapshotOutcome]] = {}
    for row in rows:
        key = row.confidence if isinstance(row.confidence, str) and row.confidence else "unknown"
        grouped.setdefault(key, []).append(row)
    bands = [
        _band(key, members, min_samples)
        for key, members in grouped.items()
    ]
    return tuple(
        sorted(bands, key=lambda band: _confidence_rank(band.confidence))
    )


def pattern_summary(
    outcomes: Iterable[SnapshotOutcome],
    *,
    horizon_days: int | None = None,
    fields: tuple[str, ...] = DEFAULT_PATTERN_FIELDS,
    min_samples: int = DEFAULT_MIN_DIRECTIONAL_SAMPLES,
) -> tuple[PatternRow, ...]:
    """Cross-tabulate directional accuracy across snapshot context fields.

    Patterns are built from ``complete`` outcomes only and sorted by descending
    sample count then by their values so output is deterministic.
    """
    _validate_min_samples(min_samples)
    _validate_fields(fields)
    rows = _complete_rows(_filter_horizon(outcomes, horizon_days))
    grouped: dict[tuple[str, ...], list[SnapshotOutcome]] = {}
    for row in rows:
        values = tuple(_field_value(row, field) for field in fields)
        grouped.setdefault(values, []).append(row)
    patterns = [
        _pattern(fields, values, members, min_samples)
        for values, members in grouped.items()
    ]
    return tuple(sorted(patterns, key=lambda row: (-row.samples, row.values)))


def analyze_outcomes(
    outcomes: Iterable[SnapshotOutcome],
    *,
    min_samples: int = DEFAULT_MIN_DIRECTIONAL_SAMPLES,
    fields: tuple[str, ...] = DEFAULT_PATTERN_FIELDS,
) -> OutcomeAnalyticsReport:
    """Build per-horizon calibration and pattern analytics for stored rows."""
    _validate_min_samples(min_samples)
    _validate_fields(fields)
    rows = tuple(outcomes)
    if not rows:
        return OutcomeAnalyticsReport((), ())
    summaries = summarize_outcomes(rows)
    horizons = tuple(
        OutcomeAnalytics(
            horizon_days=horizon,
            stats=stats,
            calibration=confidence_calibration(
                rows, horizon_days=horizon, min_samples=min_samples
            ),
            patterns=pattern_summary(
                rows,
                horizon_days=horizon,
                fields=fields,
                min_samples=min_samples,
            ),
            min_samples=min_samples,
        )
        for horizon, stats in sorted(summaries.items())
    )
    warnings: list[str] = []
    if not any(item.stats.directional_samples for item in horizons):
        warnings.append(
            "No completed directional (buy/sell) outcomes yet; "
            "hit rates are not meaningful."
        )
    return OutcomeAnalyticsReport(horizons, tuple(warnings))


def _band(
    confidence: str,
    rows: list[SnapshotOutcome],
    min_samples: int,
) -> CalibrationBand:
    complete = len(rows)
    samples = sum(1 for row in rows if row.directional_correct is not None)
    hits = sum(1 for row in rows if row.directional_correct is True)
    low, high = wilson_interval(hits, samples)
    joins = _returns(rows)
    return CalibrationBand(
        confidence=confidence,
        complete=complete,
        samples=samples,
        hits=hits,
        hit_rate=(hits / samples) if samples else None,
        hit_rate_low=low,
        hit_rate_high=high,
        sufficient=samples >= min_samples,
        average_return_pct=statistics.mean(joins) if joins else None,
        median_return_pct=statistics.median(joins) if joins else None,
    )


def _pattern(
    fields: tuple[str, ...],
    values: tuple[str, ...],
    rows: list[SnapshotOutcome],
    min_samples: int,
) -> PatternRow:
    complete = len(rows)
    samples = sum(1 for row in rows if row.directional_correct is not None)
    hits = sum(1 for row in rows if row.directional_correct is True)
    low, high = wilson_interval(hits, samples)
    joins = _returns(rows)
    return PatternRow(
        fields=fields,
        values=values,
        complete=complete,
        samples=samples,
        hits=hits,
        hit_rate=(hits / samples) if samples else None,
        hit_rate_low=low,
        hit_rate_high=high,
        sufficient=samples >= min_samples,
        average_return_pct=statistics.mean(joins) if joins else None,
        median_return_pct=statistics.median(joins) if joins else None,
    )


def _returns(rows: Iterable[SnapshotOutcome]) -> list[float]:
    return [
        row.return_pct
        for row in rows
        if row.return_pct is not None
    ]


def _filter_horizon(
    outcomes: Iterable[SnapshotOutcome],
    horizon_days: int | None,
) -> list[SnapshotOutcome]:
    if horizon_days is None:
        return list(outcomes)
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or horizon_days < 1
    ):
        raise ValueError("horizon_days must be a positive integer.")
    return [
        row for row in outcomes if row.horizon_days == horizon_days
    ]


def _complete_rows(rows: Iterable[SnapshotOutcome]) -> list[SnapshotOutcome]:
    return [row for row in rows if row.status == "complete"]


def _field_value(row: SnapshotOutcome, field: str) -> str:
    value = getattr(row, field)
    return value if isinstance(value, str) and value else "unknown"


def _confidence_rank(confidence: str) -> tuple[int, str]:
    try:
        return (_CONFIDENCE_ORDER.index(confidence), "")
    except ValueError:
        return (len(_CONFIDENCE_ORDER), confidence)


def _validate_fields(fields: tuple[str, ...]) -> None:
    if not isinstance(fields, tuple) or not fields:
        raise ValueError("fields must be a non-empty tuple.")
    for field in fields:
        if field not in OUTCOME_GROUP_NAMES:
            raise ValueError(
                "fields must be drawn from: "
                + ", ".join(OUTCOME_GROUP_NAMES)
                + "."
            )
    if len(set(fields)) != len(fields):
        raise ValueError("fields must be unique.")


def _validate_min_samples(value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("min_samples must be a positive integer.")


__all__ = [
    "WILSON_Z",
    "analyze_outcomes",
    "confidence_calibration",
    "pattern_summary",
    "wilson_interval",
]
