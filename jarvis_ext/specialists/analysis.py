"""Deterministic specialist views and master synthesis over a Gold Snapshot."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from jarvis_ext.snapshot.types import BIAS_LABELS, DISCLAIMER

from .types import (
    MasterSynthesis,
    SpecialistName,
    SpecialistView,
    SynthesisError,
)

_TREND_FACTORS = ("trend", "momentum")
_STRUCTURE_FACTORS = ("structure", "breakout")
_VOLATILITY_FACTORS = ("volatility",)
_USD_FACTORS = ("dxy",)
_RATE_FACTORS = ("us10y", "us2y")
_FAMILIES: dict[str, tuple[str, ...]] = {
    "technical": ("trend_momentum", "structure_levels"),
    "macro": ("usd", "rates"),
}
_FAMILY_LABELS: dict[str, str] = {
    "technical": "Technical",
    "macro": "Macro (USD and rates)",
}
_VIEW_FAMILIES: dict[str, str] = {
    "trend_momentum": "technical",
    "structure_levels": "technical",
    "usd": "macro",
    "rates": "macro",
    "volatility_regime": "volatility",
    "events_context": "events",
    "news_context": "news",
    "timeframe_context": "timeframes",
    "data_quality": "quality",
}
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
    macro = _macro_readings(payload.get("macro"))

    views = (
        _trend_momentum_view(evidence),
        _structure_levels_view(evidence, technical),
        _volatility_regime_view(evidence, technical),
        _usd_view(evidence),
        _rates_view(evidence, macro),
        _events_view(event_risk, surprises),
        _news_view(news),
        _timeframe_view(weekly, four_hour),
        _data_quality_view(
            technical,
            quality,
            payload.get("contradictions"),
            payload.get("missing"),
            weekly,
            four_hour,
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


def _trend_momentum_view(
    evidence: tuple[tuple[str, str, str], ...],
) -> SpecialistView:
    items = _select_items(evidence, _TREND_FACTORS)
    return _evidence_view(
        name="trend_momentum",
        title="Trend and momentum",
        items=items,
        expected=_TREND_FACTORS,
        neutral_note="Trend and momentum evidence is neutral or unavailable.",
    )


def _structure_levels_view(
    evidence: tuple[tuple[str, str, str], ...],
    technical: Mapping[str, Any],
) -> SpecialistView:
    items = _select_items(evidence, _STRUCTURE_FACTORS)
    view = _evidence_view(
        name="structure_levels",
        title="Structure and levels",
        items=items,
        expected=_STRUCTURE_FACTORS,
        neutral_note="Structure and breakout evidence is unavailable.",
    )
    details = _level_details(technical)
    if not details:
        return view
    if not view.available:
        return replace(
            view,
            available=True,
            stance="neutral",
            strength=1,
            summary=(
                "No directional structure evidence; price levels are context "
                "only."
            ),
            evidence=tuple(details),
            caveats=(
                "Support, resistance, and Bollinger levels are rolling "
                "indicator values, not fixed market levels.",
            ),
        )
    return replace(
        view,
        evidence=view.evidence + tuple(details),
        caveats=view.caveats
        + (
            "Support, resistance, and Bollinger levels are rolling indicator "
            "values, not fixed market levels.",
        ),
    )


def _volatility_regime_view(
    evidence: tuple[tuple[str, str, str], ...],
    technical: Mapping[str, Any],
) -> SpecialistView:
    items = _select_items(evidence, _VOLATILITY_FACTORS)
    view = _evidence_view(
        name="volatility_regime",
        title="Volatility and regime",
        items=items,
        expected=_VOLATILITY_FACTORS,
        neutral_note="Volatility and regime evidence is unavailable.",
    )
    if not technical:
        return view
    regime = _text(technical.get("regime")) or "unknown"
    volatility = _text(technical.get("volatility")) or "unknown"
    trend_strength = _text(technical.get("trend_strength")) or "unknown"
    indicators = _mapping(technical.get("indicators"))
    atr_pct = _number(indicators.get("atr_pct"))
    adx = _number(indicators.get("adx"))
    anomalies = _text_list(technical.get("anomalies"))
    details = [
        f"Regime is {regime}; volatility is {volatility}; trend strength is "
        f"{trend_strength}."
    ]
    if atr_pct is not None:
        details.append(f"ATR is {atr_pct:.2f}% of price.")
    if adx is not None:
        details.append(f"ADX is {adx:.1f}.")
    if anomalies:
        details.append("Anomalies: " + "; ".join(_dedupe(anomalies)) + ".")
    strength = _volatility_strength(volatility, regime, trend_strength, anomalies)
    summary = f"Regime {regime}, volatility {volatility}."
    if anomalies:
        summary += f" {len(anomalies)} anomaly(ies)."
    return replace(
        view,
        available=True,
        stance="neutral",
        strength=strength,
        summary=summary,
        evidence=view.evidence + tuple(details),
        caveats=view.caveats
        + ("Volatility and regime are context, not direction.",),
    )


def _usd_view(
    evidence: tuple[tuple[str, str, str], ...],
) -> SpecialistView:
    items = _select_items(evidence, _USD_FACTORS)
    return _evidence_view(
        name="usd",
        title="USD (DXY)",
        items=items,
        expected=_USD_FACTORS,
        neutral_note="DXY evidence is neutral or unavailable.",
    )


def _rates_view(
    evidence: tuple[tuple[str, str, str], ...],
    macro: Mapping[str, float],
) -> SpecialistView:
    items = _select_items(evidence, _RATE_FACTORS)
    view = _evidence_view(
        name="rates",
        title="US rates",
        items=items,
        expected=_RATE_FACTORS,
        neutral_note="US yield evidence is neutral or unavailable.",
    )
    spread = _spread_detail(macro)
    if spread is None:
        return view
    caveats = ("Rate changes and spreads are context only.",)
    if not view.available:
        return replace(
            view,
            available=True,
            stance="neutral",
            strength=1,
            summary=(
                "Rate evidence is unavailable; the 10Y-2Y spread is shown as "
                "context."
            ),
            evidence=(spread,),
            caveats=caveats,
        )
    return replace(
        view,
        evidence=view.evidence + (spread,),
        caveats=view.caveats + caveats,
    )


def _events_view(
    event_risk: Mapping[str, Any],
    surprises: Mapping[str, Any],
) -> SpecialistView:
    risk_available = event_risk.get("available") is True
    surprise_events = _list_value(surprises.get("events"))
    surprises_available = (
        surprises.get("available") is True or bool(surprise_events)
    )

    if not (risk_available or surprises_available):
        return SpecialistView(
            name="events_context",
            title="Events and releases",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Scheduled events and release surprises are unavailable.",
            caveats=(
                "Context is missing; this is not evidence that no catalyst exists.",
            ),
        )

    level = _text(event_risk.get("level")) or "unknown"
    blackout = event_risk.get("blackout") is True
    reactions = [
        event
        for event in surprise_events
        if isinstance(event, Mapping)
        and isinstance(event.get("reaction"), Mapping)
    ]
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
    if surprises_available:
        evidence.append(f"{len(surprise_events)} release surprise(s).")
    if reactions:
        evidence.append(f"{len(reactions)} observed post-release move set(s).")

    if blackout or level == "imminent":
        strength = 3
    elif level == "elevated":
        strength = 2
    else:
        strength = 1

    caveats = [
        "Context only: scheduled events and release surprises never change "
        "bias or confidence.",
        "Third-party calendar and release data are unverified.",
    ]
    warnings = (
        _text_list(event_risk.get("warnings"))
        + _text_list(surprises.get("warnings"))
    )
    if warnings:
        caveats.append("Warnings: " + "; ".join(_dedupe(warnings)))

    return SpecialistView(
        name="events_context",
        title="Events and releases",
        available=True,
        stance="neutral",
        strength=strength,
        summary=(
            f"Event risk {level}; {len(surprise_events)} release surprise(s); "
            f"{len(reactions)} observed move set(s). Context only."
        ),
        evidence=tuple(evidence),
        caveats=tuple(caveats),
    )


def _news_view(news: Mapping[str, Any]) -> SpecialistView:
    items = _list_value(news.get("items"))
    summary_text = _text(news.get("summary"))
    warnings = _text_list(news.get("warnings"))
    if not (news.get("available") is True or items):
        unavailable_evidence = [summary_text] if summary_text else []
        if warnings:
            unavailable_evidence.append(
                "Warnings: " + "; ".join(_dedupe(warnings))
            )
        return SpecialistView(
            name="news_context",
            title="News and headlines",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Recent news context is unavailable.",
            evidence=tuple(unavailable_evidence),
            caveats=(
                "Absence of headlines does not mean an absence of catalysts.",
            ),
        )

    categories = _dedupe(_text_list(news.get("categories")))
    coverage = [
        entry
        for entry in _list_value(news.get("category_coverage"))
        if isinstance(entry, Mapping)
    ]
    multi_source = sum(
        1
        for entry in coverage
        if entry.get("multi_source") is True
        or len(_list_value(entry.get("sources"))) >= 2
    )
    official = sum(
        1 for entry in coverage if entry.get("official_source") is True
    )
    evidence: list[str] = []
    if summary_text:
        evidence.append(summary_text)
    headline_line = f"{len(items)} headline(s)"
    if categories:
        headline_line += f" in categories: {', '.join(categories)}"
    evidence.append(headline_line + ".")
    if coverage:
        evidence.append(
            f"Category coverage: {len(coverage)} category(ies), "
            f"{multi_source} with 2+ sources, "
            f"{official} with an official source."
        )
    if warnings:
        evidence.append("Warnings: " + "; ".join(_dedupe(warnings)))

    category_text = (
        f" across {len(categories)} category(ies)" if categories else ""
    )
    return SpecialistView(
        name="news_context",
        title="News and headlines",
        available=True,
        stance="neutral",
        strength=2 if items else 1,
        summary=(
            f"{len(items)} headline(s){category_text}; "
            f"{multi_source} multi-source category(ies), "
            f"{official} official-source category(ies). Context only."
        ),
        evidence=tuple(evidence),
        caveats=(
            "Context only: news and headlines never change bias or confidence.",
            "Headlines and third-party reports are unverified; source counts "
            "indicate corroboration, not truth.",
        ),
    )


def _timeframe_view(
    weekly: Mapping[str, Any],
    four_hour: Mapping[str, Any],
) -> SpecialistView:
    states: list[tuple[str, str]] = []
    evidence: list[str] = []
    for label, context in (("Weekly", weekly), ("4H", four_hour)):
        alignment = _text(context.get("alignment")).lower()
        available = (
            bool(context)
            and context.get("available") is not False
            and alignment in ("confirms", "opposes", "neutral")
        )
        note = _text(context.get("note"))
        if available:
            states.append((label, alignment))
            line = f"{label} context {alignment}"
            line += f": {note}" if note else "."
            evidence.append(line)
        elif context:
            line = f"{label} context is unavailable"
            line += f": {note}" if note else "."
            evidence.append(line)
        else:
            evidence.append(f"{label} context is not provided.")

    if not states:
        return SpecialistView(
            name="timeframe_context",
            title="Weekly and 4H context",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Weekly and 4H context are unavailable.",
            evidence=tuple(evidence),
            caveats=("Higher-timeframe alignment could not be assessed.",),
        )

    opposes = any(alignment == "opposes" for _, alignment in states)
    detail = "; ".join(f"{label} {alignment}" for label, alignment in states)
    return SpecialistView(
        name="timeframe_context",
        title="Weekly and 4H context",
        available=True,
        stance="neutral",
        strength=2 if opposes else 1,
        summary=(
            f"Higher-timeframe context: {detail}"
            + (" (includes opposition)." if opposes else ".")
            + " Context only."
        ),
        evidence=tuple(evidence),
        caveats=(
            "Higher-timeframe context is descriptive and does not recompute "
            "the daily decision.",
            "Weekly and 4H alignment is not a separate directional vote.",
        ),
    )


def _data_quality_view(
    technical: Mapping[str, Any],
    quality: Mapping[str, Any],
    contradictions: Any,
    missing: Any,
    weekly: Mapping[str, Any],
    four_hour: Mapping[str, Any],
) -> SpecialistView:
    if not (technical or quality or contradictions or missing or weekly or four_hour):
        return SpecialistView(
            name="data_quality",
            title="Data quality and risk",
            available=False,
            stance="unavailable",
            strength=0,
            summary="Data quality and risk data are unavailable.",
            caveats=(
                "Quality, completeness, and contradictions could not be assessed.",
            ),
        )

    data_quality = _mapping(technical.get("data_quality"))
    flags = _text_list(data_quality.get("flags"))
    warnings = _text_list(quality.get("warnings"))
    conflicts = _text_list(contradictions)
    absent = _text_list(missing)
    anomalies = _text_list(technical.get("anomalies"))
    technical_conflicts = _text_list(technical.get("contradictions"))
    macro_complete = quality.get("macro_complete")
    weekly_alignment = _text(weekly.get("alignment")) or "unavailable"
    four_alignment = _text(four_hour.get("alignment")) or "unavailable"

    high_risk = (
        data_quality.get("usable") is False
        or data_quality.get("stale") is True
        or bool(conflicts)
        or bool(absent)
    )
    elevated_risk = (
        bool(flags or warnings or anomalies or technical_conflicts)
        or macro_complete is False
        or weekly_alignment == "opposes"
        or four_alignment == "opposes"
    )
    strength = 3 if high_risk else 2 if elevated_risk else 1

    evidence: list[str] = []
    if technical:
        evidence.append(
            f"Data quality usable: {data_quality.get('usable')}; "
            f"full: {data_quality.get('full')}; stale: {data_quality.get('stale')}."
        )
    else:
        evidence.append("Technical data quality is unavailable.")
    evidence.append(f"Macro data complete: {macro_complete}.")
    evidence.append(
        f"Weekly context {weekly_alignment}; 4H context {four_alignment}."
    )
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

    caveats = ["Risk and data quality are modifiers, not directional calls."]
    if weekly_alignment == "opposes":
        caveats.append("Weekly context opposes the daily setup.")
    if four_alignment == "opposes":
        caveats.append("4H context opposes the daily setup.")

    return SpecialistView(
        name="data_quality",
        title="Data quality and risk",
        available=True,
        stance="neutral",
        strength=strength,
        summary=(
            f"Data usable: {data_quality.get('usable')}; "
            f"{len(warnings)} warning(s); {len(conflicts)} contradiction(s); "
            f"{len(absent)} missing item(s)."
        ),
        evidence=tuple(evidence),
        caveats=tuple(caveats),
    )


def _evidence_view(
    *,
    name: SpecialistName,
    title: str,
    items: tuple[tuple[str, str, str], ...],
    expected: tuple[str, ...],
    neutral_note: str,
) -> SpecialistView:
    if not items:
        return SpecialistView(
            name=name,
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
        name=name,
        title=title,
        available=any(item[1] != "unavailable" for item in items),
        stance=stance,
        strength=strength,
        summary=summary,
        evidence=tuple(f"{factor}: {detail}" for factor, _, detail in items),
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

    results = {
        family: _family_stance(views, names)
        for family, names in _FAMILIES.items()
    }
    directional = {
        family: stance
        for family, (stance, _state) in results.items()
        if stance is not None
    }
    if len(directional) < 2:
        details: list[str] = []
        for family, (_stance, state) in results.items():
            if state == "conflict":
                details.append(f"{_FAMILY_LABELS[family]} evidence is mixed")
            elif state == "unavailable":
                details.append(f"{_FAMILY_LABELS[family]} is unavailable")
        reason = "Fewer than two directional specialist families are available"
        return ("insufficient", reason + f" ({'; '.join(details)})." if details else ".")

    supporters = [
        family for family, stance in directional.items() if stance == bias_direction
    ]
    opponents = [
        family for family, stance in directional.items() if stance != bias_direction
    ]
    if supporters and opponents:
        return (
            "mixed",
            f"{_family_phrase(len(supporters))} "
            f"{_agreement(len(supporters))} the snapshot bias and "
            f"{_family_phrase(len(opponents))} "
            f"{_agreement(len(opponents), positive=False)} it.",
        )
    if opponents:
        return (
            "opposed",
            f"All {_family_phrase(len(opponents))} "
            f"{_agreement(len(opponents), positive=False)} the snapshot bias.",
        )
    return (
        "aligned",
        f"All {_family_phrase(len(supporters))} "
        f"{_agreement(len(supporters))} the snapshot bias.",
    )


def _family_stance(
    views: tuple[SpecialistView, ...],
    names: tuple[str, ...],
) -> tuple[str | None, str]:
    directional = [
        view
        for view in views
        if view.name in names
        and view.available
        and view.stance in ("bullish", "bearish")
    ]
    if not directional:
        return None, "unavailable"
    stances = {view.stance for view in directional}
    if len(stances) > 1:
        return None, "conflict"
    return directional[0].stance, "directional"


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
        if view.stance == "neutral":
            return (2, view.strength, view.name)
        return (3, view.strength, view.name)

    available = [view for view in views if view.available]
    directional = [
        view for view in available if view.stance in ("bullish", "bearish")
    ]
    pool = directional or available
    strongest_views: list[SpecialistView] = []
    strongest_families: set[str] = set()
    for view in sorted(pool, key=support_rank):
        family = _VIEW_FAMILIES[view.name]
        if family in strongest_families:
            continue
        strongest_views.append(view)
        strongest_families.add(family)
        if len(strongest_views) == 3:
            break

    strongest_names = {view.name for view in strongest_views}
    remaining = [view for view in views if view.name not in strongest_names]
    weakest_views: list[SpecialistView] = []
    weakest_families: set[str] = set()
    for view in sorted(remaining, key=weakness_rank):
        family = _VIEW_FAMILIES[view.name]
        if family in weakest_families:
            continue
        weakest_views.append(view)
        weakest_families.add(family)
        if len(weakest_views) == 3:
            break

    strongest = tuple(
        f"{view.title}: {view.summary}" for view in strongest_views
    )
    weakest = tuple(f"{view.title}: {view.summary}" for view in weakest_views)
    return strongest, weakest


def _conflicts(
    views: tuple[SpecialistView, ...],
    contradictions: Any,
    bias: str,
    bias_direction: str | None,
) -> tuple[str, ...]:
    items = list(_text_list(contradictions))
    results = {
        family: _family_stance(views, names)
        for family, names in _FAMILIES.items()
    }
    for family, (stance, state) in results.items():
        if state == "conflict":
            items.append(f"{_FAMILY_LABELS[family]} evidence is internally mixed.")
        elif (
            bias_direction is not None
            and stance is not None
            and stance != bias_direction
        ):
            items.append(
                f"{_FAMILY_LABELS[family]} family leans {stance} against the "
                f"{BIAS_LABELS[bias]}."
            )
    if bias_direction is None and any(
        stance is not None for stance, _state in results.values()
    ):
        items.append(
            "Specialist families are directional while the snapshot is "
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


def _level_details(technical: Mapping[str, Any]) -> tuple[str, ...]:
    indicators = _mapping(technical.get("indicators"))
    close = _number(technical.get("close"))
    support = _number(indicators.get("support"))
    resistance = _number(indicators.get("resistance"))
    percent_b = _number(indicators.get("bb_percent_b"))
    details: list[str] = []
    if close is not None and close > 0 and support is not None:
        distance = (close - support) / close * 100
        details.append(f"Close is {distance:.2f}% above support {support:g}.")
    if close is not None and close > 0 and resistance is not None:
        distance = (resistance - close) / close * 100
        details.append(f"Close is {distance:.2f}% below resistance {resistance:g}.")
    if percent_b is not None:
        details.append(f"Bollinger percent-B is {percent_b:.2f}.")
    breakout = _text(technical.get("breakout"))
    if breakout and breakout != "unknown":
        details.append(f"Breakout state is {breakout}.")
    return tuple(details)


def _volatility_strength(
    volatility: str,
    regime: str,
    trend_strength: str,
    anomalies: tuple[str, ...],
) -> int:
    if volatility == "extreme" or regime == "high_volatility" or anomalies:
        return 3
    if volatility == "high" or trend_strength == "strong":
        return 2
    return 1


def _macro_readings(value: Any) -> dict[str, float]:
    readings: dict[str, float] = {}
    if not isinstance(value, (list, tuple)):
        return readings
    for entry in value:
        if not isinstance(entry, Mapping):
            continue
        key = _text(entry.get("key")).upper()
        price = _number(entry.get("price"))
        if key and price is not None:
            readings[key] = price
    return readings


def _spread_detail(macro: Mapping[str, float]) -> str | None:
    ten_year = macro.get("US10Y")
    two_year = macro.get("US2Y")
    if ten_year is None or two_year is None:
        return None
    spread = ten_year - two_year
    state = "inverted" if spread < 0 else "positive"
    return f"10Y-2Y spread is {spread:.2f} percentage points ({state})."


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


def _select_items(
    evidence: tuple[tuple[str, str, str], ...],
    factors: tuple[str, ...],
) -> tuple[tuple[str, str, str], ...]:
    wanted = set(factors)
    return tuple(item for item in evidence if item[0] in wanted)


def _bias_direction(bias: str) -> str | None:
    if bias == "buy_bias":
        return "bullish"
    if bias == "sell_bias":
        return "bearish"
    return None


def _family_phrase(count: int) -> str:
    return f"{count} specialist famil{'y' if count == 1 else 'ies'}"


def _agreement(count: int, *, positive: bool = True) -> str:
    singular = "supports" if positive else "opposes"
    plural = "support" if positive else "oppose"
    return singular if count == 1 else plural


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


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _dedupe(items: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)


__all__ = ["analyze_snapshot"]
