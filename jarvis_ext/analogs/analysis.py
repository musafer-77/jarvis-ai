"""Deterministic historical +1d analog matching over stored outcomes."""

from __future__ import annotations

import statistics
from typing import Any, Iterable, Mapping

from jarvis_ext.analogs.types import (
    ANALOG_FIELD_LABELS,
    ANALOG_FIELDS,
    DEFAULT_ANALOG_HORIZON,
    DEFAULT_ANALOG_MIN_SAMPLES,
    AnalogError,
    AnalogMatch,
    AnalogReport,
)
from jarvis_ext.history.types import SnapshotOutcome

_TIERS: tuple[tuple[str, ...], ...] = (
    ("bias", "confidence", "regime", "event_risk_level"),
    ("bias", "confidence", "regime"),
    ("bias", "regime"),
)


def find_analogs(
    payload: Mapping[str, Any],
    outcomes: Iterable[SnapshotOutcome],
    *,
    snapshot_id: int | None = None,
    horizon_days: int = DEFAULT_ANALOG_HORIZON,
    min_samples: int = DEFAULT_ANALOG_MIN_SAMPLES,
) -> AnalogReport:
    if not isinstance(payload, Mapping):
        raise AnalogError("snapshot payload must be an object.")
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or horizon_days < 1
    ):
        raise ValueError("horizon_days must be a positive integer.")
    if (
        isinstance(min_samples, bool)
        or not isinstance(min_samples, int)
        or min_samples < 1
    ):
        raise ValueError("min_samples must be a positive integer.")
    if snapshot_id is not None and (
        isinstance(snapshot_id, bool)
        or not isinstance(snapshot_id, int)
        or snapshot_id <= 0
    ):
        raise ValueError("snapshot_id must be a positive integer or null.")

    symbol = _text(payload.get("symbol"), "unknown")
    interval = _text(payload.get("interval"), "unknown")
    current = {
        "bias": _text(payload.get("bias"), "unknown"),
        "confidence": _text(payload.get("confidence"), "unknown"),
        "regime": _text(_obj(payload.get("technical")).get("regime"), "unknown"),
        "event_risk_level": _text(
            _obj(payload.get("event_risk")).get("level"), "unknown"
        ),
    }
    rows = _completed_rows(
        outcomes,
        symbol=symbol,
        interval=interval,
        horizon_days=horizon_days,
        snapshot_id=snapshot_id,
    )

    tier_matches: list[tuple[tuple[str, ...], list[SnapshotOutcome]]] = []
    selected: tuple[tuple[str, ...], list[SnapshotOutcome]] | None = None
    for tier in _TIERS:
        matched = [
            row
            for row in rows
            if all(_row_value(row, field) == current[field] for field in tier)
        ]
        tier_matches.append((tier, matched))
        if len(matched) >= min_samples:
            selected = (tier, matched)
            break
    if selected is None:
        nonempty = [entry for entry in tier_matches if entry[1]]
        selected = max(nonempty, key=lambda entry: len(entry[1])) if nonempty else (
            _TIERS[-1],
            [],
        )

    matched_fields, selected_rows = selected
    relaxed_fields = tuple(
        field for field in ANALOG_FIELDS if field not in matched_fields
    )
    ordered = sorted(
        selected_rows,
        key=lambda row: (row.generated_at, row.snapshot_id),
        reverse=True,
    )
    matches = tuple(_match(row) for row in ordered)
    returns = [match.return_pct for match in matches]
    directional = [
        match for match in matches if match.directional_correct is not None
    ]
    hits = sum(1 for match in directional if match.directional_correct is True)
    warnings = _warnings(
        matches=matches,
        rows=rows,
        exact_count=len(tier_matches[0][1]),
        matched_fields=matched_fields,
        relaxed_fields=relaxed_fields,
        min_samples=min_samples,
        current=current,
        horizon_days=horizon_days,
        symbol=symbol,
        interval=interval,
    )
    return AnalogReport(
        symbol=symbol,
        interval=interval,
        horizon_days=horizon_days,
        criteria=tuple((field, current[field]) for field in ANALOG_FIELDS),
        matched_fields=matched_fields,
        relaxed_fields=relaxed_fields,
        matches=matches,
        sample_size=len(matches),
        directional_samples=len(directional),
        hits=hits,
        hit_rate=(hits / len(directional)) if directional else None,
        average_return_pct=statistics.mean(returns) if returns else None,
        median_return_pct=statistics.median(returns) if returns else None,
        sufficient=len(matches) >= min_samples,
        min_samples=min_samples,
        warnings=warnings,
    )


def _completed_rows(
    outcomes: Iterable[SnapshotOutcome],
    *,
    symbol: str,
    interval: str,
    horizon_days: int,
    snapshot_id: int | None,
) -> list[SnapshotOutcome]:
    rows: list[SnapshotOutcome] = []
    for outcome in outcomes:
        if not isinstance(outcome, SnapshotOutcome):
            raise AnalogError("outcomes must contain SnapshotOutcome values.")
        if outcome.status != "complete":
            continue
        if outcome.horizon_days != horizon_days:
            continue
        if outcome.symbol != symbol or outcome.interval != interval:
            continue
        if outcome.return_pct is None:
            continue
        if snapshot_id is not None and outcome.snapshot_id == snapshot_id:
            continue
        rows.append(outcome)
    return rows


def _match(row: SnapshotOutcome) -> AnalogMatch:
    if row.return_pct is None:
        raise AnalogError("completed analog outcome has no return.")
    return AnalogMatch(
        snapshot_id=row.snapshot_id,
        generated_at=row.generated_at,
        bias=row.bias,
        confidence=row.confidence,
        regime=row.regime,
        event_risk_level=row.event_risk_level,
        baseline_date=row.baseline_date,
        target_date=row.target_date,
        return_pct=row.return_pct,
        directional_correct=row.directional_correct,
    )


def _row_value(row: SnapshotOutcome, field: str) -> str:
    if field == "event_risk_level":
        return _text(row.event_risk_level, "unknown")
    return _text(getattr(row, field), "unknown")


def _warnings(
    *,
    matches: tuple[AnalogMatch, ...],
    rows: list[SnapshotOutcome],
    exact_count: int,
    matched_fields: tuple[str, ...],
    relaxed_fields: tuple[str, ...],
    min_samples: int,
    current: Mapping[str, str],
    horizon_days: int,
    symbol: str,
    interval: str,
) -> tuple[str, ...]:
    warnings: list[str] = []
    if not rows:
        return (
            f"No completed +{horizon_days}d outcomes are available for "
            f"{symbol} {interval}.",
        )
    if not matches:
        warnings.append(
            f"No completed +{horizon_days}d analogs matched bias "
            f"{current['bias']} and regime {current['regime']}."
        )
        return tuple(warnings)
    if relaxed_fields:
        labels = ", ".join(
            ANALOG_FIELD_LABELS.get(field, field) for field in relaxed_fields
        )
        warnings.append(
            f"Exact match found {exact_count} completed analog(s); relaxed "
            f"{labels} to reach the analog sample."
        )
    if len(matches) < min_samples:
        warnings.append(
            f"Only {len(matches)} completed analog(s); sample is below the "
            f"minimum of {min_samples}."
        )
    return tuple(warnings)


def _obj(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: object, default: str = "") -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return default


__all__ = ["find_analogs"]
