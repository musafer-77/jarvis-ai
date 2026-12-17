"""Family-level Brier and Wilson scorecard for resolved forecasts."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Callable, Iterable

from jarvis_ext.forecast.types import (
    DEFAULT_MIN_FAMILIES,
    DEFAULT_MIN_NO,
    DEFAULT_MIN_YES,
    Forecast,
    Resolution,
    SCORECARD_METHODOLOGY_VERSION,
    Scorecard,
    ScorecardSlice,
)
from jarvis_ext.review.analytics import wilson_interval


def build_scorecard(
    forecasts: Iterable[Forecast],
    resolutions: Iterable[Resolution],
    *,
    min_families: int = DEFAULT_MIN_FAMILIES,
    min_yes: int = DEFAULT_MIN_YES,
    min_no: int = DEFAULT_MIN_NO,
    generated_at: str | None = None,
    now: Callable[[], datetime] | None = None,
) -> Scorecard:
    _validate_minimums(min_families, min_yes, min_no)
    latest_forecasts = _latest_by_family(forecasts)
    latest_resolutions = _latest_resolutions(resolutions)
    grouped: dict[tuple[str, str, str], list[Forecast]] = {}
    for forecast in latest_forecasts:
        key = (
            forecast.rule_id,
            forecast.rule_version,
            forecast.methodology_version,
        )
        grouped.setdefault(key, []).append(forecast)
    slices = tuple(
        _build_slice(
            key,
            rows,
            latest_resolutions,
            min_families=min_families,
            min_yes=min_yes,
            min_no=min_no,
        )
        for key, rows in sorted(grouped.items())
    )
    timestamp = generated_at or _timestamp(now)
    return Scorecard(
        generated_at=timestamp,
        slices=slices,
        min_families=min_families,
        min_yes=min_yes,
        min_no=min_no,
        methodology_version=SCORECARD_METHODOLOGY_VERSION,
    )


def _build_slice(
    key: tuple[str, str, str],
    forecasts: list[Forecast],
    resolutions: dict[tuple[str, int], Resolution],
    *,
    min_families: int,
    min_yes: int,
    min_no: int,
) -> ScorecardSlice:
    rule_id, rule_version, methodology_version = key
    pending = yes = no = void = 0
    scored: list[tuple[float, int]] = []
    for forecast in forecasts:
        resolution = resolutions.get(
            (forecast.forecast_id, forecast.revision)
        )
        if resolution is None:
            pending += 1
            continue
        if resolution.status == "void":
            void += 1
        elif resolution.status == "yes":
            yes += 1
            scored.append((forecast.probability, 1))
        elif resolution.status == "no":
            no += 1
            scored.append((forecast.probability, 0))
    families = len(forecasts)
    resolvable = yes + no
    decided = resolvable + void
    void_rate = void / decided if decided else None
    measurable = (
        resolvable >= min_families
        and yes >= min_yes
        and no >= min_no
    )
    brier = None
    low = None
    high = None
    if measurable:
        brier = math.fsum(
            (probability - outcome) ** 2
            for probability, outcome in scored
        ) / len(scored)
        low, high = wilson_interval(yes, resolvable)
    return ScorecardSlice(
        rule_id=rule_id,
        rule_version=rule_version,
        methodology_version=methodology_version,
        families=families,
        pending=pending,
        yes=yes,
        no=no,
        void=void,
        resolvable=resolvable,
        brier=brier,
        wilson_low=low,
        wilson_high=high,
        measurable=measurable,
        void_rate=void_rate,
        min_families=min_families,
        min_yes=min_yes,
        min_no=min_no,
    )


def _latest_by_family(forecasts: Iterable[Forecast]) -> list[Forecast]:
    latest: dict[str, Forecast] = {}
    for forecast in forecasts:
        current = latest.get(forecast.forecast_id)
        if current is None or (forecast.revision, forecast.id or 0) > (
            current.revision,
            current.id or 0,
        ):
            latest[forecast.forecast_id] = forecast
    return list(latest.values())


def _latest_resolutions(
    resolutions: Iterable[Resolution],
) -> dict[tuple[str, int], Resolution]:
    latest: dict[tuple[str, int], Resolution] = {}
    for resolution in resolutions:
        key = (resolution.forecast_id, resolution.forecast_revision)
        current = latest.get(key)
        if current is None or (resolution.id or 0) >= (current.id or 0):
            latest[key] = resolution
    return latest


def _validate_minimums(
    min_families: int,
    min_yes: int,
    min_no: int,
) -> None:
    for name, value in (
        ("min_families", min_families),
        ("min_yes", min_yes),
        ("min_no", min_no),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer.")
    if min_families < 1:
        raise ValueError("min_families must be at least 1.")


def _timestamp(now: Callable[[], datetime] | None) -> str:
    value = (now or (lambda: datetime.now(timezone.utc)))()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


__all__ = ["build_scorecard"]
