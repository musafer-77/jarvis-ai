"""Deterministic specialist views and master synthesis over a Gold Snapshot."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from jarvis_ext.snapshot.types import BIAS_LABELS, DISCLAIMER

from .types import (
    MasterSynthesis,
    SpecialistView,
    SynthesisError,
)

_TECHNICAL_FACTORS = ("trend", "momentum", "structure", "breakout", "volatility")
_USD_FACTORS = ("dxy", "us10y", "us2y")
_VALID_BIASES = ("buy_bias", "sell_bias", "wait", "no_clear_direction")
_VALID_CONFIDENCES = ("low", "medium", "high")
_VALID_STANCES = ("bullish", "bearish", "neutral", "unavailable")


def analyze_snapshot(payload: Mapping[str, Any]) -> MasterSynthesis:
    """Build deterministic specialist views and a non-averaging synthesis."""
    if not isinstance(payload, Mapping):
        raise SynthesisError("snapshot payload must be a mapping.")

    bias = _required_text(payload, "bias")
    if bias not in _VALID_BIASES:
        raise SynthesisError("snapshot bias is invalid.")
    confidence = _required_text(payload, "confidence")
    if confidence not in _VALID_CONFIDENCES:
        raise SynthesisError("snapshot confidence is invalid.")

    technical = _mapping(payload.get("technical"))
    event_risk = _mapping(payload.get("event_risk"))
    news = _mapping(payload.get("news_context"))
    surprises = _mapping(payload.get("surprise_context"))
    quality = _mapping(payload.get("quality"))
    explanation = _mapping(payload.get("explanation"))
    weekly = _mapping(payload.get("weekly_context"))
    four_hour = _mapping(payload.get("four_hour_context"))
    evidence = _evidence_items(payload.get("evidence"))

    views = (
        _technical_view(evidence),
        _usd_view(evidence),
        _events_view(event_risk, news, surprises),
        _risk_view(
            technical,
            quality,
            event_risk,
            weekly,
            four_hour,
            payload.get("contradictions"),
            payload.get("missing"),
        ),
    )

    bias_direction = _bias_direction(bias)
    consensus, consensus_reason = _consensus(views, bias, bias_direction)
    strongest, weakest = _rank_views(views, bias_direction)
    conflicts = _conflicts(
        views, payload.get("contradictions"), bias, bias_direction
    )
    uncertainties = _uncertainties(
        views,
        technical,
        quality,
        weekly,
        four_hour,
        payload.get("missing"),
        payload.get("confidence_reasons"),
    )
    what_would_change = _dedupe(
        _text_list(explanation.get("could_change"))
        + _text_list(explanation.get("watch_next"))
    ) or ("No explicit change triggers were listed in the snapshot.",)

    return MasterSynthesis(
        symbol=_text(payload.get("symbol")) or "unknown",
        interval=_text(payload.get("interval")) or "unknown",
        generated_at=_text(payload.get("generated_at")) or "unknown",
        bias=bias,  # type: ignore[arg-type]
        confidence=confidence,  # type: ignore[arg-type]
        confidence_reasons=_text_list(payload.get("confidence_reasons")),
        decision_reason=_text(payload.get("decision_reason")),
        consensus=consensus,
        consensus_reason=consensus_reason,
        views=views,
        strongest=strongest,
        weakest=weakest,
        conflicts=conflicts,
        uncertainties=uncertainties,
        what_would_change=what_would_change,
        disclaimer=_text(payload.get("disclaimer")) or DISCLAIMER,
    )


def _technical_view(
    evidence: tuple[tuple[str, str, str], ...],
) -> SpecialistView:
    items = tuple(item for item in evidence if item[0] in _TECHNICAL_FACTORS)
    return _evidence_view(
        name="technical",
        title="Technical",
        items=items,
        expected=_TECHNICAL_FACTORS,
        neutral_note="Technical evidence is neutral.",
    )


def _usd_view(
    evidence: tuple[tuple[str, str, str], ...],
) -> SpecialistView:
    items = tuple(item for item in evidence if item[0] in _USD_FACTORS)
    return _evidence_view(
        name="usd_rates",
        title="USD and rates",
        items=items,
        expected=_USD_FACTORS,
        neutral_note="USD and rates are neutral or unavailable.",
    )


def _evidence_view(
    *,
    name: str,
    title: str,
    items: tuple[tuple[str, str, str], ...],
    expected: tuple[str, ...],
    neutral_note: str,
) -> SpecialistView:
    if not items:
        return SpecialistView(
            name=name,  # type: ignore[arg-type]
            title=title,
            available=False,
            stance="unavailable",
            strength=0,
            summary=f"{title} evidence is not present in the snapshot.",
            caveats=("No matching evidence factors were found.",),
        )

    bullish = sum(1 for item in items if item[1] == "bullish")
    bearish = sum(1 for item in items if item[1] == "bearish")
    neutral = sum(1 for item in items if item[1] == "neutral")
    missing = [factor for factor in expected if factor not in {i[0] for i in items}]
    missing += [item[0] for item in items if item[1] == "unavailable"]

    if bullish and bearish:
        stance = "neutral"
        strength = min(3, bullish + bearish)
        summary = (
            f"Mixed: {bullish} bullish and {bearish} bearish factor(s); "
            f"{neutral} neutral."
        )
    elif bullish:
        stance = "bullish"
        strength = min(3, bullish)
        summary = f"{bullish} bullish factor(s), {neutral} neutral."
    elif bearish:
        stance = "bearish"
        strength = min(3, bearish)
        summary = f"{bearish} bearish factor(s), {neutral} neutral."
    elif neutral:
        stance = "neutral"
        strength = 1
        summary = f"{neutral} neutral factor(s); no directional evidence."
    else:
        stance = "unavailable"
        strength = 0
        summary = neutral_note

    caveats: list[str] = []
    if missing:
        caveats.append("Unavailable factors: " + ", ".join(_dedupe(missing)) + ".")
    if bullish and bearish:
        caveats.append("The factors disagree; this view is not directional.")

    return SpecialistView(
        name=name,  # type: ignore[arg-type]
        title=title,
        available=any(item[1] != "unavailable" for item in items),
        stance=stance,  # type: ignore[arg-type]
        strength=strength,
        summary=summary,
        evidence=tuple(f"{factor}: {detail}" for factor, _, detail in items),
        caveats=tuple(caveats),
    )


def _events_view(
    event_risk: Mapping[str, Any],
    news: Mapping[str, Any],
    surprises: Mapping[str, Any],
) -> SpecialistView:
    risk_available = event_risk.get("available") is True
    news_items = _list_value(news.get("items"))
    surprise_events = _list_value(surprises.get("events"))
    news_available = news.get("available") is True or bool(news_items)
    surprises_available = (
        surprises.get("available") is True or bool(surprise_events)
    )

    if not (risk_available or news_available or surprises_available):
        return SpecialistView(
            name="events_context",
            title="Events and news",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Scheduled events, news, and release surprises are unavailable.",
            caveats=(
                "Context is missing; this is not evidence that no catalyst exists.",
            ),
        )

    level = _text(event_risk.get("level")) or "unknown"
    blackout = event_risk.get("blackout") is True
    categories = _text_list(news.get("categories"))
    evidence: list[str] = []
    summary = _text(event_risk.get("summary"))
    if summary:
        evidence.append(summary)
    if risk_available:
        evidence.append(
            f"Event risk level is {level}"
            + (", blackout active" if blackout else "")
            + "."
        )
    if news_available:
        evidence.append(
            f"{len(news_items)} headline(s) across "
            f"{', '.join(categories) or 'no categorized'} categories."
        )
    if surprises_available:
        evidence.append(f"{len(surprise_events)} release surprise(s).")

    if blackout or level == "imminent":
        strength = 3
    elif level == "elevated":
        strength = 2
    else:
        strength = 1

    caveats = [
        "Context only: events, news, and surprises never change bias or confidence.",
        "Third-party headlines and release data are unverified.",
    ]
    warnings = _text_list(event_risk.get("warnings")) + _text_list(
        news.get("warnings")
    ) + _text_list(surprises.get("warnings"))
    if warnings:
        caveats.append("Warnings: " + "; ".join(_dedupe(warnings)))

    return SpecialistView(
        name="events_context",
        title="Events and news",
        available=True,
        stance="neutral",
        strength=strength,
        summary=(
            f"Event risk {level}; {len(news_items)} headline(s); "
            f"{len(surprise_events)} release surprise(s). Context only."
        ),
        evidence=tuple(evidence),
        caveats=tuple(caveats),
    )


def _risk_view(
    technical: Mapping[str, Any],
    quality: Mapping[str, Any],
    event_risk: Mapping[str, Any],
    weekly: Mapping[str, Any],
    four_hour: Mapping[str, Any],
    contradictions: Any,
    missing: Any,
) -> SpecialistView:
    if not technical:
        return SpecialistView(
            name="risk_regime",
            title="Risk and regime",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Technical risk and regime data are unavailable.",
            caveats=("Regime, volatility, and data quality could not be assessed.",),
        )

    data_quality = _mapping(technical.get("data_quality"))
    regime = _text(technical.get("regime")) or "unknown"
    volatility = _text(technical.get("volatility")) or "unknown"
    trend_strength = _text(technical.get("trend_strength")) or "unknown"
    weekly_alignment = _text(weekly.get("alignment")) or "unavailable"
    four_alignment = _text(four_hour.get("alignment")) or "unavailable"
    flags = _text_list(data_quality.get("flags"))
    warnings = _text_list(quality.get("warnings"))
    conflicts = _text_list(contradictions)
    absent = _text_list(missing)
    anomalies = _text_list(technical.get("anomalies"))
    technical_conflicts = _text_list(technical.get("contradictions"))
    macro_complete = quality.get("macro_complete")

    high_risk = (
        data_quality.get("usable") is False
        or data_quality.get("stale") is True
        or volatility == "extreme"
        or (regime == "high_volatility" and trend_strength != "strong")
        or event_risk.get("blackout") is True
    )
    elevated_risk = bool(
        flags or warnings or conflicts or absent or anomalies or technical_conflicts
    ) or macro_complete is False or weekly_alignment == "opposes"
    strength = 3 if high_risk else 2 if elevated_risk else 1

    evidence = [
        f"Regime {regime}; volatility {volatility}; trend strength {trend_strength}.",
        f"Weekly context {weekly_alignment}; 4H context {four_alignment}.",
        f"Macro data complete: {macro_complete}.",
        f"Data quality usable: {data_quality.get('usable')}; "
        f"full: {data_quality.get('full')}; stale: {data_quality.get('stale')}.",
    ]
    for label, values in (
        ("Quality flags", flags),
        ("Warnings", warnings),
        ("Contradictions", conflicts),
        ("Missing", absent),
        ("Anomalies", anomalies),
        ("Technical conflicts", technical_conflicts),
    ):
        if values:
            evidence.append(f"{label}: " + "; ".join(_dedupe(values)))

    caveats = ["Risk is a modifier, not a directional call."]
    if weekly_alignment == "opposes":
        caveats.append("Weekly context opposes the daily setup.")
    if four_alignment == "opposes":
        caveats.append("4H context opposes the daily setup.")

    return SpecialistView(
        name="risk_regime",
        title="Risk and regime",
        available=True,
        stance="neutral",
        strength=strength,
        summary=(
            f"Regime {regime}, volatility {volatility}; "
            f"{len(conflicts)} contradiction(s), {len(warnings)} warning(s)."
        ),
        evidence=tuple(evidence),
        caveats=tuple(caveats),
    )


def _consensus(
    views: tuple[SpecialistView, ...],
    bias: str,
    bias_direction: str | None,
) -> tuple[str, str]:
    if bias_direction is None:
        label = BIAS_LABELS[bias] if bias in BIAS_LABELS else bias
        return (
            "non_directional",
            f"The deterministic snapshot is {label}; specialist views are "
            "descriptive and do not create a directional call.",
        )

    directional = [
        view
        for view in views
        if view.name in ("technical", "usd_rates")
        and view.available
        and view.stance in ("bullish", "bearish")
    ]
    supporters = [view for view in directional if view.stance == bias_direction]
    opponents = [view for view in directional if view.stance != bias_direction]

    if len(directional) < 2:
        return (
            "insufficient",
            "Fewer than two directional specialist views are available.",
        )
    if supporters and opponents:
        return (
            "mixed",
            f"{len(supporters)} specialist view(s) support the snapshot bias and "
            f"{len(opponents)} oppose it.",
        )
    if opponents:
        return (
            "opposed",
            f"All {len(opponents)} directional specialist view(s) oppose the "
            "snapshot bias.",
        )
    return (
        "aligned",
        f"All {len(supporters)} directional specialist view(s) support the "
        "snapshot bias.",
    )


def _rank_views(
    views: tuple[SpecialistView, ...],
    bias_direction: str | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    def support_rank(view: SpecialistView) -> tuple[int, int, str]:
        if not view.available:
            return (3, 0, view.name)
        if bias_direction is not None and view.stance == bias_direction:
            return (0, -view.strength, view.name)
        if bias_direction is not None and view.stance in ("bullish", "bearish"):
            return (1, -view.strength, view.name)
        return (2, -view.strength, view.name)

    def weakness_rank(view: SpecialistView) -> tuple[int, int, str]:
        if (
            bias_direction is not None
            and view.available
            and view.stance in ("bullish", "bearish")
            and view.stance != bias_direction
        ):
            return (0, view.strength, view.name)
        if not view.available:
            return (1, view.strength, view.name)
        return (2, view.strength, view.name)

    ordered = sorted(views, key=support_rank)
    strongest_views = tuple(view for view in ordered if view.available)[:3]
    strongest_names = {view.name for view in strongest_views}
    remaining = [view for view in views if view.name not in strongest_names]
    weakest_views = sorted(remaining, key=weakness_rank)[:3]
    strongest = tuple(
        f"{view.title}: {view.summary}" for view in strongest_views
    )
    weakest = tuple(
        f"{view.title}: {view.summary}" for view in weakest_views
    )
    return strongest, weakest


def _conflicts(
    views: tuple[SpecialistView, ...],
    contradictions: Any,
    bias: str,
    bias_direction: str | None,
) -> tuple[str, ...]:
    items = list(_text_list(contradictions))
    for view in views:
        if (
            bias_direction is not None
            and view.available
            and view.stance in ("bullish", "bearish")
            and view.stance != bias_direction
        ):
            items.append(
                f"{view.title} leans {view.stance} against the "
                f"{BIAS_LABELS[bias]}."
            )
    if bias_direction is None and any(
        view.available and view.stance in ("bullish", "bearish")
        for view in views
    ):
        items.append(
            "Specialist views are directional while the snapshot is "
            f"{BIAS_LABELS[bias]}."
        )
    return _dedupe(items)


def _uncertainties(
    views: tuple[SpecialistView, ...],
    technical: Mapping[str, Any],
    quality: Mapping[str, Any],
    weekly: Mapping[str, Any],
    four_hour: Mapping[str, Any],
    missing: Any,
    confidence_reasons: Any,
) -> tuple[str, ...]:
    items = list(_text_list(missing))
    items.extend(_text_list(quality.get("warnings")))
    items.extend(_text_list(_mapping(technical.get("data_quality")).get("flags")))
    items.extend(_text_list(confidence_reasons))
    for view in views:
        if not view.available:
            items.append(f"{view.title} is unavailable.")
    for label, context in (("Weekly", weekly), ("4H", four_hour)):
        alignment = _text(context.get("alignment"))
        if alignment == "opposes":
            items.append(f"{label} context opposes the daily setup.")
        elif alignment == "unavailable":
            items.append(f"{label} context is unavailable.")
    return _dedupe(items)


def _evidence_items(value: Any) -> tuple[tuple[str, str, str], ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    items: list[tuple[str, str, str]] = []
    for entry in value:
        if not isinstance(entry, Mapping):
            continue
        factor = _text(entry.get("factor")).lower()
        stance = _text(entry.get("stance")).lower()
        detail = _text(entry.get("detail"))
        if factor and stance in _VALID_STANCES:
            items.append((factor, stance, detail))
    return tuple(items)


def _bias_direction(bias: str) -> str | None:
    if bias == "buy_bias":
        return "bullish"
    if bias == "sell_bias":
        return "bearish"
    return None


def _required_text(payload: Mapping[str, Any], key: str) -> str:
    value = _text(payload.get(key))
    if not value:
        raise SynthesisError(f"snapshot {key} is missing.")
    return value


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _text_list(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, (list, tuple)):
        items: list[str] = []
        for item in value:
            text = _text(item)
            if text:
                items.append(text)
        return tuple(items)
    return ()


def _list_value(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


def _dedupe(items: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)


__all__ = ["analyze_snapshot"]
