from __future__ import annotations

import math
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from jarvis_ext.data.calendar import CalendarEvent
from jarvis_ext.data.news import NewsItem, NewsResult
from jarvis_ext.data.price import PriceBar, PriceQuote, PriceSeries
from jarvis_ext.data.releases import ReleaseEvent, ReleaseResult
from jarvis_ext.history import payload_sha256, record_from_snapshot
from jarvis_ext.snapshot import (
    EventRiskParameters,
    SnapshotParameters,
    build_gold_snapshot,
    render_text,
)
from jarvis_ext.ta import TAParameters

BULL_CLOSES = [100.0 + index * 0.4 + 5.0 * math.sin(index / 10.0) for index in range(260)]
BEAR_CLOSES = [300.0 - index * 0.2 - 3.0 * math.sin(index / 10.0) for index in range(260)]


def _series(
    closes: list[float],
    *,
    band: float = 1.0,
    shrink_band: bool = False,
    fetched_at: str | None = None,
    interval: str = "1day",
    end_offset_days: int = 0,
) -> PriceSeries:
    start = datetime.now(timezone.utc).date() - timedelta(
        days=len(closes) - 1 + end_offset_days
    )
    bars: list[PriceBar] = []
    for index, close in enumerate(closes):
        width = (
            band * ((1.0 - index / len(closes)) + 0.05)
            if shrink_band
            else band
        )
        bars.append(
            PriceBar(
                datetime=(start + timedelta(days=index)).isoformat(),
                open=close,
                high=close + width,
                low=close - width,
                close=close,
                volume=1000.0,
            )
        )
    return PriceSeries(
        symbol="XAU/USD",
        interval=interval,
        source="fake_price",
        fetched_at=fetched_at
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        bars=tuple(bars),
    )


def _quote(
    key: str,
    price: float,
    change: float,
    *,
    percent_change: float | None = None,
) -> PriceQuote:
    return PriceQuote(
        symbol=key,
        price=price,
        source="fake_macro",
        fetched_at="2026-12-03T00:00:00+00:00",
        change=change,
        percent_change=percent_change,
        extra={
            "as_of": "2026-12-02",
            "instrument": key,
            "unit": "percent" if key.startswith("US") else "index",
            "tenor": "2y" if key == "US2Y" else "10y" if key == "US10Y" else None,
        },
    )


def _macro(
    *, dxy_change: float, yield_change: float, two_year_change: float | None = None
) -> dict[str, PriceQuote]:
    macro = {
        "DXY": _quote("DXY", 105.0, dxy_change, percent_change=dxy_change),
        "US10Y": _quote("US10Y", 5.0, yield_change),
    }
    if two_year_change is not None:
        macro["US2Y"] = _quote("US2Y", 4.8, two_year_change)
    return macro


def _build(
    gold: PriceSeries,
    macro: dict[str, PriceQuote],
    **kwargs: object,
):
    kwargs.setdefault("calendar_events", ())
    return build_gold_snapshot(gold, macro, **kwargs)


def test_strong_bullish_setup_produces_buy_bias() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence in ("medium", "high")
    assert snapshot.technical.trend == "bullish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.missing == ()
    assert any(item.factor == "dxy" and item.stance == "bullish" for item in snapshot.evidence)
    assert any(
        item.factor == "us10y" and item.stance == "bullish"
        for item in snapshot.evidence
    )


def test_strong_bearish_setup_produces_sell_bias() -> None:
    snapshot = _build(
        _series(BEAR_CLOSES, shrink_band=True),
        _macro(dxy_change=0.5, yield_change=0.05, two_year_change=0.03),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "sell_bias"
    assert snapshot.confidence in ("medium", "high")
    assert snapshot.technical.trend == "bearish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.technical.volatility in ("low", "normal")
    assert any(item.factor == "dxy" and item.stance == "bearish" for item in snapshot.evidence)
    assert any(
        item.factor == "us10y" and item.stance == "bearish"
        for item in snapshot.evidence
    )


def test_clean_confirmation_can_reach_high_confidence() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"
    assert snapshot.contradictions == ()
    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.alignment == "confirms"


def test_missing_weekly_context_caps_confidence_at_medium() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "medium"
    assert snapshot.weekly_context is None
    assert any(
        "Weekly context is unavailable" in reason
        for reason in snapshot.confidence_reasons
    )


def test_incomplete_weekly_context_caps_confidence_at_medium() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES[:100], interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "medium"
    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.available is False
    assert "only 100 of 250 bars" in snapshot.weekly_context.note
    assert snapshot.weekly_context.note in snapshot.quality.warnings


def test_strong_weekly_opposition_forces_wait() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BEAR_CLOSES, interval="1week"),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.alignment == "opposes"
    assert snapshot.bias == "wait"
    assert "Weekly trend is strongly bearish" in snapshot.decision_reason


def test_incomplete_weekly_does_not_veto_bias() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BEAR_CLOSES[:100], interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.available is False
    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "medium"


def test_contexts_without_explicit_params_use_interval_profiles() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        four_hour=_series(BEAR_CLOSES, interval="4h"),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.analysis is not None
    assert snapshot.weekly_context.analysis.params == TAParameters()
    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.analysis is not None
    assert snapshot.four_hour_context.analysis.params.stale_after_bars == 20.0


def test_four_hour_conflict_is_context_only() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        four_hour=_series(BEAR_CLOSES, interval="4h"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.alignment == "opposes"
    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"
    assert any(
        "4H trend" in item for item in snapshot.contradictions
    )


def test_four_hour_uses_looser_staleness_than_weekly() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(
            BULL_CLOSES, interval="1week", end_offset_days=10
        ),
        four_hour=_series(
            BEAR_CLOSES, interval="4h", end_offset_days=10
        ),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.available is False
    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.available is True
    assert snapshot.four_hour_context.alignment == "opposes"
    assert snapshot.confidence == "medium"


def test_incomplete_four_hour_context_still_warns() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        four_hour=_series(BEAR_CLOSES[:100], interval="4h"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.available is True
    assert snapshot.four_hour_context.alignment == "opposes"
    assert "Only 100 of 250 bars" in snapshot.four_hour_context.note
    assert snapshot.four_hour_context.note in snapshot.quality.warnings
    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"


def test_four_hour_staleness_is_fixed_at_twenty_bars() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        four_hour=_series(
            BEAR_CLOSES, interval="4h", end_offset_days=25
        ),
        ta_params=TAParameters(
            stale_after_bars=30.0,
            rsi_overbought=100.0,
            rsi_oversold=0.0,
        ),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.available is False


def test_context_with_wrong_interval_is_unavailable() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1day"),
        four_hour=_series(BULL_CLOSES, interval="1day"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.weekly_context is not None
    assert snapshot.weekly_context.available is False
    assert "expected 1week" in snapshot.weekly_context.note
    assert snapshot.four_hour_context is not None
    assert snapshot.four_hour_context.available is False
    assert "expected 4h" in snapshot.four_hour_context.note
    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "medium"


def test_render_text_contains_timeframe_context() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        four_hour=_series(BEAR_CLOSES, interval="4h"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    text = render_text(snapshot)

    assert "Timeframe context" in text
    assert "Weekly: confirms" in text
    assert "4H: opposes" in text


def test_missing_required_macro_forces_wait() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        {"DXY": _quote("DXY", 105.0, -0.5, percent_change=-0.5)},
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert snapshot.missing == ("US10Y",)
    assert "Required macro data is missing" in snapshot.decision_reason
    assert snapshot.quality.macro_complete is False


def test_opposing_macro_forces_wait() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=0.5, yield_change=0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "contradicts" in snapshot.decision_reason
    assert any("same direction" in item for item in snapshot.contradictions)


def test_same_direction_macro_never_confirms_buy_bias() -> None:
    closes = BULL_CLOSES[:-1] + [BULL_CLOSES[-2] - 1.0]
    snapshot = _build(
        _series(closes),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.technical.trend == "bullish"
    assert snapshot.technical.trend_strength == "strong"
    assert snapshot.bias == "wait"
    assert "contradicts" in snapshot.decision_reason
    assert any("same direction" in item for item in snapshot.contradictions)


def test_one_divergent_macro_factor_blocks_confirmation() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert any("DXY" in item for item in snapshot.contradictions)
    assert any(
        item.factor == "us10y" and item.stance == "bullish"
        for item in snapshot.evidence
    )


def test_bullish_setup_without_macro_confirmation_waits() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.1, yield_change=-0.01),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "lacks DXY or US10Y confirmation" in snapshot.decision_reason


def test_flat_market_is_no_clear_direction() -> None:
    snapshot = _build(
        _series([100.0 + (0.1 if index % 2 else -0.1) for index in range(260)]),
        _macro(dxy_change=0.0, yield_change=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "no_clear_direction"
    assert snapshot.confidence == "low"


def test_stale_gold_data_vetoes_bias() -> None:
    fetched_at = (
        datetime.now(timezone.utc) + timedelta(days=10)
    ).isoformat(timespec="seconds")
    snapshot = _build(
        _series(BULL_CLOSES, fetched_at=fetched_at),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "not usable" in snapshot.decision_reason
    assert snapshot.technical.data_quality.usable is False


def test_extreme_volatility_vetoes_bias() -> None:
    snapshot = _build(
        _series(BEAR_CLOSES),
        _macro(dxy_change=0.5, yield_change=0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert snapshot.technical.volatility == "extreme"
    assert "extreme" in snapshot.decision_reason


def test_snapshot_is_deterministic_for_same_inputs() -> None:
    series = _series(BULL_CLOSES)
    macro = _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03)
    first = _build(
        series, macro, generated_at="2026-12-03T00:00:00+00:00"
    )
    second = _build(
        series, macro, generated_at="2026-12-03T00:00:00+00:00"
    )

    assert asdict(first) == asdict(second)


def test_record_from_real_gold_snapshot_preserves_summary() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    record = record_from_snapshot(
        snapshot, recorded_at="2026-12-03T01:00:00+00:00"
    )

    assert record.recorded_at == "2026-12-03T01:00:00+00:00"
    assert record.generated_at == snapshot.generated_at
    assert record.rules_version == snapshot.rules_version
    assert record.symbol == snapshot.symbol
    assert record.interval == snapshot.interval
    assert record.bias == snapshot.bias
    assert record.confidence == snapshot.confidence
    assert record.regime == snapshot.technical.regime
    assert record.close == snapshot.technical.close
    assert record.payload_sha256 == payload_sha256(record.payload_json)


def test_render_text_contains_briefing_sections() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    text = render_text(snapshot)

    assert "Gold Snapshot - XAU/USD (1day)" in text
    assert "Bias: BUY BIAS" in text
    assert "Supporting evidence" in text
    assert "Contradicting evidence" in text
    assert "Limitations" in text
    assert "Analysis only." in text


def _event(
    scheduled_at: str | None,
    *,
    impact: str = "high",
    currency: str = "USD",
    actual: str | None = None,
) -> CalendarEvent:
    return CalendarEvent(
        event_id=f"event-{scheduled_at}-{impact}-{currency}",
        title="Test event",
        currency=currency,
        impact=impact,
        scheduled_at=scheduled_at,
        time_confirmed=scheduled_at is not None,
        actual=actual,
        source="fake_calendar",
    )


def test_missing_calendar_forces_wait() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        calendar_events=None,
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert "ECONOMIC_CALENDAR" in snapshot.missing
    assert snapshot.quality.calendar_available is False
    assert "unavailable" in snapshot.decision_reason


def test_high_impact_event_blackout_forces_wait() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        calendar_events=(_event("2026-12-03T00:10:00+00:00"),),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "wait"
    assert snapshot.event_risk is not None
    assert snapshot.event_risk.blackout is True
    assert "within 30 minutes" in snapshot.decision_reason


def test_high_impact_event_caps_confidence() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        calendar_events=(_event("2026-12-03T10:00:00+00:00"),),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "medium"
    assert any("event" in reason for reason in snapshot.confidence_reasons)


def test_event_outside_window_does_not_cap_confidence() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        calendar_events=(_event("2026-12-05T12:00:00+00:00"),),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"


def test_event_risk_parameters_reject_invalid_values() -> None:
    import pytest

    with pytest.raises(ValueError):
        EventRiskParameters(window_hours=0)
    with pytest.raises(ValueError):
        EventRiskParameters(blackout_minutes=-1)
    with pytest.raises(ValueError):
        EventRiskParameters(lookback_hours=True)


def test_render_text_contains_event_risk_section() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    text = render_text(snapshot)

    assert "Event risk" in text
    assert "No high-impact USD events within 24h" in text


def test_snapshot_parameters_reject_invalid_thresholds() -> None:
    import pytest

    with pytest.raises(ValueError):
        SnapshotParameters(dxy_move_pct=0)
    with pytest.raises(ValueError):
        SnapshotParameters(yield_move_bps=float("nan"))
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=1)
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=4)
    with pytest.raises(ValueError):
        SnapshotParameters(min_technical_confirmations=0)

def test_news_context_is_warning_only_and_preserves_decision() -> None:
    baseline = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )
    news = NewsResult(
        items=(
            NewsItem(
                item_id="gold-fed",
                title="Gold rallies as Fed signals rate cut",
                url="https://example.com/gold-fed",
                source="Fake News",
                published_at="2026-12-02T23:00:00+00:00",
                summary="Bullion and the dollar react.",
                fetched_at="2026-12-03T00:00:00+00:00",
            ),
        ),
        provider="fake_news",
    )
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        news=news,
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == baseline.bias
    assert snapshot.confidence == baseline.confidence
    assert snapshot.rules_version == "gold_snapshot_v6"
    assert snapshot.quality.news_available is True
    assert snapshot.news_context is not None
    assert snapshot.news_context.available is True
    assert snapshot.news_context.categories == (
        "gold",
        "monetary_policy",
        "dollar",
    )
    coverage = {
        item.category: item
        for item in snapshot.news_context.category_coverage
    }
    assert coverage["gold"].headline_count == 1
    assert coverage["gold"].sources == ("Fake News",)
    assert coverage["gold"].official_source is False
    assert snapshot.quality.warnings == baseline.quality.warnings
    text = render_text(snapshot)
    assert "News context" in text
    assert "Source coverage:" in text
    assert "Gold rallies as Fed signals rate cut" in text


def test_unavailable_news_adds_warning_without_changing_decision() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        news=None,
        news_unavailable_reason="News context unavailable: feed failed.",
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"
    assert snapshot.quality.news_available is False
    assert snapshot.news_context is not None
    assert snapshot.news_context.available is False
    assert "News context unavailable: feed failed." in snapshot.quality.warnings


def _release(
    *,
    event_id: str = "us-cpi",
    actual: float = 3.2,
    forecast: float | None = 3.0,
) -> ReleaseEvent:
    return ReleaseEvent(
        event_id=event_id,
        title="US CPI",
        currency="USD",
        impact="high",
        scheduled_at="2026-12-02T12:30:00+00:00",
        actual=actual,
        forecast=forecast,
        previous=2.9,
        unit="percent",
        source="fake_release",
        source_url="https://example.com/cpi",
    )


def _intraday(closes: list[float]) -> PriceSeries:
    start = datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)
    bars = tuple(
        PriceBar(
            datetime=(start + timedelta(minutes=15 * index)).isoformat(),
            open=close,
            high=close + 0.5,
            low=close - 0.5,
            close=close,
            volume=1000.0,
        )
        for index, close in enumerate(closes)
    )
    return PriceSeries(
        symbol="XAU/USD",
        interval="15min",
        source="fake_price",
        fetched_at="2026-12-03T00:00:00+00:00",
        bars=bars,
    )


def test_post_release_moves_are_context_only_and_preserve_decision() -> None:
    baseline = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )
    closes = [
        99.0,
        99.2,
        99.4,
        99.6,
        99.8,
        100.0,
        100.2,
        101.0,
        101.1,
        101.2,
        101.3,
        101.4,
        101.5,
        102.0,
        102.1,
    ]
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        releases=ReleaseResult(
            events=(_release(actual=9.9),),
            provider="fake_release",
        ),
        intraday=_intraday(closes),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == baseline.bias
    assert snapshot.confidence == baseline.confidence
    assert snapshot.surprise_context is not None
    reaction = snapshot.surprise_context.events[0].reaction
    assert reaction is not None
    assert reaction.status == "complete"
    assert reaction.baseline_at == "2026-12-02T12:15:00+00:00"
    assert reaction.baseline_price == 100.0
    assert [point.move_pct for point in reaction.points] == [1.0, 2.0]
    assert [point.observed_at for point in reaction.points] == [
        "2026-12-02T12:45:00+00:00",
        "2026-12-02T14:15:00+00:00",
    ]
    assert snapshot.rules_version == "gold_snapshot_v6"
    text = render_text(snapshot)
    assert "Post-release move 30m +1.00%, 2h +2.00%" in text


def test_release_surprises_are_context_only_and_preserve_decision() -> None:
    baseline = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        generated_at="2026-12-03T00:00:00+00:00",
    )
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        releases=ReleaseResult(
            events=(_release(actual=9.9),),
            provider="fake_release",
        ),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == baseline.bias
    assert snapshot.confidence == baseline.confidence
    assert snapshot.rules_version == "gold_snapshot_v6"
    assert snapshot.quality.surprises_available is True
    assert snapshot.surprise_context is not None
    assert snapshot.surprise_context.available is True
    assert snapshot.surprise_context.events[0].direction == "above"
    assert "fake_release" in snapshot.sources
    text = render_text(snapshot)
    assert "Release surprises" in text
    assert "US CPI" in text
    assert "(above" in text


def test_unavailable_release_surprises_add_warning_without_changing_decision() -> None:
    snapshot = _build(
        _series(BULL_CLOSES),
        _macro(dxy_change=-0.5, yield_change=-0.05, two_year_change=-0.03),
        weekly=_series(BULL_CLOSES, interval="1week"),
        ta_params=TAParameters(rsi_overbought=100.0, rsi_oversold=0.0),
        releases=None,
        surprises_unavailable_reason=(
            "Release surprises unavailable: feed failed."
        ),
        generated_at="2026-12-03T00:00:00+00:00",
    )

    assert snapshot.bias == "buy_bias"
    assert snapshot.confidence == "high"
    assert snapshot.quality.surprises_available is False
    assert snapshot.surprise_context is not None
    assert snapshot.surprise_context.available is False
    assert (
        "Release surprises unavailable: feed failed."
        in snapshot.quality.warnings
    )
