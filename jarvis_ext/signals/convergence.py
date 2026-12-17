"""Deterministic, context-only convergence over local saved observations."""

from __future__ import annotations

import hashlib
from typing import Iterable

from jarvis_ext.signals.types import (
    CONTEXT_ONLY_NOTICE,
    ConvergenceConflict,
    ConvergenceInput,
    ConvergenceObservation,
    ConvergenceReport,
    MissingContext,
    ObservedDirection,
)

MAX_OBSERVATIONS = 16
MAX_CONFLICTS = 8
MAX_MISSING = 16

_UPWARD_TREND_REGIMES = frozenset(
    {"bullish_trend", "trending_up", "bullish", "up"}
)
_DOWNWARD_TREND_REGIMES = frozenset(
    {"bearish_trend", "trending_down", "bearish", "down"}
)
_NEUTRAL_TREND_REGIMES = frozenset(
    {"sideways", "ranging", "consolidation", "neutral"}
)


def evaluate_convergence(value: ConvergenceInput) -> ConvergenceReport:
    observations: list[ConvergenceObservation] = []
    missing: list[MissingContext] = []

    def observe(
        key: str,
        label: str,
        direction: ObservedDirection,
        detail: str,
    ) -> None:
        observations.append(
            ConvergenceObservation(
                key=key,
                label=label,
                direction=direction,
                detail=detail,
            )
        )

    def absent(key: str, label: str, detail: str) -> None:
        missing.append(MissingContext(key=key, label=label, detail=detail))

    if value.price_change_pct is None:
        absent(
            "price_change",
            "Daily price change",
            "Saved daily price change is unavailable.",
        )
    else:
        direction = _signed(value.price_change_pct)
        observe(
            "price_change",
            "Daily price change",
            direction,
            f"Latest saved daily change is {value.price_change_pct:+.2f}%.",
        )

    regime = _regime_direction(value.technical_regime)
    if regime == "missing":
        absent(
            "technical_regime",
            "Technical regime",
            "Saved technical regime is unavailable or has no directional read.",
        )
    else:
        observe(
            "technical_regime",
            "Technical regime",
            regime,
            "Saved technical regime maps to "
            f"{regime} context.",
        )

    for key, label, raw, inverse, unit in (
        (
            "macro_dxy",
            "US dollar index",
            value.dxy_percent_change,
            True,
            "%",
        ),
        (
            "macro_us10y",
            "US 10-year yield",
            value.us10y_change_bps,
            True,
            " bps",
        ),
        (
            "macro_us2y",
            "US 2-year yield",
            value.us2y_change_bps,
            True,
            " bps",
        ),
    ):
        if raw is None:
            absent(key, label, f"{label} change is unavailable.")
            continue
        direction = _signed(raw, inverse=inverse)
        inverse_note = " An inverse gold input." if inverse else ""
        observe(
            key,
            label,
            direction,
            f"{label} saved change is {raw:+.2f}{unit}.{inverse_note}",
        )

    anchor = regime if regime in ("upward", "downward") else None
    for key, label, alignment in (
        ("weekly_context", "Weekly context", value.weekly_alignment),
        ("four_hour_context", "Four-hour context", value.four_hour_alignment),
    ):
        direction, detail = _alignment(
            label,
            alignment,
            anchor,
        )
        if direction == "missing":
            absent(key, label, detail)
        else:
            observe(key, label, direction, detail)

    if not value.cot_available:
        absent("cot_positioning", "COT positioning", "COT context is unavailable.")
    elif value.cot_net_change is None:
        absent(
            "cot_positioning",
            "COT positioning",
            "COT non-commercial net change is unavailable.",
        )
    else:
        direction = _signed(value.cot_net_change)
        observe(
            "cot_positioning",
            "COT positioning",
            direction,
            "COT non-commercial net change is "
            f"{_sign_word(value.cot_net_change)}.",
        )

    if not value.news_available:
        absent(
            "news_coverage",
            "News coverage",
            "News category coverage is unavailable.",
        )
    else:
        observe(
            "news_coverage",
            "News coverage",
            "neutral",
            "News coverage is available for "
            f"{len(value.news_categories)} category(ies); no directional "
            "inference is made.",
        )

    if not value.surprise_available:
        absent(
            "release_surprises",
            "Release surprises",
            "Release surprise context is unavailable.",
        )
    else:
        observe(
            "release_surprises",
            "Release surprises",
            "neutral",
            "Release surprise context is available "
            f"({_surprise_counts(value.surprise_directions)}); no directional "
            "inference is made.",
        )

    for key, label, available, state in (
        (
            "gold_cb_reserves",
            "Central-bank reserves",
            value.cb_reserves_available,
            value.cb_reserves_state,
        ),
        (
            "gold_cross_currency",
            "Cross-currency gold context",
            value.cross_currency_available,
            value.cross_currency_state,
        ),
        (
            "gold_drivers",
            "Gold driver context",
            value.drivers_available,
            value.drivers_state,
        ),
    ):
        normalized_state = _context_state(available, state)
        if normalized_state is None:
            absent(key, label, f"{label} is unavailable.")
        else:
            observe(
                key,
                label,
                "neutral",
                f"{label} is available ({normalized_state}); no directional "
                "inference is made.",
            )

    warnings: list[str] = []
    if len(observations) > MAX_OBSERVATIONS:
        observations = observations[:MAX_OBSERVATIONS]
        warnings.append(
            f"Observation list was truncated to {MAX_OBSERVATIONS} items."
        )
    if len(missing) > MAX_MISSING:
        missing = missing[:MAX_MISSING]
        warnings.append(
            f"Missing-context list was truncated to {MAX_MISSING} items."
        )

    conflicts = _conflicts(observations)
    if len(conflicts) > MAX_CONFLICTS:
        conflicts = conflicts[:MAX_CONFLICTS]
        warnings.append(
            f"Conflict list was truncated to {MAX_CONFLICTS} items."
        )

    summary = _summary(observations, conflicts, missing)
    dedupe_key = _dedupe_key(observations, conflicts, missing)
    return ConvergenceReport(
        symbol=value.symbol,
        as_of=value.as_of,
        observations=tuple(observations),
        conflicts=tuple(conflicts),
        missing=tuple(missing),
        summary=summary,
        warnings=tuple(warnings),
        context_only=True,
        notice=CONTEXT_ONLY_NOTICE,
        dedupe_key=dedupe_key,
    )


def _signed(value: float, *, inverse: bool = False) -> ObservedDirection:
    if value > 0:
        direction: ObservedDirection = "upward"
    elif value < 0:
        direction = "downward"
    else:
        return "neutral"
    if not inverse:
        return direction
    return "downward" if direction == "upward" else "upward"


def _regime_direction(regime: str | None) -> str:
    if not isinstance(regime, str):
        return "missing"
    normalized = regime.strip().lower()
    if normalized in _UPWARD_TREND_REGIMES:
        return "upward"
    if normalized in _DOWNWARD_TREND_REGIMES:
        return "downward"
    if normalized in _NEUTRAL_TREND_REGIMES:
        return "neutral"
    return "missing"


def _alignment(
    label: str,
    alignment: str | None,
    anchor: str | None,
) -> tuple[str, str]:
    normalized = alignment.strip().lower() if isinstance(alignment, str) else ""
    if normalized == "neutral":
        return "neutral", f"{label} is neutral."
    if normalized not in ("confirms", "opposes"):
        return (
            "missing",
            f"{label} alignment is unavailable.",
        )
    if anchor not in ("upward", "downward"):
        return (
            "missing",
            f"{label} alignment needs a directional daily regime to interpret.",
        )
    if normalized == "confirms":
        return (
            anchor,
            f"{label} confirms the daily direction.",
        )
    opposite = "downward" if anchor == "upward" else "upward"
    return (
        opposite,
        f"{label} opposes the daily direction.",
    )


def _context_state(available: bool, state: str | None) -> str | None:
    if not available or not isinstance(state, str):
        return None
    normalized = state.strip().lower()
    if normalized == "ok":
        return "fresh"
    if normalized == "stale":
        return "stale"
    return None


def _sign_word(value: float) -> str:
    if value > 0:
        return "positive"
    if value < 0:
        return "negative"
    return "zero"


def _surprise_counts(directions: Iterable[str]) -> str:
    counts = {"above": 0, "below": 0, "in_line": 0, "unknown": 0}
    for direction in directions:
        if isinstance(direction, str):
            normalized = direction.strip().lower()
            if normalized in counts:
                counts[normalized] += 1
            else:
                counts["unknown"] += 1
        else:
            counts["unknown"] += 1
    return (
        f"{counts['above']} above, {counts['below']} below, "
        f"{counts['in_line']} in line, {counts['unknown']} unknown"
    )


def _conflicts(
    observations: Iterable[ConvergenceObservation],
) -> list[ConvergenceConflict]:
    rows = list(observations)
    upward = [item for item in rows if item.direction == "upward"]
    downward = [item for item in rows if item.direction == "downward"]
    conflicts: list[ConvergenceConflict] = []
    for up in sorted(upward, key=lambda item: item.key):
        for down in sorted(downward, key=lambda item: item.key):
            key = _digest(f"conflict|{up.key}|{down.key}")
            conflicts.append(
                ConvergenceConflict(
                    key=key,
                    title=f"Conflicting context: {up.label} vs {down.label}",
                    detail=(
                        f"{up.label} indicates upward context while "
                        f"{down.label} indicates downward context."
                    ),
                    components=(up.key, down.key),
                )
            )
    return conflicts


def _summary(
    observations: list[ConvergenceObservation],
    conflicts: list[ConvergenceConflict],
    missing: list[MissingContext],
) -> str:
    upward = sum(1 for item in observations if item.direction == "upward")
    downward = sum(1 for item in observations if item.direction == "downward")
    neutral = sum(1 for item in observations if item.direction == "neutral")
    if not observations:
        return (
            "Context only: no local context components are available. "
            f"Missing context: {len(missing)}."
        )
    if conflicts:
        return (
            f"Context only: {upward} component(s) point upward and "
            f"{downward} point downward; conflicting context is surfaced "
            "rather than averaged. "
            f"Neutral: {neutral}. Missing context: {len(missing)}."
        )
    return (
        f"Context only: {upward} component(s) point upward, {downward} point "
        f"downward, and {neutral} are neutral; no directional conflict is "
        f"detected. Missing context: {len(missing)}."
    )


def _dedupe_key(
    observations: list[ConvergenceObservation],
    conflicts: list[ConvergenceConflict],
    missing: list[MissingContext],
) -> str:
    parts = [
        "state",
        *(f"o:{item.key}:{item.direction}" for item in observations),
        *(f"c:{item.key}" for item in conflicts),
        *(f"m:{item.key}" for item in missing),
    ]
    return f"conv_{_digest('|'.join(sorted(parts)))}"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


__all__ = [
    "MAX_CONFLICTS",
    "MAX_MISSING",
    "MAX_OBSERVATIONS",
    "evaluate_convergence",
]
