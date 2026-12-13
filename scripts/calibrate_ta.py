"""Read-only technical-analysis calibration evidence report."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from typing import Any, Sequence

from jarvis_ext.data import get_price_provider
from jarvis_ext.data.price import PriceError, PriceSeries, validate_series
from jarvis_ext.history import HistoryError, SnapshotStore, default_history_path
from jarvis_ext.ta import analyze
from jarvis_ext.ta.indicators import atr, directional_movement, rsi
from jarvis_ext.ta.profiles import resolve_ta_parameters
from jarvis_ext.ta.types import TAParameters, TAError

_INTERVALS = ("1day", "1week", "4h")
_ADX_CANDIDATES = ((20.0, 15.0), (25.0, 20.0), (30.0, 25.0))
_RSI_CANDIDATES = ((51.0, 49.0), (55.0, 45.0), (60.0, 40.0))
_CONTEXT_KEYS = {"1week": "weekly_context", "4h": "four_hour_context"}
_SAVED_INDICATOR_KEYS = {"1day": "technical", **_CONTEXT_KEYS}


def _quantile(values: Sequence[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    weight = index - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _numeric(values: Sequence[float | None]) -> list[float]:
    return [value for value in values if isinstance(value, (int, float))]


def _summary(values: Sequence[float | None]) -> dict[str, Any]:
    clean = _numeric(values)
    return {
        "n": len(clean),
        "min": min(clean) if clean else None,
        "p10": _quantile(clean, 0.10),
        "p25": _quantile(clean, 0.25),
        "p50": _quantile(clean, 0.50),
        "p75": _quantile(clean, 0.75),
        "p90": _quantile(clean, 0.90),
        "max": max(clean) if clean else None,
        "mean": sum(clean) / len(clean) if clean else None,
    }


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {key: _round(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_round(item) for item in value]
    if isinstance(value, tuple):
        return [_round(item) for item in value]
    return value


def _profile_summary(params: TAParameters) -> dict[str, Any]:
    return {
        "rsi_bull": params.rsi_bull,
        "rsi_bear": params.rsi_bear,
        "rsi_overbought": params.rsi_overbought,
        "rsi_oversold": params.rsi_oversold,
        "adx_trend": params.adx_trend,
        "adx_weak": params.adx_weak,
        "stale_after_bars": params.stale_after_bars,
        "anomaly_candle_atr": params.anomaly_candle_atr,
        "anomaly_atr_expansion": params.anomaly_atr_expansion,
        "min_bars": params.min_bars,
        "full_bars": params.full_bars,
    }


def _classify_adx(
    values: Sequence[float | None],
    *,
    trend: float,
    weak: float,
) -> dict[str, Any]:
    clean = _numeric(values)
    strong = sum(1 for value in clean if value >= trend)
    weak_count = sum(1 for value in clean if weak <= value < trend)
    return {
        "trend": trend,
        "weak": weak,
        "n": len(clean),
        "strong": strong,
        "weak_count": weak_count,
        "none": len(clean) - strong - weak_count,
        "strong_pct": 100.0 * strong / len(clean) if clean else None,
    }


def _classify_rsi(
    values: Sequence[float | None],
    *,
    bull: float,
    bear: float,
) -> dict[str, Any]:
    clean = _numeric(values)
    bullish = sum(1 for value in clean if value > bull)
    bearish = sum(1 for value in clean if value < bear)
    return {
        "bull": bull,
        "bear": bear,
        "n": len(clean),
        "bullish": bullish,
        "bearish": bearish,
        "neutral": len(clean) - bullish - bearish,
        "bullish_pct": 100.0 * bullish / len(clean) if clean else None,
    }


def _append_indicators(
    target: dict[str, list[float | None]],
    analysis: dict[str, Any],
) -> None:
    values = analysis.get("indicators")
    if not isinstance(values, dict):
        return
    for name in target:
        value = values.get(name)
        if isinstance(value, (int, float)):
            target[name].append(value)


def _saved_snapshot_report(limit: int) -> dict[str, Any]:
    path = default_history_path()
    if not path.exists():
        return {"available": False, "error": f"history database not found: {path}"}
    try:
        records = SnapshotStore(path).list(limit=limit)
    except HistoryError as exc:
        return {"available": False, "error": str(exc)}
    if not records:
        return {"available": True, "path": str(path), "count": 0}
    biases: Counter[str] = Counter()
    alignments: dict[str, Counter[str]] = {
        "1week": Counter(),
        "4h": Counter(),
    }
    trend_strength: dict[str, Counter[str]] = {
        "1week": Counter(),
        "4h": Counter(),
    }
    indicators: dict[str, dict[str, list[float | None]]] = {
        interval: {"adx": [], "rsi": [], "atr_pct": []}
        for interval in _SAVED_INDICATOR_KEYS
    }
    for record in records:
        payload = json.loads(record.payload_json)
        biases[str(payload.get("bias"))] += 1
        technical = payload.get("technical")
        if isinstance(technical, dict):
            _append_indicators(indicators["1day"], technical)
        for interval, key in _CONTEXT_KEYS.items():
            context = payload.get(key)
            if not isinstance(context, dict) or not context.get("available"):
                continue
            alignments[interval][str(context.get("alignment"))] += 1
            analysis = context.get("analysis")
            if not isinstance(analysis, dict):
                continue
            trend_strength[interval][str(analysis.get("trend_strength"))] += 1
            _append_indicators(indicators[interval], analysis)
    directional = biases["buy_bias"] + biases["sell_bias"]
    weekly_opposes = alignments["1week"]["opposes"]
    return {
        "available": True,
        "path": str(path),
        "count": len(records),
        "biases": dict(biases),
        "daily_directional": directional,
        "weekly_vetoes_observed": weekly_opposes,
        "alignments": {
            interval: dict(counts) for interval, counts in alignments.items()
        },
        "trend_strength": {
            interval: dict(counts) for interval, counts in trend_strength.items()
        },
        "distributions": {
            interval: {
                name: _summary(values) for name, values in names.items()
            }
            for interval, names in indicators.items()
        },
    }


def _series_indicators(series: PriceSeries, params: TAParameters) -> dict[str, Any]:
    bars = sorted(series.bars, key=lambda bar: bar.datetime)
    closes = [bar.close for bar in bars]
    highs = [bar.high for bar in bars]
    lows = [bar.low for bar in bars]
    _, _, adx_values = directional_movement(
        highs, lows, closes, params.adx_period
    )
    rsi_values = rsi(closes, params.rsi_period)
    atr_values = atr(highs, lows, closes, params.atr_period)
    atr_pct = [
        value / close * 100.0
        for value, close in zip(atr_values, closes)
        if value is not None and close > 0
    ]
    return {
        "bar_count": len(bars),
        "last_bar_at": bars[-1].datetime,
        "adx": _summary(adx_values),
        "rsi": _summary(rsi_values),
        "atr_pct": _summary(atr_pct),
        "adx_candidates": [
            _classify_adx(adx_values, trend=trend, weak=weak)
            for trend, weak in _ADX_CANDIDATES
        ],
        "rsi_candidates": [
            _classify_rsi(rsi_values, bull=bull, bear=bear)
            for bull, bear in _RSI_CANDIDATES
        ],
    }


def _fetched_report(symbol: str, outputsize: int) -> dict[str, Any]:
    provider = get_price_provider()
    report: dict[str, Any] = {}
    try:
        for interval in _INTERVALS:
            series = validate_series(
                provider.time_series(
                    symbol,
                    interval=interval,
                    outputsize=outputsize,
                )
            )
            params = resolve_ta_parameters(interval)
            latest = analyze(series, params)
            report[interval] = {
                "source": series.source,
                "as_of": series.fetched_at,
                "latest": {
                    "interval": latest.interval,
                    "close": latest.close,
                    "trend": latest.trend,
                    "trend_strength": latest.trend_strength,
                    "momentum": latest.momentum,
                    "adx": latest.indicators.adx,
                    "rsi": latest.indicators.rsi,
                    "atr_pct": latest.indicators.atr_pct,
                },
                **_series_indicators(series, params),
            }
    except (PriceError, TAError, ValueError) as exc:
        report["error"] = str(exc)
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    return report


def _render_text(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("TA calibration evidence")
    lines.append(f"symbol: {report['symbol']}")
    lines.append("")
    lines.append("Profiles")
    for interval, params in report["profiles"].items():
        lines.append(
            f"  {interval}: adx {params['adx_trend']}/{params['adx_weak']}, "
            f"rsi {params['rsi_bull']}/{params['rsi_bear']}, "
            f"stale {params['stale_after_bars']} bars"
        )
    lines.append("")
    saved = report["saved_snapshots"]
    if not saved.get("available"):
        lines.append(f"Saved snapshots: unavailable ({saved.get('error')})")
    elif saved["count"] == 0:
        lines.append("Saved snapshots: 0")
    else:
        lines.append(
            f"Saved snapshots: {saved['count']} "
            f"(daily directional {saved['daily_directional']}, "
            f"weekly vetoes {saved['weekly_vetoes_observed']})"
        )
        lines.append(f"  biases: {saved['biases']}")
        daily = saved["distributions"]["1day"]
        lines.append(
            f"  1day adx n={daily['adx']['n']} "
            f"p25={_round(daily['adx']['p25'])} "
            f"p50={_round(daily['adx']['p50'])} "
            f"p75={_round(daily['adx']['p75'])}"
        )
        lines.append(
            f"  1day rsi p10={_round(daily['rsi']['p10'])} "
            f"p50={_round(daily['rsi']['p50'])} "
            f"p90={_round(daily['rsi']['p90'])}"
        )
        for interval in _CONTEXT_KEYS:
            distributions = saved["distributions"][interval]
            lines.append(
                f"  {interval} adx n={distributions['adx']['n']} "
                f"p25={_round(distributions['adx']['p25'])} "
                f"p50={_round(distributions['adx']['p50'])} "
                f"p75={_round(distributions['adx']['p75'])}"
            )
            lines.append(
                f"  {interval} rsi p10={_round(distributions['rsi']['p10'])} "
                f"p50={_round(distributions['rsi']['p50'])} "
                f"p90={_round(distributions['rsi']['p90'])}"
            )
            lines.append(
                f"  {interval} alignments: {saved['alignments'][interval]}; "
                f"trend strength: {saved['trend_strength'][interval]}"
            )
    lines.append("")
    fetched = report["fetched"]
    if not fetched:
        lines.append("Fetched bars: skipped (use --fetch)")
    elif fetched.get("error"):
        lines.append(f"Fetched bars: unavailable ({fetched['error']})")
    else:
        lines.append("Fetched bars")
        for interval in _INTERVALS:
            item = fetched[interval]
            lines.append(
                f"  {interval}: {item['bar_count']} bars, "
                f"last {item['last_bar_at']}, close {_round(item['latest']['close'])}, "
                f"trend {item['latest']['trend']}/{item['latest']['trend_strength']}, "
                f"momentum {item['latest']['momentum']}"
            )
            lines.append(
                f"    adx p25={_round(item['adx']['p25'])} "
                f"p50={_round(item['adx']['p50'])} "
                f"p75={_round(item['adx']['p75'])}; "
                f"rsi p10={_round(item['rsi']['p10'])} "
                f"p50={_round(item['rsi']['p50'])} "
                f"p90={_round(item['rsi']['p90'])}"
            )
            for candidate in item["adx_candidates"]:
                lines.append(
                    f"    adx {candidate['trend']}/{candidate['weak']}: "
                    f"strong {candidate['strong']}, weak {candidate['weak_count']}, "
                    f"none {candidate['none']}"
                )
            for candidate in item["rsi_candidates"]:
                lines.append(
                    f"    rsi {candidate['bull']}/{candidate['bear']}: "
                    f"bullish {candidate['bullish']}, bearish {candidate['bearish']}, "
                    f"neutral {candidate['neutral']}"
                )
    lines.append("")
    lines.append("Notes")
    for note in report["notes"]:
        lines.append(f"  - {note}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print read-only TA calibration evidence.",
    )
    parser.add_argument("--symbol", default="XAU/USD")
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--outputsize", type=int, default=250)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    saved = _saved_snapshot_report(args.limit)
    fetched = _fetched_report(args.symbol, args.outputsize) if args.fetch else {}
    report = {
        "symbol": args.symbol,
        "profiles": {
            interval: _profile_summary(resolve_ta_parameters(interval))
            for interval in _INTERVALS
        },
        "saved_snapshots": saved,
        "fetched": fetched,
        "notes": [
            "Saved snapshots store context analyses, not raw bars; candidate "
            "thresholds are classified from stored indicators only.",
            "Weekly veto impact is observed from saved daily directional calls; "
            "zero directional calls means no veto can be measured.",
            "Fetched distributions are descriptive evidence, not an outcome "
            "backtest; no parameter change is applied automatically.",
        ],
    }
    report = _round(report)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(_render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
