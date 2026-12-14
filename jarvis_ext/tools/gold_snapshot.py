"""Gold Snapshot tool backed by price and macro adapters."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools import BaseTool, ToolSpec

from jarvis_ext.data import (
    get_calendar_provider,
    get_macro_provider,
    get_news_provider,
    get_price_provider,
    get_release_provider,
)
from jarvis_ext.data.calendar import CalendarError, CalendarProvider
from jarvis_ext.data.macro import MacroProvider
from jarvis_ext.data.news import NewsError, NewsProvider
from jarvis_ext.data.price import (
    DEFAULT_INTERVAL,
    PriceError,
    PriceProvider,
    PriceQuote,
    PriceSeries,
    normalize_symbol,
    utc_now,
    validate_interval,
    validate_macro_quote,
    validate_outputsize,
    validate_series,
)
from jarvis_ext.data.releases import ReleaseError, ReleaseProvider
from jarvis_ext.snapshot import (
    FOUR_HOUR_CONTEXT_INTERVAL,
    MACRO_KEYS,
    WEEKLY_CONTEXT_INTERVAL,
    EventRiskParameters,
    GoldSnapshot,
    NewsContextParameters,
    ReactionParameters,
    SnapshotError,
    SnapshotParameters,
    SurpriseParameters,
    build_gold_snapshot,
    load_reaction_series,
)
from jarvis_ext.ta import TAParameters, TAError

_TOOL_NAME = "gold_snapshot"
_ACTIONS = ("snapshot",)
_DEFAULT_OUTPUTSIZE = 250
_MIN_OUTPUTSIZE = 250
_CONTEXT_OUTPUTSIZE = 250


@ToolRegistry.register(_TOOL_NAME)
class GoldSnapshotTool(BaseTool):
    """Build a deterministic Gold Snapshot briefing."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(
        self,
        *,
        price_provider: PriceProvider | None = None,
        macro_provider: MacroProvider | None = None,
        calendar_provider: CalendarProvider | None = None,
        news_provider: NewsProvider | None = None,
        release_provider: ReleaseProvider | None = None,
        ta_params: TAParameters | None = None,
        snapshot_params: SnapshotParameters | None = None,
        event_params: EventRiskParameters | None = None,
        news_params: NewsContextParameters | None = None,
        surprise_params: SurpriseParameters | None = None,
        reaction_params: ReactionParameters | None = None,
    ) -> None:
        self._price_provider = price_provider
        self._macro_provider = macro_provider
        self._calendar_provider = calendar_provider
        self._news_provider = news_provider
        self._release_provider = release_provider
        self._ta_params = ta_params
        self._snapshot_params = snapshot_params
        self._event_params = event_params or EventRiskParameters()
        self._news_params = news_params or NewsContextParameters()
        self._surprise_params = surprise_params or SurpriseParameters()
        self._reaction_params = reaction_params or ReactionParameters()

    def build(
        self,
        *,
        symbol: str = "XAU/USD",
        interval: str = DEFAULT_INTERVAL,
        outputsize: int = _DEFAULT_OUTPUTSIZE,
        generated_at: str | None = None,
    ) -> GoldSnapshot:
        resolved_symbol = normalize_symbol(symbol)
        if resolved_symbol != "XAU/USD":
            raise ValueError("Gold Snapshot v0 supports XAU/USD only.")
        resolved_interval = validate_interval(interval)
        if resolved_interval != "1day":
            raise ValueError("Gold Snapshot v0 supports daily bars only.")
        resolved_size = validate_outputsize(outputsize)
        if resolved_size < _MIN_OUTPUTSIZE:
            raise ValueError(
                "Gold Snapshot v0 requires at least 250 bars per timeframe."
            )
        resolved_generated_at = generated_at or utc_now()

        price_provider = self._price_provider or get_price_provider()
        owns_price = self._price_provider is None
        macro_provider: MacroProvider | None = None
        owns_macro = False
        calendar_provider: CalendarProvider | None = None
        owns_calendar = False
        news_provider: NewsProvider | None = None
        owns_news = False
        release_provider: ReleaseProvider | None = None
        owns_release = False
        try:
            macro_provider = self._macro_provider or get_macro_provider()
            owns_macro = self._macro_provider is None
            calendar_provider = (
                self._calendar_provider or get_calendar_provider()
            )
            owns_calendar = self._calendar_provider is None
            news_provider = self._news_provider or get_news_provider()
            owns_news = self._news_provider is None
            release_provider = (
                self._release_provider or get_release_provider()
            )
            owns_release = self._release_provider is None
            series = validate_series(
                price_provider.time_series(
                    resolved_symbol,
                    interval=resolved_interval,
                    outputsize=resolved_size,
                )
            )
            warnings: list[str] = []
            weekly = _context_series(
                price_provider,
                resolved_symbol,
                WEEKLY_CONTEXT_INTERVAL,
                _CONTEXT_OUTPUTSIZE,
                warnings,
                label="Weekly",
            )
            four_hour = _context_series(
                price_provider,
                resolved_symbol,
                FOUR_HOUR_CONTEXT_INTERVAL,
                _CONTEXT_OUTPUTSIZE,
                warnings,
                label="4H",
            )
            macro: dict[str, PriceQuote] = {}
            for key in MACRO_KEYS:
                try:
                    macro[key] = validate_macro_quote(macro_provider.quote(key))
                except (PriceError, ValueError) as exc:
                    warnings.append(f"{key} unavailable: {exc}")
            calendar_events = None
            try:
                calendar_events = calendar_provider.events(
                    currencies=("USD",),
                    impacts=("high",),
                    hours=self._event_params.window_hours,
                    lookback_hours=self._event_params.lookback_hours,
                    as_of=resolved_generated_at,
                )
            except (CalendarError, ValueError) as exc:
                warnings.append(f"Economic calendar unavailable: {exc}")
            news_result = None
            news_unavailable_reason = None
            try:
                news_result = news_provider.headlines(
                    hours=self._news_params.window_hours,
                    limit=min(max(self._news_params.max_items * 5, 20), 50),
                )
            except (NewsError, ValueError) as exc:
                news_unavailable_reason = f"News context unavailable: {exc}"
            except Exception as exc:
                news_unavailable_reason = (
                    f"News context unavailable ({type(exc).__name__})."
                )
            releases = None
            surprises_unavailable_reason = None
            try:
                releases = release_provider.releases(
                    currency="USD",
                    impact="high",
                    lookback_hours=self._surprise_params.lookback_hours,
                    as_of=resolved_generated_at,
                )
            except (ReleaseError, ValueError) as exc:
                surprises_unavailable_reason = (
                    f"Release surprises unavailable: {exc}"
                )
            except Exception as exc:
                surprises_unavailable_reason = (
                    f"Release surprises unavailable ({type(exc).__name__})."
                )
            intraday = None
            reactions_unavailable_reason = None
            if releases is not None and releases.events:
                intraday, reactions_unavailable_reason = (
                    load_reaction_series(
                        price_provider,
                        resolved_symbol,
                        self._reaction_params,
                    )
                )
            snapshot = build_gold_snapshot(
                series,
                macro,
                weekly=weekly,
                four_hour=four_hour,
                ta_params=self._ta_params,
                params=self._snapshot_params,
                event_params=self._event_params,
                calendar_events=calendar_events,
                news=news_result,
                news_params=self._news_params,
                news_unavailable_reason=news_unavailable_reason,
                releases=releases,
                surprise_params=self._surprise_params,
                surprises_unavailable_reason=surprises_unavailable_reason,
                intraday=intraday,
                reaction_params=self._reaction_params,
                reactions_unavailable_reason=reactions_unavailable_reason,
                generated_at=resolved_generated_at,
            )
            if warnings:
                quality = replace(
                    snapshot.quality,
                    warnings=snapshot.quality.warnings + tuple(warnings),
                )
                snapshot = replace(snapshot, quality=quality)
            return snapshot
        finally:
            if owns_price:
                _close(price_provider)
            if owns_macro and macro_provider is not None:
                _close(macro_provider)
            if owns_calendar and calendar_provider is not None:
                _close(calendar_provider)
            if owns_news and news_provider is not None:
                _close(news_provider)
            if owns_release and release_provider is not None:
                _close(release_provider)

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "Build a deterministic Gold Snapshot from daily XAU/USD bars "
                "with weekly and 4H context, the DXY proxy, US 2Y/10Y yields, "
                "scheduled USD event risk, recent news headlines with source "
                "provenance, recent "
                "high-impact USD release surprises, and observed post-release "
                "gold moves as context. Returns BUY BIAS, SELL BIAS, WAIT or "
                "NO CLEAR DIRECTION with evidence, contradictions and "
                "confidence. News, release surprises, and post-release moves "
                "are context only and never change bias or confidence."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Build the Gold Snapshot.",
                    },
                    "symbol": {
                        "type": "string",
                        "default": "XAU/USD",
                        "description": "Gold symbol; v0 supports XAU/USD only.",
                    },
                    "interval": {
                        "type": "string",
                        "default": "1day",
                        "description": "Bar interval; v0 supports 1day only.",
                    },
                    "outputsize": {
                        "type": "integer",
                        "minimum": _MIN_OUTPUTSIZE,
                        "maximum": 5000,
                        "default": _DEFAULT_OUTPUTSIZE,
                        "description": (
                            "Number of bars per timeframe (minimum/default 250)."
                        ),
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=5.0,
            timeout_seconds=75.0,
            required_capabilities=["network:fetch"],
            metadata={
                "provider": (
                    "price_adapter+macro_adapter+calendar_adapter+"
                    "news_adapter+release_adapter"
                ),
                "engine": "deterministic_gold_snapshot",
            },
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action", "snapshot")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            snapshot = self.build(
                symbol=params.get("symbol") or "XAU/USD",
                interval=params.get("interval") or DEFAULT_INTERVAL,
                outputsize=(
                    params.get("outputsize")
                    if params.get("outputsize") is not None
                    else _DEFAULT_OUTPUTSIZE
                ),
            )
            result = asdict(snapshot)
            result["action"] = action
        except (PriceError, SnapshotError, TAError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception as exc:
            return self._failure(
                f"Gold Snapshot failed unexpectedly ({type(exc).__name__})."
            )
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={
                "provider": snapshot.technical.source,
                "sources": snapshot.sources,
                "action": action,
                "bias": snapshot.bias,
                "confidence": snapshot.confidence,
                "missing": snapshot.missing,
                "warnings": snapshot.quality.warnings,
                "event_risk": (
                    snapshot.event_risk.level
                    if snapshot.event_risk is not None
                    else "unknown"
                ),
                "calendar_available": (
                    snapshot.event_risk.available
                    if snapshot.event_risk is not None
                    else False
                ),
                "weekly_context": (
                    snapshot.weekly_context.alignment
                    if snapshot.weekly_context is not None
                    else "not_provided"
                ),
                "four_hour_context": (
                    snapshot.four_hour_context.alignment
                    if snapshot.four_hour_context is not None
                    else "not_provided"
                ),
                "news_available": (
                    snapshot.news_context.available
                    if snapshot.news_context is not None
                    else False
                ),
                "news_items": (
                    len(snapshot.news_context.items)
                    if snapshot.news_context is not None
                    else 0
                ),
                "news_categories": (
                    list(snapshot.news_context.categories)
                    if snapshot.news_context is not None
                    else []
                ),
                "news_multi_source_categories": (
                    sum(
                        coverage.source_count >= 2
                        for coverage in snapshot.news_context.category_coverage
                    )
                    if snapshot.news_context is not None
                    else 0
                ),
                "news_official_source": (
                    any(
                        coverage.official_source
                        for coverage in snapshot.news_context.category_coverage
                    )
                    if snapshot.news_context is not None
                    else False
                ),
                "news_provider": (
                    snapshot.news_context.provider
                    if snapshot.news_context is not None
                    else None
                ),
                "surprises_available": (
                    snapshot.surprise_context.available
                    if snapshot.surprise_context is not None
                    else False
                ),
                "surprise_events": (
                    len(snapshot.surprise_context.events)
                    if snapshot.surprise_context is not None
                    else 0
                ),
                "surprise_provider": (
                    snapshot.surprise_context.provider
                    if snapshot.surprise_context is not None
                    else None
                ),
                "reaction_events": (
                    sum(
                        item.reaction is not None
                        for item in snapshot.surprise_context.events
                    )
                    if snapshot.surprise_context is not None
                    else 0
                ),
                "reactions_available": (
                    any(
                        item.reaction is not None
                        and item.reaction.status in ("complete", "partial")
                        for item in snapshot.surprise_context.events
                    )
                    if snapshot.surprise_context is not None
                    else False
                ),
            },
        )

    @staticmethod
    def _failure(message: str) -> ToolResult:
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(
                {"error": message},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            success=False,
        )


def _context_series(
    provider: PriceProvider,
    symbol: str,
    interval: str,
    outputsize: int,
    warnings: list[str],
    *,
    label: str,
) -> PriceSeries | None:
    try:
        return validate_series(
            provider.time_series(
                symbol,
                interval=interval,
                outputsize=outputsize,
            )
        )
    except (PriceError, ValueError) as exc:
        warnings.append(f"{label} context unavailable: {exc}")
        return None


def _close(provider: object) -> None:
    close = getattr(provider, "close", None)
    if callable(close):
        close()


__all__ = ["GoldSnapshotTool"]
