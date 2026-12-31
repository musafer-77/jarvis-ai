"""Server-rendered HTML for the local JARVIS dashboard."""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from jarvis_ext.analogs.types import ANALOG_FIELD_LABELS, AnalogReport
from jarvis_ext.cme.types import (
    CME_DELAY_NOTE,
    CME_LICENSE_NOTE,
    CME_SCOPE_CAVEAT,
    CmeContext,
)
from jarvis_ext.companion.approvals import CompanionStatus
from jarvis_ext.companion.memory import (
    MAX_CONTENT_CHARS,
    MAX_TAG_CHARS,
    MAX_TAGS,
    MEMORY_KINDS,
)
from jarvis_ext.companion.transcripts import (
    MAX_QUERY_CHARS,
    MAX_QUERY_TOKENS,
)
from jarvis_ext.cot.types import CotContext
from jarvis_ext.data.price import PriceBar
from jarvis_ext.evidence.types import EvidenceManifest
from jarvis_ext.explanations.types import ExplanationRecord
from jarvis_ext.forecast.types import Scorecard
from jarvis_ext.history.types import (
    SnapshotComparison,
    SnapshotHistoryRecord,
    SnapshotOutcome,
)
from jarvis_ext.intel.fed.types import (
    FED_MARKET_SCOPE_CAVEAT,
    FedMarketPath,
)
from jarvis_ext.intel.types import (
    CbMover,
    CbReserves,
    CrossCurrencyGold,
    DataState,
    GoldDriver,
)
from jarvis_ext.ohlc.types import (
    OHLC_LICENSE_NOTE,
    OHLC_MAX_OUTPUTSIZE,
    OHLC_SCOPE_CAVEAT,
    OhlcContext,
)
from jarvis_ext.review.diagnostics import (
    BLOCK_LABELS,
    GATE_LABELS,
    DecisionDiagnostic,
    DecisionDiagnosticsReport,
    GateStat,
)
from jarvis_ext.review.types import OutcomeAnalytics, OutcomeStats
from jarvis_ext.signals.types import ConvergenceReport
from jarvis_ext.specialists.types import (
    CONSENSUS_LABELS,
    MasterSynthesis,
)
from jarvis_ext.ui.approvals import APPROVAL_LIST_LIMIT
from jarvis_ext.ui.memory import MEMORY_LIST_LIMIT
from jarvis_ext.ui.permissions import PERMISSION_LIST_LIMIT
from jarvis_ext.ui.transcripts import (
    TRANSCRIPT_LIST_LIMIT,
    TRANSCRIPT_SEARCH_LIMIT,
)
from jarvis_ext.ui.types import DashboardData

_BIAS_LABELS = {
    "buy_bias": "BUY BIAS",
    "sell_bias": "SELL BIAS",
    "wait": "WAIT",
    "no_clear_direction": "NO CLEAR DIRECTION",
}
_BIAS_CLASSES = {
    "buy_bias": "positive",
    "sell_bias": "negative",
    "wait": "warning",
    "no_clear_direction": "neutral",
}
_ALIGNMENT_CLASSES = {
    "confirms": "positive",
    "opposes": "negative",
    "neutral": "neutral",
    "unavailable": "muted",
}
_EVENT_CLASSES = {
    "low": "neutral",
    "elevated": "warning",
    "imminent": "negative",
    "unknown": "muted",
}
_STANCE_CLASSES = {
    "bullish": "positive",
    "bearish": "negative",
    "neutral": "neutral",
    "unavailable": "muted",
}
_CONSENSUS_CLASSES = {
    "aligned": "positive",
    "mixed": "warning",
    "opposed": "negative",
    "non_directional": "neutral",
    "insufficient": "muted",
}
_STATUS_CLASSES = {
    "complete": "positive",
    "pending": "warning",
    "unavailable": "negative",
}
_PRIORITY_CLASSES = {
    "critical": "negative",
    "high": "warning",
    "normal": "neutral",
    "info": "muted",
}
_HISTORY_TABLE_LIMIT = 12
_DIAGNOSTIC_ROW_LIMIT = 8
_PRICE_WINDOWS = ((12, "12"), (24, "24"), (48, "48"), (0, "All"))
_DEFAULT_PRICE_WINDOW = 24
_OHLC_CHART_LIMIT = 60


def render_dashboard(
    data: DashboardData,
    *,
    snapshot_window: int | None = None,
    comparison: SnapshotComparison | None = None,
    comparison_error: str | None = None,
) -> str:
    payload = data.latest_payload or {}
    latest = data.latest
    technical = _obj(payload.get("technical"))
    macro = _macro_map(payload.get("macro"))
    event_risk = _obj(payload.get("event_risk"))
    explanation = _obj(payload.get("explanation"))
    weekly = _obj(payload.get("weekly_context"))
    four_hour = _obj(payload.get("four_hour_context"))
    news = _obj(payload.get("news_context"))
    quality = _obj(payload.get("quality"))
    tasks_ok = bool(data.tasks) and all(task.ok for task in data.tasks)
    health_label = "Scheduled checks healthy" if tasks_ok else "Task attention"
    health_class = "positive" if tasks_ok else "warning"

    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<noscript><meta http-equiv="refresh" content="60"></noscript>',
        "<title>JARVIS Gold desk</title>",
        '<link rel="stylesheet" href="/static/dashboard.css">',
        '<script src="/static/dashboard.js" defer></script>',
        "</head>",
        "<body>",
        '<a class="skip" href="#main">Skip to dashboard</a>',
        '<header class="topbar">',
        '<div class="brand"><span class="brand-mark">J</span>'
        "<div><strong>JARVIS</strong><span>Gold desk</span></div></div>",
        '<div class="topbar-meta">',
        f'<span class="badge {health_class}">{_e(health_label)}</span>',
        f'<span class="muted">Updated {_fmt_time(data.generated_at)}</span>',
        '<span class="muted" title="Auto-refresh pauses while you interact">'
        "Auto-refresh 60s</span>",
        "</div>",
        "</header>",
        '<main id="main">',
    ]
    if data.warnings:
        parts.append(
            '<div class="notice" role="status"><strong>Data notice</strong>'
            "<ul>"
            + "".join(f"<li>{_e(item)}</li>" for item in data.warnings)
            + "</ul></div>"
        )
    if comparison_error:
        parts.append(
            '<div class="notice" role="status">'
            "<strong>Comparison notice</strong>"
            f"<ul><li>{_e(comparison_error)}</li></ul></div>"
        )
    parts.append(_hero(data, latest, technical, event_risk))
    parts.append(_qa_panel(data))
    parts.append(_stat_grid(data, event_risk, quality))
    parts.append(_price_panel(data, _window_value(snapshot_window)))
    parts.append(_ohlc_panel(data.ohlc))
    parts.append(
        '<div class="columns">'
        + _market_panel(macro, weekly, four_hour)
        + _changes_panel(data, comparison)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _evidence_panel(payload.get("evidence"))
        + _watch_panel(explanation)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _specialists_panel(data.synthesis)
        + _master_explanation_panel(
            data.master_explanation,
            data.master_explanation_fresh,
        )
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _evidence_sources_panel(
            data.evidence_manifest,
            data.master_explanation,
        )
        + _analog_panel(data.analog_report)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _cot_panel(data.cot_context)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _cb_reserves_panel(data.cb_reserves)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _fed_market_path_panel(data.fed_market_path)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _cme_panel(data.cme)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _cross_currency_panel(data.cross_currency)
        + _drivers_panel(data.drivers)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _calendar_panel(event_risk)
        + _news_panel(news)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _history_panel(data)
        + _outcomes_panel(data)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _forecast_scorecard_panel(data.forecast_scorecard)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _convergence_panel(data.convergence)
        + "</div>"
    )
    parts.append(
        '<div class="columns columns-wide">'
        + _companion_panel(data.companion)
        + _companion_approvals_panel(data.companion)
        + _companion_permissions_panel(data.companion)
        + _companion_memory_panel(data.companion)
        + _companion_transcript_panel(data.companion)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _diagnostics_panel(data.diagnostics)
        + "</div>"
    )
    parts.append(
        '<div class="columns">'
        + _alerts_panel(data)
        + _health_panel(data)
        + "</div>"
    )
    parts.extend(
        [
            '<footer class="footer">',
            "<p>Analysis only. This is not investment advice, a forecast, "
            "or a trade instruction; JARVIS never executes trades.</p>",
            "<p>Local data dashboard. Data comes from local snapshot, COT "
            "cache, intel cache, OHLC cache, CME cache, companion state, "
            "alert, monitor, and log state. The Ask panel calls the local model "
            "on demand; the "
            "dashboard fetches no market data and saves no answers. When "
            "companion memory, transcripts, approvals, or permissions are "
            "enabled, their panels list, decide, or revoke explicit local "
            "entries on demand; transcript recording, remembering "
            "permissions, and clear-all stay CLI-only.</p>",
            "</footer>",
            "</main>",
            "</body>",
            "</html>",
        ]
    )
    return "\n".join(parts) + "\n"


def _hero(
    data: DashboardData,
    latest: SnapshotHistoryRecord | None,
    technical: dict[str, Any],
    event_risk: dict[str, Any],
) -> str:
    if latest is None:
        return _empty_hero()
    bias = latest.bias
    bias_label = _BIAS_LABELS.get(bias, bias.replace("_", " ").upper())
    bias_class = _BIAS_CLASSES.get(bias, "neutral")
    close = technical.get("close", latest.close)
    change = technical.get("change_pct", latest.change_pct)
    reason = str(
        data.latest_payload.get("decision_reason", "")
        if data.latest_payload
        else ""
    )
    if not reason:
        reason = "No decision reason was saved with this snapshot."
    risk_level = str(event_risk.get("level") or latest.event_risk_level or "unknown")
    risk_class = _EVENT_CLASSES.get(risk_level, "muted")
    risk_summary = str(event_risk.get("summary") or "Event risk is unavailable.")
    as_of = technical.get("as_of") or latest.generated_at
    return (
        '<section class="hero">'
        '<div class="decision">'
        f'<p class="eyebrow">Latest decision <span>#{latest.id}</span></p>'
        f'<h1 class="bias {bias_class}">{_e(bias_label)}</h1>'
        f'<p class="reason">{_e(reason)}</p>'
        '<dl class="decision-meta">'
        f"<div><dt>Confidence</dt><dd>{_e(latest.confidence)}</dd></div>"
        f"<div><dt>Regime</dt><dd>{_e(latest.regime)}</dd></div>"
        f"<div><dt>Gold</dt><dd>{_num(close)}"
        f'<span class="{_move_class(change)}">{_pct(change)}</span></dd></div>'
        f"<div><dt>As of</dt><dd>{_fmt_time(as_of)}</dd></div>"
        "</dl>"
        '<p class="micro">'
        f"Rules {_e(latest.rules_version)} - saved {_fmt_time(latest.recorded_at)}"
        "</p>"
        "</div>"
        '<aside class="hero-side">'
        '<div class="hero-card">'
        f'<p class="eyebrow">Event risk <span class="badge {risk_class}">'
        f"{_e(risk_level.upper())}</span></p>"
        f'<p class="hero-copy">{_e(risk_summary)}</p>'
        f'<p class="micro">Session {_e(data.decision.session)} - '
        f"due {'yes' if data.decision.due else 'no'} "
        f"({_e(data.decision.reason)})</p>"
        "</div>"
        '<div class="hero-card">'
        '<p class="eyebrow">Monitor window</p>'
        f'<p class="hero-copy">Next due {_fmt_time(_iso(data.decision.next_due_at))}'
        f"<br>Next event {_fmt_time(_iso(data.decision.next_event_at))}</p>"
        f'<p class="micro">Credits {data.decision.credits_today}/'
        f"{data.decision.credits_today + data.decision.credits_remaining} today"
        "</p>"
        "</div>"
        "</aside>"
        "</section>"
    )


def _empty_hero() -> str:
    return (
        '<section class="hero hero-empty">'
        '<div class="decision">'
        '<p class="eyebrow">Latest decision</p>'
        '<h1 class="bias muted">NO SNAPSHOTS YET</h1>'
        '<p class="reason">Run <code>python -m jarvis_ext monitor run</code> '
        "or <code>snapshot --save</code> to populate the dashboard.</p>"
        "</div>"
        '<aside class="hero-side"><div class="hero-card">'
        '<p class="eyebrow">Local only</p>'
        '<p class="hero-copy">The dashboard never fetches market data, '
        "changes state, sends alerts, or executes trades. The Ask panel "
        "stays disabled until a snapshot is saved.</p>"
        "</div></aside></section>"
    )


def _qa_panel(data: DashboardData) -> str:
    latest = data.latest
    snapshot_id = str(latest.id) if latest is not None else ""
    disabled = " disabled" if latest is None else ""
    status = (
        f"Ready to ask about saved snapshot #{latest.id}."
        if latest is not None
        else "Save a snapshot to enable local snapshot Q&A."
    )
    subtitle = (
        "Latest saved snapshot only; local model, no tools, no fetches, "
        "no saves. Citations refer to evidence sources."
    )
    body = (
        f'<div class="qa" data-qa data-qa-snapshot-id="{_e(snapshot_id)}">'
        '<label class="qa-label" for="qa-question">'
        "Question about the latest saved snapshot</label>"
        '<textarea id="qa-question" class="qa-input" data-qa-input '
        'rows="3" maxlength="500" placeholder="What are the main '
        'contradictions in this snapshot?"'
        + disabled
        + "></textarea>"
        '<div class="qa-actions">'
        '<button class="qa-submit" type="button" data-qa-submit'
        + disabled
        + ">Ask local model</button>"
        '<span class="qa-count" data-qa-count aria-hidden="true">'
        "0 / 500</span>"
        "</div>"
        '<p class="qa-status" role="status" aria-live="polite" '
        'data-qa-status>'
        + _e(status)
        + "</p>"
        '<div class="qa-meta" data-qa-meta hidden></div>'
        '<div class="qa-answer" data-qa-answer hidden></div>'
        "</div>"
    )
    return _panel(
        "Ask this snapshot",
        body,
        subtitle,
        panel_id="ask-snapshot",
    )


def _stat_grid(
    data: DashboardData,
    event_risk: dict[str, Any],
    quality: dict[str, Any],
) -> str:
    complete = sum(
        stats.complete for stats in data.outcome_summary.values()
    )
    risk_level = str(event_risk.get("level") or "unknown")
    usable = _obj(quality.get("gold")).get("usable")
    quality_text = "usable" if usable is not False else "limited"
    cards = [
        ("Snapshots", str(data.history_count), "saved locally"),
        ("Session", data.decision.session, data.decision.reason),
        (
            "Credits today",
            f"{data.decision.credits_today}/"
            f"{data.decision.credits_today + data.decision.credits_remaining}",
            "monitor budget",
        ),
        ("Event risk", risk_level, _short(event_risk.get("summary"))),
        ("Pending alerts", str(data.alerts.pending_count), "delivery queue"),
        ("Outcomes", str(complete), f"complete rows - data {quality_text}"),
    ]
    items = "".join(
        '<div class="stat"><span>' + _e(label) + "</span><strong>"
        + _e(value) + "</strong><small>" + _e(detail) + "</small></div>"
        for label, value, detail in cards
    )
    return f'<section class="stat-grid" aria-label="Summary">{items}</section>'


def _window_value(value: int | None) -> int:
    if value is None:
        return _DEFAULT_PRICE_WINDOW
    if value == 0:
        return 0
    if value in (12, 24, 48):
        return value
    return _DEFAULT_PRICE_WINDOW


def _price_panel(data: DashboardData, window: int) -> str:
    selected = data.records if window == 0 else data.records[:window]
    count = len(selected)
    subtitle = (
        f"{count} of {data.history_count} saved snapshots - close only"
    )
    actions = _window_filter(window)
    if count < 2:
        body = (
            '<p class="empty">Save at least two snapshots to draw the '
            "price path.</p>"
        )
    else:
        body = _price_chart(tuple(reversed(selected))) + _chart_meta(
            tuple(reversed(selected))
        )
    return _panel(
        "Price path",
        body,
        subtitle,
        actions=actions,
        panel_id="price-path",
    )


def _window_filter(active: int) -> str:
    links = []
    for value, label in _PRICE_WINDOWS:
        href = (
            "?window=all#price-path"
            if value == 0
            else f"?window={value}#price-path"
        )
        aria = (
            "Show all loaded snapshots"
            if value == 0
            else f"Show last {value} snapshots"
        )
        current = ' aria-current="page"' if active == value else ""
        active_class = " is-active" if active == value else ""
        links.append(
            f'<a class="segment{active_class}" href="{href}" '
            f'aria-label="{aria}"{current}>{label}</a>'
        )
    return (
        '<nav class="segmented" aria-label="Price path window">'
        + "".join(links)
        + "</nav>"
    )


def _price_chart(records: tuple[SnapshotHistoryRecord, ...]) -> str:
    width, height = 960.0, 220.0
    pad_x, pad_y = 6.0, 12.0
    plot_bottom = height - pad_y
    closes = [record.close for record in records]
    low, high = min(closes), max(closes)
    span = high - low
    if span <= 0:
        span = max(abs(high) * 0.01, 1.0)
    step = (width - 2 * pad_x) / (len(records) - 1)
    points: list[tuple[float, float]] = []
    for index, close in enumerate(closes):
        x = pad_x + index * step
        y = pad_y + (high - close) / span * (height - 2 * pad_y)
        points.append((x, y))
    point_text = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    area = (
        f"M {points[0][0]:.1f},{plot_bottom:.1f} "
        + " ".join(f"L {x:.1f},{y:.1f}" for x, y in points)
        + f" L {points[-1][0]:.1f},{plot_bottom:.1f} Z"
    )
    grid = "".join(
        f'<line class="chart-grid" x1="0" y1="{pad_y + index * (height - 2 * pad_y) / 4:.1f}" '
        f'x2="{width:.1f}" y2="{pad_y + index * (height - 2 * pad_y) / 4:.1f}"/>'
        for index in range(5)
    )
    last_x, last_y = points[-1]
    description = (
        f"Gold close from {_fmt_time(records[0].generated_at)} to "
        f"{_fmt_time(records[-1].generated_at)}; "
        f"{len(records)} snapshots; low {_num(low)}, high {_num(high)}, "
        f"latest {_num(records[-1].close)}."
    )
    points_json = _e(
        json.dumps(
            [
                {
                    "id": record.id,
                    "at": record.generated_at,
                    "close": record.close,
                    "bias": record.bias,
                    "confidence": record.confidence,
                    "regime": record.regime,
                }
                for record in records
            ],
            ensure_ascii=True,
            separators=(",", ":"),
        )
    )
    return (
        f'<div class="chart-frame" data-chart-points="{points_json}">'
        f'<svg class="price-chart" viewBox="0 0 {width:.0f} {height:.0f}" '
        'role="img" aria-label="'
        + _e(description)
        + '">'
        "<title>Gold price path</title><desc>"
        + _e(description)
        + "</desc>"
        + grid
        + f'<path class="chart-area" d="{area}"/>'
        + f'<polyline class="chart-line" points="{point_text}"/>'
        + f'<circle class="chart-dot" cx="{last_x:.1f}" cy="{last_y:.1f}" r="4.5"/>'
        + "</svg>"
        '<canvas class="price-canvas" aria-hidden="true"></canvas>'
        '<div class="chart-tip" aria-hidden="true" hidden></div>'
        '<p class="chart-hint">Scroll to zoom · drag to pan · '
        "double-click to reset</p>"
        "</div>"
    )


def _chart_meta(records: tuple[SnapshotHistoryRecord, ...]) -> str:
    first, last = records[0], records[-1]
    delta = last.close - first.close
    delta_pct = (delta / first.close * 100.0) if first.close else None
    return (
        '<div class="chart-meta">'
        '<div><span>Window change</span><strong class="'
        + _move_class(delta)
        + '">'
        + _num(delta)
        + f" ({_pct(delta_pct)})</strong></div>"
        f"<div><span>Low / high</span><strong>{_num(min(r.close for r in records))}"
        f" / {_num(max(r.close for r in records))}</strong></div>"
        f"<div><span>Range</span><strong>{_fmt_time(first.generated_at)}"
        f" - {_fmt_time(last.generated_at)}</strong></div>"
        f"<div><span>Latest</span><strong>{_num(last.close)}</strong></div>"
        "</div>"
    )


def _ohlc_panel(section: OhlcContext | None) -> str:
    title = "Daily OHLC candles"
    subtitle = (
        "Cached daily XAU/USD bars; context only, never a decision input."
    )
    if section is None:
        return _panel(
            title,
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached daily OHLC. Run '
            "<code>jarvis ohlc --refresh --save</code> to fetch daily bars "
            "from Twelve Data.</p>",
            subtitle,
        )
    state_class = _CB_STATE_CLASSES.get(section.state.value, "muted")
    body = (
        '<p class="panel-copy">State: <span class="badge '
        + state_class
        + '">'
        + _e(section.state.value)
        + "</span> | source "
        + _e(section.source)
        + " | last bar "
        + _e(section.last_bar_at or "n/a")
        + f" | {len(section.bars)} daily bars | fetched "
        + _e(section.fetched_at)
        + "</p>"
    )
    if section.state is DataState.ERROR:
        if section.warnings:
            body += (
                '<ul class="warning-list">'
                + "".join(
                    f"<li>{_e(warning)}</li>" for warning in section.warnings
                )
                + "</ul>"
            )
        body += (
            '<p class="panel-copy">No numeric values are shown for this '
            "state.</p>"
            '<p class="panel-copy">'
            + _e(OHLC_SCOPE_CAVEAT)
            + "</p>"
        )
        return _panel(title, body, subtitle)
    body += _ohlc_metrics(section.bars[-1])
    body += _ohlc_chart(section.bars)
    shown = min(len(section.bars), _OHLC_CHART_LIMIT)
    if shown < len(section.bars):
        body += (
            '<p class="micro">Chart shows the latest '
            f"{shown} of {len(section.bars)} daily bars, oldest to "
            "newest.</p>"
        )
    if section.warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(
                f"<li>{_e(warning)}</li>" for warning in section.warnings
            )
            + "</ul>"
        )
    body += (
        '<p class="panel-copy">'
        + _e(OHLC_SCOPE_CAVEAT)
        + " "
        + _e(OHLC_LICENSE_NOTE)
        + "</p>"
    )
    return _panel(title, body, subtitle)


def _ohlc_metrics(bar: PriceBar) -> str:
    change = bar.close - bar.open
    change_pct = change / bar.open * 100.0
    volume = f"{bar.volume:,.0f}" if bar.volume is not None else "n/a"
    return (
        '<div class="metric-row">'
        f"<div><span>Open</span><strong>{_num(bar.open)}</strong></div>"
        f"<div><span>High</span><strong>{_num(bar.high)}</strong></div>"
        f"<div><span>Low</span><strong>{_num(bar.low)}</strong></div>"
        f"<div><span>Close</span><strong>{_num(bar.close)}"
        f'<span class="{_move_class(change)}">{_pct(change_pct)}'
        "</span></strong></div>"
        f"<div><span>Volume</span><strong>{_e(volume)}</strong></div>"
        "</div>"
    )


def _ohlc_chart(bars: tuple[PriceBar, ...]) -> str:
    shown = bars[-_OHLC_CHART_LIMIT:]
    width, height = 960.0, 260.0
    plot_left, plot_right = 10.0, width - 72.0
    plot_top, plot_bottom = 16.0, height - 24.0
    low = min(bar.low for bar in shown)
    high = max(bar.high for bar in shown)
    span = high - low
    if span <= 0:
        span = max(abs(high) * 0.01, 1.0)
    plot_height = plot_bottom - plot_top
    step = (plot_right - plot_left) / len(shown)
    body_width = max(2.0, min(18.0, step * 0.62))

    def y(value: float) -> float:
        return plot_top + (high - value) / span * plot_height

    grid = "".join(
        f'<line class="chart-grid" x1="{plot_left:.1f}" '
        f'y1="{plot_top + index * plot_height / 4:.1f}" '
        f'x2="{plot_right:.1f}" '
        f'y2="{plot_top + index * plot_height / 4:.1f}"/>'
        for index in range(5)
    )
    candles: list[str] = []
    for index, bar in enumerate(shown):
        x = plot_left + (index + 0.5) * step
        if bar.close > bar.open:
            direction = "is-up"
        elif bar.close < bar.open:
            direction = "is-down"
        else:
            direction = "is-flat"
        open_y = y(bar.open)
        close_y = y(bar.close)
        top = min(open_y, close_y)
        bottom = max(open_y, close_y)
        if bottom - top < 1.0:
            bottom = top + 1.0
        candles.append(
            f'<line class="candle-wick {direction}" x1="{x:.1f}" '
            f'y1="{y(bar.high):.1f}" x2="{x:.1f}" '
            f'y2="{y(bar.low):.1f}"/>'
        )
        candles.append(
            f'<rect class="candle-body {direction}" '
            f'x="{x - body_width / 2:.1f}" y="{top:.1f}" '
            f'width="{body_width:.1f}" height="{bottom - top:.1f}" '
            'rx="1"/>'
        )
    first_date = _ohlc_date(shown[0].datetime)
    last_date = _ohlc_date(shown[-1].datetime)
    description = (
        f"Daily candlestick chart for XAU/USD; {len(shown)} bars from "
        f"{first_date} to {last_date}; low {_num(low)}, high {_num(high)}, "
        f"latest close {_num(shown[-1].close)}."
    )
    labels = (
        f'<text class="ohlc-label" x="{width - 6:.1f}" '
        f'y="{plot_top + 4:.1f}" text-anchor="end">{_e(_num(high))}</text>'
        f'<text class="ohlc-label" x="{width - 6:.1f}" '
        f'y="{plot_bottom:.1f}" text-anchor="end">{_e(_num(low))}</text>'
        f'<text class="ohlc-label" x="{plot_left:.1f}" '
        f'y="{height - 8:.1f}" text-anchor="start">{_e(first_date)}</text>'
        f'<text class="ohlc-label" x="{plot_right:.1f}" '
        f'y="{height - 8:.1f}" text-anchor="end">{_e(last_date)}</text>'
    )
    embedded = [
        {
            "datetime": bar.datetime,
            "open": bar.open,
            "high": bar.high,
            "low": bar.low,
            "close": bar.close,
            "volume": bar.volume,
        }
        for bar in bars[-OHLC_MAX_OUTPUTSIZE:]
    ]
    bars_json = _e(
        json.dumps(
            embedded,
            ensure_ascii=True,
            separators=(",", ":"),
        )
    )
    return (
        f'<div class="ohlc-frame" data-ohlc-bars="{bars_json}">'
        f'<svg class="ohlc-chart" viewBox="0 0 {width:.0f} {height:.0f}" '
        'role="img" aria-label="'
        + _e(description)
        + '">'
        "<title>Gold daily OHLC</title><desc>"
        + _e(description)
        + "</desc>"
        + grid
        + "".join(candles)
        + labels
        + "</svg>"
        '<canvas class="ohlc-canvas" aria-hidden="true"></canvas>'
        '<div class="chart-tip" aria-hidden="true" hidden></div>'
        '<p class="chart-hint">Scroll to zoom - drag to pan across all '
        "cached bars - arrow keys pan - double-click to reset</p>"
        "</div>"
    )


def _ohlc_date(value: str) -> str:
    return value[:10] if len(value) >= 10 else value


def _market_panel(
    macro: dict[str, dict[str, Any]],
    weekly: dict[str, Any],
    four_hour: dict[str, Any],
) -> str:
    rows: list[str] = []
    for key in ("DXY", "US10Y", "US2Y"):
        item = macro.get(key)
        if item is None:
            rows.append(_row(key, "Unavailable", ""))
            continue
        price = item.get("price")
        if key == "DXY":
            change = _pct(item.get("percent_change"))
        else:
            change = _bps(item.get("change_bps"))
        rows.append(
            _row(
                key,
                _num(price, 2 if key == "DXY" else 2),
                f"{change} - {_fmt_time(item.get('as_of'))}",
            )
        )
    for label, context in (
        ("Weekly", weekly),
        ("4H", four_hour),
    ):
        analysis = _obj(context.get("analysis"))
        alignment = str(context.get("alignment") or "unavailable")
        rows.append(
            '<div class="data-row"><span>' + _e(label) + "</span><strong>"
            + f'<span class="badge {_ALIGNMENT_CLASSES.get(alignment, "muted")}">'
            + _e(alignment)
            + "</span>"
            + f'<small>{_e(analysis.get("trend", "unknown"))} trend - '
            + f"{_e(analysis.get('momentum', 'unknown'))} momentum</small>"
            + "</strong></div>"
        )
    body = '<div class="data-table">' + "".join(rows) + "</div>"
    return _panel(
        "Market context",
        body,
        "DXY is a proxy; US2Y is context only.",
    )


def _changes_panel(
    data: DashboardData,
    comparison: SnapshotComparison | None = None,
) -> str:
    if comparison is not None:
        return _comparison_panel(comparison)
    if not data.changes:
        body = '<p class="empty">No material change since the previous snapshot.</p>'
    else:
        items = "".join(
            "<li><span>"
            + _e(change.detail)
            + "</span>"
            + f'<span class="badge {_severity_class(change.severity)}">'
            + _e(change.severity)
            + "</span></li>"
            for change in data.changes
        )
        body = f'<ul class="change-list">{items}</ul>'
    return _panel(
        "Changed since previous",
        body,
        "Deterministic diff only.",
        panel_id="changes",
    )


def _comparison_panel(comparison: SnapshotComparison) -> str:
    base = comparison.base
    current = comparison.current
    base_id = _e(str(base.id))
    current_id = _e(str(current.id))
    pct_text = (
        _pct(comparison.close_change_pct)
        if comparison.close_change_pct is not None
        else "n/a"
    )
    summary = (
        '<div class="metric-row">'
        f"<div><span>Base snapshot</span><strong>#{base_id}</strong></div>"
        f"<div><span>Latest snapshot</span><strong>#{current_id}</strong></div>"
        f"<div><span>Base close</span><strong>{_e(_num(base.close))}</strong></div>"
        f"<div><span>Latest close</span><strong>{_e(_num(current.close))}</strong></div>"
        f'<div><span>Close delta</span><strong class="num '
        f'{_move_class(comparison.close_delta)}">'
        f"{_e(f'{comparison.close_delta:+,.2f}')} ({_e(pct_text)})"
        "</strong></div>"
        "</div>"
    )
    if comparison.changes:
        items = "".join(
            "<li><span>"
            + _e(change.detail)
            + "</span>"
            + f'<span class="badge {_severity_class(change.severity)}">'
            + _e(change.severity)
            + "</span></li>"
            for change in comparison.changes
        )
        changes = f'<ul class="change-list">{items}</ul>'
    else:
        changes = (
            '<p class="empty">No material change between '
            f"#{base_id} and #{current_id}.</p>"
        )
    return _panel(
        f"Compared with snapshot #{base.id}",
        summary + changes,
        f"Latest #{current.id} vs #{base.id}; deterministic diff only.",
        panel_id="changes",
    )


def _evidence_panel(value: object) -> str:
    items = value if isinstance(value, list) else []
    if not items:
        return _panel("Evidence", '<p class="empty">No evidence was saved.</p>')
    rows = "".join(
        '<div class="evidence-row"><span class="badge '
        + _STANCE_CLASSES.get(str(item.get("stance")), "muted")
        + '">'
        + _e(str(item.get("stance", "unknown")))
        + "</span><div><strong>"
        + _e(str(item.get("factor", "factor")))
        + "</strong><p>"
        + _e(str(item.get("detail", "")))
        + "</p></div></div>"
        for item in items
        if isinstance(item, dict)
    )
    return _panel("Evidence", rows, "Deterministic factors behind the call.")


def _watch_panel(explanation: dict[str, Any]) -> str:
    items = explanation.get("watch_next")
    if not isinstance(items, list) or not items:
        body = '<p class="empty">No watch items were saved.</p>'
    else:
        body = '<ul class="watch-list">' + "".join(
            f"<li>{_e(str(item))}</li>" for item in items
        ) + "</ul>"
    return _panel("Watch next", body, "What could change the assessment.")


def _specialists_panel(synthesis: MasterSynthesis | None) -> str:
    if synthesis is None:
        return _panel(
            "Specialist panel",
            '<p class="empty">No valid saved snapshot is available for the '
            "specialist panel.</p>",
        )
    consensus = synthesis.consensus
    body = [
        '<p class="panel-copy"><span class="badge '
        + _CONSENSUS_CLASSES.get(consensus, "muted")
        + '">'
        + _e(CONSENSUS_LABELS.get(consensus, consensus))
        + "</span> "
        + _e(synthesis.consensus_reason)
        + "</p>"
    ]
    body.append(
        '<div class="data-table">'
        + "".join(
            '<div class="evidence-row"><span class="badge '
            + _STANCE_CLASSES.get(view.stance, "muted")
            + '">'
            + _e(view.stance)
            + "</span><div><strong>"
            + _e(view.title)
            + "</strong><p>"
            + _e(view.summary)
            + '</p><p class="micro">Strength '
            + _e(str(view.strength))
            + (" - available" if view.available else " - unavailable")
            + "</p></div></div>"
            for view in synthesis.views
        )
        + "</div>"
    )
    if synthesis.strongest:
        body.append(
            '<p class="panel-copy"><strong>Strongest:</strong> '
            + _e(", ".join(synthesis.strongest))
            + "</p>"
        )
    if synthesis.weakest:
        body.append(
            '<p class="panel-copy"><strong>Weakest:</strong> '
            + _e(", ".join(synthesis.weakest))
            + "</p>"
        )
    if synthesis.conflicts:
        body.append(
            '<h3 class="subhead">Conflicts</h3><ul class="watch-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in synthesis.conflicts)
            + "</ul>"
        )
    if synthesis.uncertainties:
        body.append(
            '<h3 class="subhead">Uncertainties</h3><ul class="watch-list">'
            + "".join(
                f"<li>{_e(item)}</li>" for item in synthesis.uncertainties
            )
            + "</ul>"
        )
    return _panel(
        "Specialist panel",
        "".join(body),
        "Deterministic views; no averaging or voting.",
    )


def _master_explanation_panel(
    record: ExplanationRecord | None,
    fresh: bool,
) -> str:
    if record is None:
        return _panel(
            "Master explanation (cached)",
            '<p class="empty">No cached explanation. Run '
            "<code>jarvis explain --save</code> to generate one.</p>",
            "The saved explanation is served from cache; use Ask this "
            "snapshot for a live local answer.",
        )
    badges = []
    if fresh:
        badges.append(
            '<span class="badge positive">matches snapshot #'
            + _e(str(record.snapshot_id))
            + "</span>"
        )
    else:
        badges.append(
            '<span class="badge warning">cached snapshot #'
            + _e(str(record.snapshot_id))
            + "</span>"
        )
    if record.fallback:
        badges.append('<span class="badge warning">deterministic fallback</span>')
    if record.error:
        badges.append('<span class="badge negative">generation error</span>')
    if record.unknown_citations:
        badges.append(
            '<span class="badge negative">unknown citations '
            + _e(", ".join(record.unknown_citations))
            + "</span>"
        )
    elif record.citation_count:
        badges.append(
            '<span class="badge positive">'
            + _e(f"{len(record.cited_source_ids)} source(s) cited")
            + "</span>"
        )
    else:
        badges.append('<span class="badge warning">no source citations</span>')
    blocks = [
        block.strip()
        for block in record.content.replace("\r\n", "\n").split("\n\n")
        if block.strip()
    ] or [record.content.strip()]
    body = [
        '<p class="panel-copy">' + " ".join(badges) + "</p>",
        "".join(
            '<p class="panel-copy">'
            + _e(block).replace("\n", "<br>")
            + "</p>"
            for block in blocks
        ),
        '<p class="micro">Model '
        + _e(record.model)
        + " - recorded "
        + _e(_fmt_time(record.recorded_at))
        + " - "
        + _e(f"{len(record.sources)} cached source(s)")
        + "</p>",
    ]
    return _panel(
        "Master explanation (cached)",
        "".join(body),
        "Model text is untrusted context, not a decision input.",
    )


def _evidence_sources_panel(
    manifest: EvidenceManifest | None,
    cached: ExplanationRecord | None,
) -> str:
    sources = ()
    subtitle = "Citable deterministic snapshot sources."
    if cached is not None and cached.sources:
        sources = cached.sources
        subtitle = (
            f"Cached explanation #{cached.snapshot_id} sources; "
            "citations refer to these ids."
        )
    elif manifest is not None:
        sources = manifest.sources
        if manifest.warnings:
            subtitle = manifest.warnings[0]
    if not sources:
        return _panel(
            "Evidence sources",
            '<p class="empty">No evidence sources are available.</p>',
            subtitle,
        )
    rows = "".join(
        '<div class="evidence-row"><span class="badge neutral">['
        + _e(source.id)
        + "]</span><div><strong>"
        + _e(source.label)
        + (" " if source.stance else "")
        + (
            f'<span class="badge {_STANCE_CLASSES.get(source.stance, "muted")}">'
            + _e(source.stance)
            + "</span>"
            if source.stance
            else ""
        )
        + "</strong><p>"
        + _e(source.detail)
        + '</p><p class="micro">'
        + _e(source.source)
        + "</p></div></div>"
        for source in sources
    )
    return _panel(
        "Evidence sources",
        rows,
        subtitle,
    )


def _analog_panel(report: AnalogReport | None) -> str:
    if report is None:
        return _panel(
            "Historical analogs",
            '<p class="empty">No historical analog report is available.</p>',
            "Completed +1d outcomes only; descriptive context.",
        )
    matched = ", ".join(
        ANALOG_FIELD_LABELS.get(field, field) for field in report.matched_fields
    )
    sample_class = "positive" if report.sufficient else "warning"
    sample_label = "sufficient" if report.sufficient else "insufficient"
    summary = (
        '<div class="metric-row">'
        f"<div><span>Horizon</span><strong>+{report.horizon_days}d</strong></div>"
        f"<div><span>Sample</span><strong>{report.sample_size}</strong></div>"
        f"<div><span>Hit rate</span><strong>{_rate(report.hit_rate)}</strong></div>"
        f"<div><span>Avg return</span><strong>{_pct(report.average_return_pct)}</strong></div>"
        f"<div><span>Median</span><strong>{_pct(report.median_return_pct)}</strong></div>"
        f'<div><span>Sample</span><strong><span class="badge {sample_class}">'
        f"{_e(sample_label)}</span></strong></div>"
        "</div>"
    )
    meta = (
        '<p class="panel-copy"><strong>Matched on:</strong> '
        + _e(matched)
        + (
            " - relaxed "
            + _e(
                ", ".join(
                    ANALOG_FIELD_LABELS.get(field, field)
                    for field in report.relaxed_fields
                )
            )
            if report.relaxed_fields
            else ""
        )
        + "</p>"
    )
    warnings = (
        '<ul class="watch-list">'
        + "".join(f"<li>{_e(item)}</li>" for item in report.warnings)
        + "</ul>"
        if report.warnings
        else ""
    )
    if not report.matches:
        body = summary + meta + warnings
    else:
        rows = "".join(
            "<tr><td>#"
            + _e(str(match.snapshot_id))
            + "</td><td>"
            + _e(_fmt_time(match.generated_at))
            + "</td><td>"
            + _e(match.confidence)
            + " / "
            + _e(match.regime)
            + " / "
            + _e(match.event_risk_level or "unknown")
            + '</td><td class="num '
            + _move_class(match.return_pct)
            + '">'
            + _pct(match.return_pct)
            + "</td><td>"
            + _e(_analog_verdict(match.directional_correct))
            + "</td></tr>"
            for match in report.matches[:8]
        )
        table = _table(
            '<table class="data-table"><thead><tr>'
            "<th>Snap</th><th>Date</th><th>Context</th><th>+1d</th>"
            "<th>Verdict</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>",
            "Historical analogs",
        )
        body = summary + meta + warnings + table
    return _panel(
        "Historical analogs",
        body,
        "Descriptive only; analogs are not a forecast or a vote.",
    )


def _analog_verdict(value: bool | None) -> str:
    if value is True:
        return "hit"
    if value is False:
        return "miss"
    return "no directional call"


_CB_STATE_CLASSES = {
    "ok": "positive",
    "stale": "warning",
    "missing": "muted",
    "insufficient_history": "warning",
    "error": "negative",
}


def _fed_market_path_panel(section: FedMarketPath | None) -> str:
    title = "Fed market path (SOFR-implied)"
    subtitle = "Quarterly context; never a decision input."
    if section is None:
        return _panel(
            title,
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached Fed market path. Run '
            "<code>jarvis intel fed --refresh --save</code> to fetch the "
            "Atlanta Fed MPT and NY Fed EFFR context.</p>",
            subtitle,
        )
    state_class = _CB_STATE_CLASSES.get(section.state.value, "muted")
    body = (
        '<p class="panel-copy">State: <span class="badge '
        + state_class
        + '">'
        + _e(section.state.value)
        + "</span> | fetched "
        + _e(section.fetched_at)
        + "</p>"
    )
    if section.state is DataState.ERROR:
        if section.warnings:
            body += (
                '<ul class="warning-list">'
                + "".join(
                    f"<li>{_e(warning)}</li>" for warning in section.warnings
                )
                + "</ul>"
            )
        body += (
            '<p class="panel-copy">Source: '
            + _e(section.source)
            + ". No numeric values are shown for this state.</p>"
            '<p class="panel-copy">'
            + _e(FED_MARKET_SCOPE_CAVEAT)
            + "</p>"
        )
        return _panel(title, body, subtitle)
    effr = section.effr
    if effr is not None:
        effr_rate = f"{effr.rate_pct:.2f}%"
        effr_date = effr.effective_date
        ny_range = effr.target_range_pct
    else:
        effr_rate = "n/a"
        effr_date = "n/a"
        ny_range = "n/a"
    body += (
        '<div class="metric-row">'
        "<div><span>MPT as of</span><strong>"
        + _e(section.observation_date or "n/a")
        + "</strong></div>"
        "<div><span>Prior MPT</span><strong>"
        + _e(section.previous_observation_date or "n/a")
        + "</strong></div>"
        "<div><span>MPT target range</span><strong>"
        + _e(section.target_range or "n/a")
        + "</strong></div>"
        "<div><span>NY Fed EFFR</span><strong>"
        + _e(effr_rate)
        + "</strong></div>"
        "<div><span>EFFR as of</span><strong>"
        + _e(effr_date)
        + "</strong></div>"
        "<div><span>NY Fed target range</span><strong>"
        + _e(ny_range)
        + "</strong></div>"
        "</div>"
    )
    rows = []
    for window in section.windows:
        rows.append(
            "<tr><td>"
            + _e(window.quarter_label)
            + "</td><td>"
            + _e(window.reference_start)
            + '</td><td class="num">'
            + _e(f"{window.mean_rate_bps:.2f}")
            + '</td><td class="num">'
            + _e(f"{window.p25_bps:.2f}")
            + '</td><td class="num">'
            + _e(f"{window.p75_bps:.2f}")
            + '</td><td class="num">'
            + _e(f"{window.mode_bps:.2f}")
            + '</td><td class="num">'
            + _e(f"{window.p_cut:.2f}%")
            + '</td><td class="num">'
            + _e(f"{window.p_in_range:.2f}%")
            + '</td><td class="num">'
            + _e(f"{window.p_hike:.2f}%")
            + '</td><td class="num">'
            + _e(_fed_signed(window.delta_mean_bps))
            + '</td><td class="num">'
            + _e(_fed_signed(window.delta_p_cut, "pp"))
            + '</td><td class="num">'
            + _e(_fed_signed(window.delta_p_in_range, "pp"))
            + '</td><td class="num">'
            + _e(_fed_signed(window.delta_p_hike, "pp"))
            + "</td></tr>"
        )
    table = _table(
        '<table class="data-table"><thead><tr>'
        "<th>Quarter</th><th>Starts</th><th>Mean bps</th>"
        "<th>25th</th><th>75th</th><th>Mode</th>"
        "<th>P(cut)</th><th>P(in range)</th><th>P(hike)</th>"
        "<th>&Delta; mean bps</th><th>&Delta; cut</th>"
        "<th>&Delta; in range</th><th>&Delta; hike</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>",
        title,
    )
    body += table
    if section.warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(
                f"<li>{_e(warning)}</li>" for warning in section.warnings
            )
            + "</ul>"
        )
    body += (
        '<p class="panel-copy">Sources: '
        + _e(section.source)
        + ". Repricing is versus the prior MPT observation; "
        + _e(FED_MARKET_SCOPE_CAVEAT)
        + "</p>"
    )
    return _panel(title, body, subtitle)


def _fed_signed(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}{suffix}"


def _cme_num(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _cme_panel(section: CmeContext | None) -> str:
    title = "CME market context"
    subtitle = "Manual cached snapshot; never a decision input."
    if section is None:
        return _panel(
            title,
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached CME market context. Run '
            "<code>jarvis cme --refresh --save</code> with the local CME "
            "service running.</p>",
            subtitle,
        )
    state_class = _CB_STATE_CLASSES.get(section.state.value, "muted")
    body = (
        '<p class="panel-copy">State: <span class="badge '
        + state_class
        + '">'
        + _e(section.state.value)
        + "</span> | fetched "
        + _e(section.fetched_at)
        + " | saved "
        + _e(section.saved_at or "n/a")
        + " | sections: gold="
        + _e(section.section_states["gold"])
        + ", fedwatch="
        + _e(section.section_states["fedwatch"])
        + ", sofr_curve="
        + _e(section.section_states["sofr_curve"])
        + "</p>"
    )
    if section.state is DataState.ERROR:
        if section.warnings:
            body += (
                '<ul class="warning-list">'
                + "".join(
                    f"<li>{_e(warning)}</li>" for warning in section.warnings
                )
                + "</ul>"
            )
        body += (
            '<p class="panel-copy">Source: '
            + _e(section.source)
            + ". No numeric values are shown for this state.</p>"
            '<p class="panel-copy">'
            + _e(CME_SCOPE_CAVEAT)
            + "</p>"
        )
        return _panel(title, body, subtitle)
    if section.warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(
                f"<li>{_e(warning)}</li>" for warning in section.warnings
            )
            + "</ul>"
        )
    if section.gold is not None:
        summary_rows = []
        term_rows = []
        for symbol in section.gold.symbols:
            quote = symbol.quote
            front = (
                symbol.term_structure[0].month
                if symbol.term_structure
                else "n/a"
            )
            summary_rows.append(
                "<tr><td>"
                + _e(symbol.symbol)
                + "</td><td>"
                + _e(symbol.product or "n/a")
                + "</td><td>"
                + _e(front)
                + "</td><td>"
                + _e(quote.quote_code if quote is not None else "n/a")
                + '</td><td class="num">'
                + _e(
                    _cme_num(
                        quote.last if quote is not None else None
                    )
                )
                + '</td><td class="num">'
                + _e(
                    _cme_num(
                        quote.change if quote is not None else None
                    )
                )
                + '</td><td class="num">'
                + _e(_cme_num(symbol.roll_to_next))
                + '</td><td class="num">'
                + _e(_cme_num(symbol.total_future_volume, 0))
                + '</td><td class="num">'
                + _e(_cme_num(symbol.total_open_interest, 0))
                + "</td></tr>"
            )
            for contract in symbol.term_structure:
                term_rows.append(
                    "<tr><td>"
                    + _e(symbol.symbol)
                    + "</td><td>"
                    + _e(contract.month)
                    + '</td><td class="num">'
                    + _e(_cme_num(contract.settle, 4))
                    + '</td><td class="num">'
                    + _e(_cme_num(contract.volume, 0))
                    + '</td><td class="num">'
                    + _e(_cme_num(contract.open_interest, 0))
                    + "</td></tr>"
                )
        body += "<h3>Gold futures</h3>" + _table(
            '<table class="data-table"><thead><tr>'
            "<th>Symbol</th><th>Product</th><th>Front</th>"
            "<th>Quote</th><th>Last</th><th>Change</th><th>Roll</th>"
            "<th>Total volume</th><th>Total OI</th>"
            f"</tr></thead><tbody>{''.join(summary_rows)}</tbody></table>",
            "CME gold futures summary",
        )
        if term_rows:
            body += _table(
                '<table class="data-table"><thead><tr>'
                "<th>Symbol</th><th>Contract</th><th>Settle</th>"
                "<th>Volume</th><th>Open interest</th>"
                f"</tr></thead><tbody>{''.join(term_rows)}</tbody></table>",
                "CME gold term structure",
            )
    else:
        body += (
            '<p class="panel-copy">Gold section: '
            '<span class="badge negative">unavailable</span> '
            "(see warnings).</p>"
        )
    if section.fedwatch is not None:
        rows = []
        for meeting in section.fedwatch.meetings:
            changes = {
                item.window: item.change_bp for item in meeting.repricing
            }
            rows.append(
                "<tr><td>"
                + _e(meeting.meeting)
                + "</td><td>"
                + _e(meeting.as_of)
                + "</td><td>"
                + _e(meeting.top_range)
                + '</td><td class="num">'
                + _e(f"{meeting.top_probability * 100:.2f}%")
                + '</td><td class="num">'
                + _e(_cme_num(meeting.expected_target_rate_pct, 4))
                + '</td><td class="num">'
                + _e(_cme_num(changes.get("1d")))
                + '</td><td class="num">'
                + _e(_cme_num(changes.get("1w")))
                + '</td><td class="num">'
                + _e(_cme_num(changes.get("1m")))
                + "</td></tr>"
            )
        body += (
            "<h3>FedWatch single-meeting odds</h3>"
            + _table(
                '<table class="data-table"><thead><tr>'
                "<th>Meeting</th><th>As of</th><th>Top range</th>"
                "<th>P(top)</th><th>Expected %</th>"
                "<th>&Delta; 1d bp</th><th>&Delta; 1w bp</th>"
                "<th>&Delta; 1m bp</th>"
                f"</tr></thead><tbody>{''.join(rows)}</tbody></table>",
                "CME FedWatch meeting odds",
            )
        )
    else:
        body += (
            '<p class="panel-copy">FedWatch section: '
            '<span class="badge negative">unavailable</span> '
            "(see warnings).</p>"
        )
    if section.sofr_curve is not None:
        rows = []
        for symbol in section.sofr_curve.symbols:
            if not symbol.contracts:
                rows.append(
                    "<tr><td>"
                    + _e(symbol.symbol)
                    + '</td><td colspan="5" class="empty">No contracts.'
                    "</td></tr>"
                )
                continue
            for contract in symbol.contracts:
                rows.append(
                    "<tr><td>"
                    + _e(symbol.symbol)
                    + "</td><td>"
                    + _e(contract.quote_code)
                    + "</td><td>"
                    + _e(contract.expiration_month or "n/a")
                    + '</td><td class="num">'
                    + _e(_cme_num(contract.last, 4))
                    + '</td><td class="num">'
                    + _e(_cme_num(contract.prior_settle, 4))
                    + '</td><td class="num">'
                    + _e(f"{contract.implied_rate_pct:.4f}%")
                    + "</td></tr>"
                )
        body += (
            "<h3>SOFR implied curve</h3>"
            + _table(
                '<table class="data-table"><thead><tr>'
                "<th>Symbol</th><th>Contract</th><th>Expiration</th>"
                "<th>Last</th><th>Prior settle</th><th>Implied rate</th>"
                f"</tr></thead><tbody>{''.join(rows)}</tbody></table>",
                "CME SOFR implied curve",
            )
        )
    else:
        body += (
            '<p class="panel-copy">SOFR curve section: '
            '<span class="badge negative">unavailable</span> '
            "(see warnings).</p>"
        )
    body += (
        '<p class="panel-copy">Source: '
        + _e(section.source)
        + ". "
        + _e(CME_DELAY_NOTE)
        + " "
        + _e(CME_LICENSE_NOTE)
        + " "
        + _e(CME_SCOPE_CAVEAT)
        + "</p>"
    )
    return _panel(title, body, subtitle)


def _cb_reserves_panel(section: CbReserves | None) -> str:
    if section is None:
        return _panel(
            "Central-bank reserves (IMF IRFCL)",
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached central-bank reserves. Run '
            "<code>jarvis intel gold --refresh --save</code> to fetch the "
            "official IMF monthly series.</p>",
            "Context only; not a decision input.",
        )
    state = section.state
    state_class = _CB_STATE_CLASSES.get(state.value, "muted")
    if state in (DataState.OK, DataState.STALE):
        summary = (
            '<div class="metric-row">'
            f"<div><span>Month</span><strong>"
            f"{_e(section.as_of_month or 'n/a')}</strong></div>"
            f'<div><span>State</span><strong><span class="badge {state_class}">'
            f"{_e(state.value)}</span></strong></div>"
            f"<div><span>Total tonnes</span><strong>"
            f"{_e(f'{section.total_tonnes:,.2f}')}</strong></div>"
            f"<div><span>Holders</span><strong>"
            f"{_e(str(section.holders_count))}</strong></div>"
            "</div>"
        )
        rows = "".join(
            '<tr><td class="num">'
            + _e(str(index))
            + "</td><td>"
            + _e(holder.iso3)
            + " "
            + _e(holder.name)
            + '</td><td class="num">'
            + _e(f"{holder.tonnes:,.2f}")
            + '</td><td class="num">'
            + _e(
                (
                    f"{holder.pct_of_reserves:.2f}% "
                    f"({holder.pct_as_of_month})"
                )
                if holder.pct_of_reserves is not None
                else "n/a"
            )
            + "</td></tr>"
            for index, holder in enumerate(section.top_holders, start=1)
        )
        table = _table(
            '<table class="data-table"><thead><tr>'
            "<th>#</th><th>Holder</th><th>Tonnes</th>"
            "<th>% reserves</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>",
            "Top central-bank gold holders",
        )
        body = (
            summary
            + table
            + '<p class="panel-copy"><strong>Top 12m buyers:</strong> '
            + _e(_cb_movers_text(section.top_buyers_12m))
            + "</p>"
            + '<p class="panel-copy"><strong>Top 12m sellers:</strong> '
            + _e(_cb_movers_text(section.top_sellers_12m))
            + "</p>"
        )
    else:
        body = (
            '<p class="panel-copy">State: '
            f'<span class="badge {state_class}">{_e(state.value)}</span>. '
            "Numeric values are omitted for this state.</p>"
        )
    if section.warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in section.warnings)
            + "</ul>"
        )
    body += (
        '<p class="panel-copy">Source: '
        + _e(section.source)
        + " - "
        + _e(section.source_url)
        + " (indicator "
        + _e(section.indicator)
        + "). Monthly official data published with a lag; values converted "
        "from fine troy ounces at 32,150.7466 oz/t.</p>"
    )
    return _panel(
        "Central-bank reserves (IMF IRFCL)",
        body,
        "Official free data; context only, never a decision input.",
    )


def _cb_movers_text(movers: tuple[CbMover, ...]) -> str:
    if not movers:
        return "none reported"
    return "; ".join(
        f"{mover.iso3} {mover.name}: {mover.delta_tonnes_12m:+,.2f} t "
        f"({mover.from_month} to {mover.to_month})"
        for mover in movers
    )


def _cross_currency_panel(
    entries: tuple[CrossCurrencyGold, ...],
) -> str:
    if not entries:
        return _panel(
            "Cross-currency gold (daily)",
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached cross-currency gold. Run '
            "<code>jarvis intel gold --refresh --save</code> to fetch "
            "ECB reference FX and the XAU/USD daily close.</p>",
            "Context only; not a decision input.",
        )
    rows = []
    warnings: list[str] = []
    for entry in entries:
        state_class = _CB_STATE_CLASSES.get(entry.state.value, "muted")
        warnings.extend(entry.warnings)
        if entry.state in (DataState.OK, DataState.STALE):
            fx_text = (
                f"{entry.fx_pair} {entry.fx_rate:,.6f} "
                f"({entry.fx_orientation}, {entry.fx_date})"
            )
            rows.append(
                "<tr><td>"
                + _e(entry.pair)
                + '</td><td class="num">'
                + _e(_num(entry.value))
                + '</td><td class="num">'
                + _e(_num(entry.gold_usd))
                + "</td><td>"
                + _e(fx_text)
                + '</td><td><span class="badge '
                + state_class
                + '">'
                + _e(entry.state.value)
                + "</span></td></tr>"
            )
        else:
            rows.append(
                "<tr><td>"
                + _e(entry.pair)
                + '</td><td class="num">n/a</td><td class="num">n/a</td>'
                + "<td>n/a</td><td><span class=\"badge "
                + state_class
                + '">'
                + _e(entry.state.value)
                + "</span></td></tr>"
            )
    table = _table(
        '<table class="data-table"><thead><tr>'
        "<th>Pair</th><th>Converted</th><th>XAU/USD</th>"
        "<th>FX reference</th><th>State</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>",
        "Cross-currency gold conversions",
    )
    first = entries[0]
    body = table
    if warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in warnings)
            + "</ul>"
        )
    body += (
        '<p class="panel-copy">Source: '
        + _e(first.gold_source)
        + " and "
        + _e(first.fx_source)
        + " - "
        + _e(first.fx_source_url)
        + ". Derived values are JARVIS calculations; stale FX threshold "
        "is 3 calendar days.</p>"
    )
    return _panel(
        "Cross-currency gold (daily)",
        body,
        "ECB reference FX; context only, never a decision input.",
    )


def _drivers_panel(drivers: tuple[GoldDriver, ...]) -> str:
    if not drivers:
        return _panel(
            "Gold market drivers",
            '<p class="panel-copy">Section state: '
            '<span class="badge muted">missing</span>.</p>'
            '<p class="empty">No cached gold market drivers. Run '
            "<code>jarvis intel gold --refresh --save</code> to compute "
            "30-observation correlations.</p>",
            "Context only; not a decision input.",
        )
    rows = []
    warnings: list[str] = []
    sources: list[str] = []
    for driver in drivers:
        state_class = _CB_STATE_CLASSES.get(driver.state.value, "muted")
        warnings.extend(driver.warnings)
        if driver.source not in sources:
            sources.append(driver.source)
        if driver.state is DataState.OK:
            rows.append(
                "<tr><td>"
                + _e(driver.symbol)
                + "</td><td>"
                + _e(driver.label)
                + '</td><td class="num">'
                + _e(f"{driver.value:g}")
                + '</td><td class="num">'
                + _e(_pct(driver.change_pct))
                + '</td><td class="num">'
                + _e(f"{driver.correlation_30d:+.4f}")
                + '</td><td class="num">'
                + _e(str(driver.observations))
                + "</td><td>"
                + _e(driver.as_of or "n/a")
                + '</td><td><span class="badge '
                + state_class
                + '">'
                + _e(driver.state.value)
                + "</span></td></tr>"
            )
        else:
            rows.append(
                "<tr><td>"
                + _e(driver.symbol)
                + "</td><td>"
                + _e(driver.label)
                + '</td><td class="num">n/a</td><td class="num">n/a</td>'
                + '<td class="num">n/a</td><td class="num">n/a</td>'
                + "<td>n/a</td><td><span class=\"badge "
                + state_class
                + '">'
                + _e(driver.state.value)
                + "</span></td></tr>"
            )
    table = _table(
        '<table class="data-table"><thead><tr>'
        "<th>Symbol</th><th>Label</th><th>Value</th><th>Change</th>"
        "<th>Corr 30d</th><th>n</th><th>As of</th><th>State</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>",
        "Gold market drivers",
    )
    body = table
    if warnings:
        body += (
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in warnings)
            + "</ul>"
        )
    body += (
        '<p class="panel-copy">Sources: '
        + _e("; ".join(sources))
        + ". Pearson correlation over paired daily percent-change returns; "
        "descriptive context, not causation or a trading signal.</p>"
    )
    return _panel(
        "Gold market drivers",
        body,
        "Deterministic correlations; context only, never a decision input.",
    )


def _cot_panel(context: CotContext | None) -> str:
    if context is None:
        return _panel(
            "CFTC positioning (COT)",
            '<p class="empty">No cached COT context. Run '
            "<code>jarvis cot --save</code> to fetch the official weekly "
            "CFTC report.</p>",
            "Context only; not a decision input.",
        )
    lag_class = "warning" if context.lag_days > 10 else "positive"
    summary = (
        '<div class="metric-row">'
        f"<div><span>Report date</span><strong>{_e(context.report_date)}</strong></div>"
        f'<div><span>Lag</span><strong><span class="badge {lag_class}">'
        f"{_e(str(context.lag_days))}d</span></strong></div>"
        f"<div><span>Open interest</span><strong>{_e(_cot_int(context.open_interest))}</strong></div>"
        f"<div><span>Non-comm net</span><strong>{_e(_cot_signed(context.noncommercial_net))}</strong></div>"
        f"<div><span>Net / OI</span><strong>{_e(f'{context.noncommercial_net_pct_open_interest:+.2f}%')}</strong></div>"
        f"<div><span>Weekly net change</span><strong>{_e(_cot_change(context.noncommercial_net_change))}</strong></div>"
        "</div>"
    )
    position_lines = (
        '<p class="panel-copy">'
        f"Non-commercial long {_e(_cot_int(context.noncommercial_long))} / "
        f"short {_e(_cot_int(context.noncommercial_short))} / "
        f"spread {_e(_cot_int(context.noncommercial_spread))}. "
        f"Commercial net {_e(_cot_signed(context.commercial_net))}; "
        f"non-reportable net {_e(_cot_signed(context.nonreportable_net))}."
        "</p>"
    )
    rows = "".join(
        "<tr><td>"
        + _e(week.report_date)
        + '</td><td class="num">'
        + _e(_cot_int(week.open_interest))
        + '</td><td class="num">'
        + _e(_cot_signed(week.noncommercial_net))
        + '</td><td class="num">'
        + _e(f"{week.noncommercial_net_pct_open_interest:+.2f}%")
        + "</td></tr>"
        for week in context.weeks[:8]
    )
    table = _table(
        '<table class="data-table"><thead><tr>'
        "<th>Report date</th><th>Open interest</th><th>Non-comm net</th>"
        "<th>Net / OI</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>",
        "Weekly COT reports",
    )
    warnings = "".join(
        f'<li>{_e(item)}</li>' for item in context.warnings
    )
    warnings_block = (
        f'<ul class="warning-list">{warnings}</ul>' if warnings else ""
    )
    body = (
        summary
        + position_lines
        + warnings_block
        + table
        + '<p class="panel-copy">Source: '
        + _e(context.source)
        + " ("
        + _e(context.contract_code)
        + "). Weekly positions are as of Tuesday and released Friday."
        "</p>"
    )
    return _panel(
        "CFTC positioning (COT)",
        body,
        "Official free data; context only, never a decision input.",
    )


def _cot_int(value: int) -> str:
    return f"{value:,}"


def _cot_signed(value: int) -> str:
    return f"{value:+,}"


def _cot_change(value: int | None) -> str:
    return "n/a" if value is None else f"{value:+,}"


def _calendar_panel(event_risk: dict[str, Any]) -> str:
    events = event_risk.get("events")
    summary = str(event_risk.get("summary") or "Calendar is unavailable.")
    if not isinstance(events, list) or not events:
        body = f'<p class="empty">{_e(summary)}</p>'
    else:
        rows = "".join(
            '<div class="event-row"><time>'
            + _e(_fmt_time(event.get("scheduled_at")))
            + "</time><div><strong>"
            + _e(str(event.get("title", "Event")))
            + "</strong><small>Forecast "
            + _e(str(event.get("forecast") or "n/a"))
            + " - previous "
            + _e(str(event.get("previous") or "n/a"))
            + "</small></div><span class=\"badge "
            + _severity_class(str(event.get("impact", "medium")))
            + '">'
            + _e(str(event.get("impact", "medium")))
            + "</span></div>"
            for event in events[:6]
            if isinstance(event, dict)
        )
        body = f'<p class="panel-copy">{_e(summary)}</p>' + rows
    return _panel(
        "Scheduled risk",
        body,
        "Third-party calendar; times and releases can change.",
    )


def _news_panel(news: dict[str, Any]) -> str:
    items = news.get("items")
    if not isinstance(items, list) or not items:
        return _panel("Headlines", '<p class="empty">No headlines available.</p>')
    coverage = _news_coverage(news.get("category_coverage"))
    rows = "".join(
        '<div class="news-row"><div><strong>'
        + _e(str(item.get("title", "Headline")))
        + "</strong><small>"
        + _e(_news_sources(item))
        + " - "
        + _e(_fmt_time(item.get("published_at")))
        + "</small></div></div>"
        for item in items[:5]
        if isinstance(item, dict)
    )
    return _panel(
        "Headlines",
        coverage + rows,
        "Context only; untrusted third-party text. "
        "Source counts are not truth verification.",
    )


def _news_sources(item: dict[str, Any]) -> str:
    sources = item.get("sources")
    if isinstance(sources, list):
        names = [
            source
            for source in sources
            if isinstance(source, str) and source.strip()
        ]
        if names:
            return "; ".join(names)
    return str(item.get("source", "source"))


def _news_coverage(value: object) -> str:
    if not isinstance(value, list):
        return ""
    parts: list[str] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        sources = entry.get("sources")
        count = (
            len(sources)
            if isinstance(sources, list)
            else 0
        )
        headlines = entry.get("headline_count")
        if count <= 0 or not isinstance(headlines, int) or headlines <= 0:
            continue
        official = (
            " (official)" if entry.get("official_source") is True else ""
        )
        parts.append(
            f"{entry.get('category', 'category')}: "
            f"{count} src/{headlines}{official}"
        )
    if not parts:
        return ""
    return (
        '<p class="news-coverage"><small>Coverage: '
        + _e("; ".join(parts))
        + "</small></p>"
    )


def _history_panel(data: DashboardData) -> str:
    if not data.records:
        return _panel("Recent snapshots", '<p class="empty">No saved snapshots.</p>')
    records = data.records[:_HISTORY_TABLE_LIMIT]
    header = (
        "<thead><tr><th>#</th><th>Time</th><th>Bias</th><th>Conf.</th>"
        "<th>Regime</th><th>Close</th><th>Chg</th><th>Event</th>"
        "<th>Compare</th></tr></thead>"
    )
    rows = "".join(
        "<tr><td>"
        + _e(str(record.id))
        + "</td><td>"
        + _e(_fmt_time(record.generated_at))
        + "</td><td><span class=\"badge "
        + _BIAS_CLASSES.get(record.bias, "neutral")
        + '">'
        + _e(_BIAS_LABELS.get(record.bias, record.bias))
        + "</span></td><td>"
        + _e(record.confidence)
        + "</td><td>"
        + _e(record.regime)
        + "</td><td class=\"num\">"
        + _num(record.close)
        + "</td><td class=\"num "
        + _move_class(record.change_pct)
        + '">'
        + _pct(record.change_pct)
        + "</td><td>"
        + _e(record.event_risk_level or "unknown")
        + "</td><td>"
        + (
            f'<a href="?compare={record.id}#changes">Compare</a>'
            if record.id is not None
            else "n/a"
        )
        + "</td></tr>"
        for record in records
    )
    table = _table(
        f'<table class="data-table">{header}<tbody>{rows}</tbody></table>',
        "Recent snapshots",
    )
    return _panel(
        "Recent snapshots",
        table,
        f"Latest {len(records)} of {data.history_count} saved.",
    )


def _outcomes_panel(data: DashboardData) -> str:
    if not data.outcome_summary:
        return _panel(
            "Outcomes",
            '<p class="empty">No stored outcomes yet. '
            "Run <code>review outcomes --save</code>.</p>",
        )
    cards = "".join(
        '<div class="outcome-card"><span>+'
        + _e(str(horizon))
        + "d</span><strong>"
        + _e(f"{stats.complete} complete")
        + "</strong><small>"
        + _e(f"{stats.pending} pending - {stats.unavailable} unavailable")
        + "<br>"
        + _e(_hit_text(stats))
        + "</small></div>"
        for horizon, stats in sorted(data.outcome_summary.items())
    )
    rows = "".join(
        "<tr><td>#"
        + _e(str(outcome.snapshot_id))
        + "</td><td>+"
        + _e(str(outcome.horizon_days))
        + "d</td><td><span class=\"badge "
        + _STATUS_CLASSES.get(outcome.status, "muted")
        + '">'
        + _e(outcome.status)
        + "</span></td><td>"
        + _e(_BIAS_LABELS.get(outcome.bias, outcome.bias))
        + "</td><td class=\"num "
        + _move_class(outcome.return_pct)
        + '">'
        + _pct(outcome.return_pct)
        + '</td><td class="wrap">'
        + _e(_verdict(outcome))
        + "</td></tr>"
        for outcome in data.outcomes[:8]
    )
    table = _table(
        '<table class="data-table">'
        "<thead><tr><th>Snap</th><th>Horizon</th><th>Status</th>"
        "<th>Bias</th><th>Return</th><th>Verdict</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>",
        "Recent outcomes",
    )
    body = (
        f'<div class="outcome-grid">{cards}</div>'
        + _analytics_block(data.outcome_analytics)
        + table
    )
    return _panel(
        "Outcomes",
        body,
        "Directional hit rate only for buy/sell calls; sample-size aware.",
    )


def _analytics_block(items: tuple[OutcomeAnalytics, ...]) -> str:
    if not items:
        return ""
    parts: list[str] = []
    calibration = _calibration_table(items)
    if calibration:
        parts.append('<h3 class="subhead">Calibration</h3>' + calibration)
    patterns = _pattern_table(items)
    if patterns:
        parts.append('<h3 class="subhead">Context patterns</h3>' + patterns)
    return "".join(parts)


def _calibration_table(items: tuple[OutcomeAnalytics, ...]) -> str:
    rows: list[str] = []
    for item in items:
        for band in item.calibration:
            if band.complete == 0:
                continue
            rows.append(
                "<tr><td>+"
                + _e(str(item.horizon_days))
                + "d</td><td>"
                + _e(band.confidence)
                + '</td><td class="num">'
                + _e(str(band.complete))
                + '</td><td class="num">'
                + _e(f"{band.hits}/{band.samples}")
                + '</td><td class="num">'
                + _e(_rate(band.hit_rate))
                + '</td><td class="wrap">'
                + _e(_ci_text(band.hit_rate_low, band.hit_rate_high))
                + "</td><td>"
                + _sample_badge(band.sufficient, item.min_samples)
                + "</td></tr>"
            )
    if not rows:
        return ""
    return _table(
        '<table class="data-table"><thead><tr>'
        "<th>Horizon</th><th>Confidence</th><th>Complete</th><th>Hits</th>"
        "<th>Hit rate</th><th>95% CI</th><th>Sample</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>",
        "Confidence calibration",
    )


def _pattern_table(items: tuple[OutcomeAnalytics, ...]) -> str:
    flat = [
        (item.horizon_days, item.min_samples, row)
        for item in items
        for row in item.patterns
        if row.complete
    ]
    if not flat:
        return ""
    flat.sort(key=lambda entry: (-entry[2].samples, -entry[2].complete, entry[2].values))
    rows = "".join(
        "<tr><td>+"
        + _e(str(horizon))
        + "d</td><td>"
        + _e(row.label)
        + '</td><td class="num">'
        + _e(str(row.complete))
        + '</td><td class="num">'
        + _e(f"{row.hits}/{row.samples}")
        + '</td><td class="num">'
        + _e(_rate(row.hit_rate))
        + '</td><td class="wrap">'
        + _e(_ci_text(row.hit_rate_low, row.hit_rate_high))
        + "</td><td>"
        + _sample_badge(row.sufficient, min_samples)
        + "</td></tr>"
        for horizon, min_samples, row in flat[:12]
    )
    return _table(
        '<table class="data-table"><thead><tr>'
        "<th>Horizon</th><th>Pattern</th><th>Complete</th><th>Hits</th>"
        "<th>Hit rate</th><th>95% CI</th><th>Sample</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>",
        "Context patterns",
    )


def _sample_badge(sufficient: bool, min_samples: int) -> str:
    if sufficient:
        return '<span class="badge positive">sufficient</span>'
    return (
        '<span class="badge warning">n&lt;'
        + _e(str(min_samples))
        + "</span>"
    )


def _rate(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100.0:.1f}%"


def _ci_text(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return "n/a"
    return f"{low * 100.0:.1f}%-{high * 100.0:.1f}%"


def _forecast_scorecard_panel(card: Scorecard | None) -> str:
    subtitle = "Fixed-rule calibration; not a decision input."
    if card is None:
        return _panel(
            "Forecast journal scorecard",
            '<p class="empty"><span class="badge muted">missing</span> '
            "No forecast scorecard is available. Run "
            "<code>jarvis forecast issue --save</code> to start the "
            "journal.</p>",
            subtitle,
        )
    if not card.slices:
        return _panel(
            "Forecast journal scorecard",
            '<p class="empty"><span class="badge muted">missing</span> '
            "No forecasts have been recorded yet.</p>",
            subtitle,
        )
    blocks: list[str] = []
    for item in card.slices:
        status = (
            '<span class="badge positive">measurable</span>'
            if item.measurable
            else '<span class="badge warning">not measurable</span>'
        )
        metrics = (
            '<div class="metric-row">'
            f"<div><span>Families</span><strong>{item.families}</strong></div>"
            f"<div><span>Resolved</span><strong>{item.resolvable}</strong></div>"
            f"<div><span>Pending</span><strong>{item.pending}</strong></div>"
            f"<div><span>YES / NO</span><strong>{item.yes} / {item.no}</strong></div>"
            f"<div><span>VOID</span><strong>{item.void}</strong></div>"
            f"<div><span>VOID rate</span><strong>{_e(_rate(item.void_rate))}</strong></div>"
            "</div>"
        )
        if item.measurable:
            metrics += (
                '<p class="panel-copy"><strong>Brier:</strong> '
                + _e(f"{item.brier:.4f}" if item.brier is not None else "n/a")
                + " - <strong>YES rate Wilson 95%:</strong> "
                + _e(_ci_text(item.wilson_low, item.wilson_high))
                + "</p>"
            )
        else:
            metrics += (
                '<p class="panel-copy">Not yet measurable: need at least '
                f"{item.min_families} resolved families, {item.min_yes} YES, "
                f"and {item.min_no} NO.</p>"
            )
        blocks.append(
            '<div class="data-table"><p class="panel-copy"><strong>'
            + _e(f"{item.rule_id}/{item.rule_version}")
            + "</strong> "
            + _e(item.methodology_version)
            + " "
            + status
            + "</p>"
            + metrics
            + "</div>"
        )
    if card.warnings:
        blocks.append(
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(warning)}</li>" for warning in card.warnings)
            + "</ul>"
        )
    return _panel(
        "Forecast journal scorecard",
        "".join(blocks),
        subtitle,
    )


def _convergence_panel(report: ConvergenceReport | None) -> str:
    subtitle = "Deterministic context only; never a decision input."
    if report is None:
        return _panel(
            "Context convergence",
            '<p class="empty">No convergence report is available.</p>',
            subtitle,
        )
    classes = {
        "upward": "positive",
        "downward": "negative",
        "neutral": "neutral",
        "missing": "muted",
    }
    badges = (
        '<span class="badge warning">missing: '
        + str(len(report.missing))
        + "</span>"
        if report.missing
        else '<span class="badge positive">complete</span>'
    )
    if report.conflicts:
        badges += (
            '<span class="badge negative">conflicts: '
            + str(len(report.conflicts))
            + "</span>"
        )
    body = [
        '<p class="panel-copy">'
        + badges
        + " "
        + _e(report.summary)
        + "</p>"
    ]
    if report.observations:
        items = "".join(
            '<li><span class="badge '
            + classes.get(item.direction, "muted")
            + '">'
            + _e(item.direction)
            + "</span> <strong>"
            + _e(item.label)
            + "</strong> - "
            + _e(item.detail)
            + "</li>"
            for item in report.observations
        )
        body.append('<h3 class="subhead">Observations</h3><ul class="watch-list">' + items + "</ul>")
    if report.conflicts:
        items = "".join(
            "<li><strong>"
            + _e(item.title)
            + "</strong> - "
            + _e(item.detail)
            + "</li>"
            for item in report.conflicts
        )
        body.append('<h3 class="subhead">Conflicts</h3><ul class="warning-list">' + items + "</ul>")
    if report.missing:
        items = "".join(
            "<li><strong>"
            + _e(item.label)
            + "</strong> - "
            + _e(item.detail)
            + "</li>"
            for item in report.missing
        )
        body.append('<h3 class="subhead">Missing context</h3><ul class="watch-list">' + items + "</ul>")
    if report.warnings:
        body.append(
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in report.warnings)
            + "</ul>"
        )
    body.append('<p class="micro">' + _e(report.notice) + "</p>")
    return _panel("Context convergence", "".join(body), subtitle)


def _companion_panel(status: CompanionStatus | None) -> str:
    subtitle = (
        "Read-only companion flags and local counts; "
        "no memory or transcript content in this panel."
    )
    if status is None:
        return _panel(
            "Companion",
            '<p class="empty"><span class="badge muted">unavailable</span> '
            "Companion status is unavailable; see warnings.</p>",
            subtitle,
        )
    flags = (
        '<div class="metric-row">'
        f"<div><span>Companion</span><strong>"
        f"{'enabled' if status.enabled else 'disabled'}</strong></div>"
        f"<div><span>Voice</span><strong>"
        f"{'on' if status.voice else 'off'}</strong></div>"
        f"<div><span>Speech-to-text</span><strong>"
        f"{'on' if status.stt else 'off'}</strong></div>"
        f"<div><span>Memory</span><strong>"
        f"{'on' if status.memory else 'off'}</strong></div>"
        f"<div><span>Memory context</span><strong>"
        f"{'on' if status.memory_context else 'off'}</strong></div>"
        f"<div><span>Transcripts</span><strong>"
        f"{'on' if status.transcripts else 'off'}</strong></div>"
        "</div>"
    )
    database_badges = (
        f'<span class="badge {"positive" if status.database_present else "warning"}">'
        f'approval DB {"present" if status.database_present else "absent"}</span> '
        f'<span class="badge {"positive" if status.memory_database_present else "warning"}">'
        f'memory DB {"present" if status.memory_database_present else "absent"}</span> '
        f'<span class="badge {"positive" if status.transcript_database_present else "warning"}">'
        f'transcript DB {"present" if status.transcript_database_present else "absent"}</span>'
    )
    databases = (
        '<p class="panel-copy"><strong>Databases:</strong> '
        + database_badges
        + "</p>"
    )
    counts = (
        '<div class="metric-row">'
        f"<div><span>Pending approvals</span><strong>{status.pending}</strong></div>"
        f"<div><span>Approved</span><strong>{status.approved}</strong></div>"
        f"<div><span>Executed</span><strong>{status.executed}</strong></div>"
        f"<div><span>Denied</span><strong>{status.denied}</strong></div>"
        f"<div><span>Expired</span><strong>{status.expired}</strong></div>"
        f"<div><span>Remembered permissions</span><strong>{status.permissions}</strong></div>"
        f"<div><span>Allowlisted actions</span><strong>{status.allowlisted}</strong></div>"
        "<div><span>Memory entries</span><strong>"
        + _e(
            str(status.memory_count)
            if status.memory_count is not None
            else "n/a"
        )
        + "</strong></div>"
        "<div><span>Transcript entries</span><strong>"
        + _e(
            str(status.transcript_count)
            if status.transcript_count is not None
            else "n/a"
        )
        + "</strong></div>"
        "</div>"
    )
    return _panel(
        "Companion",
        flags + databases + counts,
        subtitle,
    )


def _companion_approvals_panel(status: CompanionStatus | None) -> str:
    if status is None or not status.enabled:
        return ""
    subtitle = (
        "One-off approve or deny, optionally remembering low/medium "
        "permissions. Local unencrypted storage; pending requests load "
        "only when requested and are never part of the page or JSON."
    )
    body = (
        '<div class="approval-actions" data-approvals>'
        '<div class="approval-browse">'
        '<div class="approval-browse-head">'
        '<button class="approval-secondary" type="button" '
        'data-approval-list>Show pending approvals</button>'
        f'<span class="memory-hint">Soonest-expiring first, up to '
        f"{APPROVAL_LIST_LIMIT}. Decisions never execute actions; "
        "low/medium decisions can be remembered here and revoked in "
        "Companion permissions.</span>"
        "</div>"
        '<p class="qa-status" role="status" aria-live="polite" '
        "data-approval-status>"
        "Pending approval content is fetched only when you request it.</p>"
        '<div class="approval-entries" data-approval-entries hidden>'
        "</div>"
        "</div>"
        "</div>"
    )
    return _panel(
        "Companion approvals",
        body,
        subtitle,
        panel_id="companion-approvals",
    )


def _companion_permissions_panel(status: CompanionStatus | None) -> str:
    if status is None or not status.enabled:
        return ""
    subtitle = (
        "Allowlist is read-only; remembered permissions can be revoked "
        "and are saved from low/medium approval decisions. Local "
        "unencrypted storage; details load only when requested and are "
        "never part of the page or JSON."
    )
    body = (
        '<div class="permission-actions" data-permissions>'
        '<div class="permission-browse">'
        '<div class="permission-browse-head">'
        '<button class="permission-secondary" type="button" '
        'data-permission-list>Show permissions</button>'
        '<span class="memory-hint">Allowlist comes from config; newest '
        f"{PERMISSION_LIST_LIMIT} remembered permissions shown. Revoke "
        "removes one remembered permission; remembering happens in "
        "Companion approvals.</span>"
        "</div>"
        '<p class="qa-status" role="status" aria-live="polite" '
        "data-permission-status>"
        "Permission details are fetched only when you request it.</p>"
        '<div class="permission-entries" data-permission-entries hidden>'
        "</div>"
        "</div>"
        "</div>"
    )
    return _panel(
        "Companion permissions",
        body,
        subtitle,
        panel_id="companion-permissions",
    )


def _companion_memory_panel(status: CompanionStatus | None) -> str:
    if status is None or not status.memory:
        return ""
    subtitle = (
        "Explicit add/delete only. Local unencrypted storage; content loads "
        "only when requested and is never part of the page or JSON."
    )
    kind_options = "".join(
        f'<option value="{_e(kind)}">{_e(kind)}</option>'
        for kind in MEMORY_KINDS
    )
    tags_maxlength = MAX_TAGS * (MAX_TAG_CHARS + 2)
    body = (
        '<div class="memory-actions" data-memory>'
        '<div class="memory-add">'
        '<label class="qa-label" for="companion-memory-content">'
        "Add an explicit fact or preference</label>"
        '<textarea id="companion-memory-content" class="qa-input" '
        f'data-memory-content data-memory-max-content="{MAX_CONTENT_CHARS}" '
        f'rows="3" maxlength="{MAX_CONTENT_CHARS}" '
        'placeholder="Lives in Lisbon"></textarea>'
        '<div class="memory-fields">'
        '<div class="memory-field">'
        '<label class="qa-label" for="companion-memory-kind">Kind</label>'
        '<select id="companion-memory-kind" class="memory-select" '
        "data-memory-kind>"
        f"{kind_options}"
        "</select>"
        "</div>"
        '<div class="memory-field memory-field-wide">'
        '<label class="qa-label" for="companion-memory-tags">'
        "Tags (comma-separated, optional)</label>"
        '<input id="companion-memory-tags" class="memory-input" '
        f'data-memory-tags data-memory-max-tags="{MAX_TAGS}" '
        f'data-memory-max-tag-chars="{MAX_TAG_CHARS}" '
        f'type="text" maxlength="{tags_maxlength}" '
        'placeholder="home, drinks">'
        "</div>"
        "</div>"
        '<div class="qa-actions">'
        '<button class="qa-submit" type="button" data-memory-add>'
        "Add memory</button>"
        '<span class="qa-count" data-memory-count aria-hidden="true">'
        f"0 / {MAX_CONTENT_CHARS}</span>"
        "</div>"
        "</div>"
        '<div class="memory-browse">'
        '<div class="memory-browse-head">'
        '<button class="memory-secondary" type="button" data-memory-list>'
        "Show saved memories</button>"
        f'<span class="memory-hint">Newest {MEMORY_LIST_LIMIT} only; '
        "clear-all stays CLI-only.</span>"
        "</div>"
        '<p class="qa-status" role="status" aria-live="polite" '
        "data-memory-status>"
        "Memory content is fetched only when you request it.</p>"
        '<div class="memory-entries" data-memory-entries hidden></div>'
        "</div>"
        "</div>"
    )
    return _panel(
        "Companion memory",
        body,
        subtitle,
        panel_id="companion-memory",
    )


def _companion_transcript_panel(status: CompanionStatus | None) -> str:
    if status is None or not status.transcripts:
        return ""
    subtitle = (
        "Read, search, and delete only. Local unencrypted storage; content "
        "loads only when requested and is never part of the page or JSON."
    )
    body = (
        '<div class="transcript-actions" data-transcripts>'
        '<div class="transcript-search">'
        '<label class="qa-label" for="companion-transcript-query">'
        "Search saved transcripts</label>"
        '<div class="transcript-search-row">'
        '<input id="companion-transcript-query" class="qa-input '
        'transcript-input" data-transcript-query '
        f'data-transcript-max-query="{MAX_QUERY_CHARS}" '
        f'data-transcript-max-tokens="{MAX_QUERY_TOKENS}" '
        f'type="search" maxlength="{MAX_QUERY_CHARS}" '
        'placeholder="gold bias">'
        '<button class="qa-submit" type="button" data-transcript-search>'
        "Search transcripts</button>"
        "</div>"
        "</div>"
        '<div class="transcript-browse">'
        '<div class="transcript-browse-head">'
        '<button class="transcript-secondary" type="button" '
        'data-transcript-list>Show newest transcripts</button>'
        f'<span class="memory-hint">Newest {TRANSCRIPT_LIST_LIMIT} only; '
        f"search returns up to {TRANSCRIPT_SEARCH_LIMIT}. Clear-all stays "
        "CLI-only.</span>"
        "</div>"
        '<p class="qa-status" role="status" aria-live="polite" '
        "data-transcript-status>"
        "Transcript content is fetched only when you request it.</p>"
        '<div class="transcript-entries" data-transcript-entries hidden>'
        "</div>"
        "</div>"
        "</div>"
    )
    return _panel(
        "Companion transcripts",
        body,
        subtitle,
        panel_id="companion-transcripts",
    )


def _diagnostics_panel(report: DecisionDiagnosticsReport | None) -> str:
    subtitle = (
        "Read-only blocker analysis over saved snapshots; not a decision input."
    )
    if report is None:
        return _panel(
            "Decision diagnostics",
            '<p class="empty">Diagnostics unavailable; see warnings.</p>',
            subtitle,
        )
    if not report.snapshots:
        return _panel(
            "Decision diagnostics",
            '<p class="empty">No saved snapshots to diagnose.</p>',
            subtitle,
        )
    summary = (
        '<div class="metric-row">'
        f"<div><span>Snapshots</span><strong>{len(report.snapshots)}</strong></div>"
        f"<div><span>Biases</span><strong>{_e(_diagnostic_counts(report.biases, _BIAS_LABELS))}</strong></div>"
        f"<div><span>Confidence</span><strong>{_e(_diagnostic_counts(report.confidence))}</strong></div>"
        f"<div><span>Warnings</span><strong>{len(report.warnings)}</strong></div>"
        "</div>"
    )
    blockers = (
        '<h3 class="subhead">Primary blockers</h3>'
        '<ul class="watch-list">'
        + "".join(
            f"<li>{_e(BLOCK_LABELS.get(block, block))}: {count}</li>"
            for block, count in report.blocks
        )
        + "</ul>"
    )
    body = (
        summary
        + blockers
        + '<h3 class="subhead">Blockers by bias</h3>'
        + _diagnostic_bias_table(report.snapshots)
        + '<h3 class="subhead">Decision gates</h3>'
        + _diagnostic_gate_table(report.gates)
        + '<h3 class="subhead">Recent diagnostics</h3>'
        + _diagnostic_recent_table(report.snapshots[:_DIAGNOSTIC_ROW_LIMIT])
    )
    if report.warnings:
        body += (
            '<h3 class="subhead">Warnings</h3>'
            '<ul class="warning-list">'
            + "".join(f"<li>{_e(item)}</li>" for item in report.warnings)
            + "</ul>"
        )
    return _panel("Decision diagnostics", body, subtitle)


def _diagnostic_counts(
    counts: tuple[tuple[str, int], ...],
    labels: dict[str, str] | None = None,
) -> str:
    if not counts:
        return "none"
    return ", ".join(
        f"{labels.get(key, key) if labels else key} {value}"
        for key, value in counts
    )


def _diagnostic_bias_table(
    rows: tuple[DecisionDiagnostic, ...],
) -> str:
    grouped: dict[str, Counter[str]] = {}
    for row in rows:
        grouped.setdefault(row.bias, Counter())[row.primary_block] += 1
    order = list(_BIAS_LABELS)
    order.extend(key for key in grouped if key not in _BIAS_LABELS)
    table_rows = ""
    for bias in order:
        if bias not in grouped:
            continue
        blocks = grouped[bias]
        total = sum(blocks.values())
        table_rows += (
            '<tr><td><span class="badge '
            + _BIAS_CLASSES.get(bias, "neutral")
            + '">'
            + _e(_BIAS_LABELS.get(bias, bias))
            + '</span></td><td class="num">'
            + _e(str(total))
            + '</td><td class="wrap">'
            + _e(_diagnostic_counts(tuple(blocks.most_common()), BLOCK_LABELS))
            + "</td></tr>"
        )
    return _table(
        '<table class="data-table"><thead><tr>'
        "<th>Bias</th><th>Snapshots</th><th>Primary blockers</th>"
        f"</tr></thead><tbody>{table_rows}</tbody></table>",
        "Blockers by bias",
    )


def _diagnostic_gate_table(gates: tuple[GateStat, ...]) -> str:
    rows = "".join(
        "<tr><td>"
        + _e(GATE_LABELS.get(gate.gate, gate.gate))
        + '</td><td class="num">'
        + _e(str(gate.passed))
        + '</td><td class="num">'
        + _e(str(gate.total))
        + '</td><td class="num">'
        + _e(_rate(gate.pass_rate))
        + "</td></tr>"
        for gate in gates
    )
    return _table(
        '<table class="data-table"><thead><tr>'
        "<th>Gate</th><th>Passed</th><th>Total</th><th>Pass rate</th>"
        f"</tr></thead><tbody>{rows}</tbody></table>",
        "Decision gates",
    )


def _diagnostic_recent_table(
    rows: tuple[DecisionDiagnostic, ...],
) -> str:
    table_rows = "".join(
        "<tr><td>#"
        + _e(str(row.snapshot_id if row.snapshot_id is not None else "-"))
        + "</td><td>"
        + _e(_fmt_time(row.generated_at))
        + '</td><td><span class="badge '
        + _BIAS_CLASSES.get(row.bias, "neutral")
        + '">'
        + _e(_BIAS_LABELS.get(row.bias, row.bias))
        + "</span></td><td>"
        + _e(row.confidence)
        + "</td><td>"
        + _e(BLOCK_LABELS.get(row.primary_block, row.primary_block))
        + '</td><td class="wrap">'
        + _e(row.reason)
        + "</td></tr>"
        for row in rows
    )
    return _table(
        '<table class="data-table"><thead><tr>'
        "<th>Snap</th><th>Time</th><th>Bias</th><th>Conf.</th>"
        "<th>Primary blocker</th><th>Reason</th>"
        f"</tr></thead><tbody>{table_rows}</tbody></table>",
        "Recent diagnostics",
    )


def _alerts_panel(data: DashboardData) -> str:
    alerts = data.alerts
    summary = (
        '<div class="metric-row">'
        f'<div><span>Pending</span><strong>{alerts.pending_count}</strong></div>'
        f'<div><span>Conditions</span><strong>{alerts.condition_count}</strong></div>'
        f"<div><span>Last sent</span><strong>{_fmt_time(alerts.last_sent_at)}"
        "</strong></div>"
        f"<div><span>Telegram</span><strong>"
        f"{'configured' if alerts.telegram_enabled else 'off'}</strong></div>"
        "</div>"
    )
    if not alerts.conditions:
        body = summary + '<p class="empty">No alert conditions recorded.</p>'
    else:
        rows = "".join(
            "<tr><td>"
            + f'<span class="badge {_PRIORITY_CLASSES.get(condition.last_priority, "muted")}">'
            + _e(condition.last_priority)
            + "</span></td><td>"
            + _e(condition.severity)
            + "</td><td>"
            + _e(_fmt_time(condition.last_seen_at.isoformat()))
            + "</td><td>"
            + _e(_fmt_time(_optional_iso(condition.last_sent_at)))
            + "</td><td class=\"num\">"
            + _e(str(condition.suppressed_count))
            + "</td><td>#"
            + _e(str(condition.record_id or "-"))
            + "</td></tr>"
            for condition in alerts.conditions
        )
        table = _table(
            '<table class="data-table">'
            "<thead><tr><th>Priority</th><th>Severity</th><th>Last seen</th>"
            "<th>Last sent</th><th>Suppressed</th><th>Snap</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>",
            "Alert conditions",
        )
        body = summary + table
    return _panel(
        "Alerts",
        body,
        "Local-first delivery; notifications never change the decision.",
    )


def _health_panel(data: DashboardData) -> str:
    task_rows = "".join(
        "<tr><td>"
        + _e(task.name)
        + "</td><td><span class=\"badge "
        + ("positive" if task.ok else "negative")
        + '">'
        + _e("ok" if task.ok else (task.error or "failed"))
        + "</span></td><td>"
        + _e(_fmt_time(task.last_run_at))
        + "</td><td>"
        + _e(_fmt_time(task.next_run_at))
        + "</td><td class=\"num\">"
        + _e(str(task.missed_runs if task.missed_runs is not None else "-"))
        + "</td></tr>"
        for task in data.tasks
    )
    task_table = _table(
        '<table class="data-table">'
        "<thead><tr><th>Task</th><th>State</th><th>Last run</th>"
        "<th>Next run</th><th>Missed</th></tr></thead>"
        f"<tbody>{task_rows or _empty_row(5)}</tbody></table>",
        "Scheduled task health",
    )
    state = data.monitor_state
    health = data.monitor_health
    health_status = health.status if health is not None else "unknown"
    health_class = {
        "ok": "positive",
        "stale": "negative",
        "erroring": "negative",
        "unknown": "warning",
    }.get(health_status, "neutral")
    health_age = (
        f"{health.age_hours:.1f}h"
        if health is not None and health.age_hours is not None
        else "unknown"
    )
    health_reason = health.reason if health is not None else "unavailable"
    health_errors = (
        health.consecutive_errors if health is not None else 0
    )
    health_last_error = (
        health.last_error
        if health is not None and health.last_error
        else "none"
    )
    health_block = (
        '<div class="metric-row">'
        f'<div><span>Monitor</span><strong><span class="badge '
        f'{health_class}">{_e(health_status)}</span> '
        f"{_e(health_reason)}</strong></div>"
        f"<div><span>Age</span><strong>{_e(health_age)}</strong></div>"
        f"<div><span>Consecutive errors</span><strong>"
        f"{health_errors}</strong></div>"
        f"<div><span>Last error</span><strong>"
        f"{_e(health_last_error)}</strong></div>"
        "</div>"
    )
    monitor = (
        health_block
        + '<div class="metric-row">'
        f"<div><span>Last success</span><strong>"
        f"{_fmt_time(_optional_iso(state.last_success_at))}</strong></div>"
        f"<div><span>Last attempt</span><strong>"
        f"{_fmt_time(_optional_iso(state.last_attempt_at))}</strong></div>"
        f"<div><span>Runs today</span><strong>{state.runs_today}</strong></div>"
        f"<div><span>Last error</span><strong>"
        f"{_e(state.last_error or 'none')}</strong></div>"
        "</div>"
    )
    activity = "".join(
        '<li><time>'
        + _e(_fmt_time(entry.at))
        + "</time><span>"
        + _e(entry.command)
        + "</span></li>"
        for entry in data.activity
    )
    activity_block = (
        '<h3 class="subhead">Launcher activity</h3>'
        f'<ul class="activity-list">{activity}</ul>'
        if activity
        else '<p class="empty">No launcher activity found.</p>'
    )
    return _panel(
        "Health",
        monitor + task_table + activity_block,
        "Task Scheduler and launcher log are read-only probes.",
    )


def _panel(
    title: str,
    body: str,
    sub: str | None = None,
    *,
    actions: str = "",
    panel_id: str | None = None,
) -> str:
    subtitle = f'<p class="panel-sub">{_e(sub)}</p>' if sub else ""
    tools = (
        f'<div class="panel-tools">{subtitle}{actions}</div>'
        if subtitle or actions
        else ""
    )
    id_attr = f' id="{_e(panel_id)}"' if panel_id else ""
    return (
        f'<section class="panel"{id_attr}>'
        f'<header class="panel-head"><h2>{_e(title)}</h2>{tools}</header>'
        f'<div class="panel-body">{body}</div>'
        "</section>"
    )


def _row(label: str, value: str, detail: str) -> str:
    detail_html = (
        f"<small>{_e(detail)}</small>" if detail else ""
    )
    return (
        '<div class="data-row"><span>'
        + _e(label)
        + "</span><strong>"
        + _e(value)
        + detail_html
        + "</strong></div>"
    )


def _obj(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _macro_map(value: object) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        return {}
    return {
        str(item.get("key")): item
        for item in value
        if isinstance(item, dict) and item.get("key")
    }


def _table(table: str, label: str) -> str:
    return (
        '<div class="table-wrap" tabindex="0" role="region" '
        f'aria-label="{_e(label)}">'
        '<p class="table-hint">Scroll sideways for all columns.</p>'
        f"{table}</div>"
    )


def _empty_row(columns: int) -> str:
    return (
        f'<tr><td colspan="{columns}" class="empty">'
        "No data available.</td></tr>"
    )


def _hit_text(stats: OutcomeStats) -> str:
    if stats.hit_rate is None:
        return "no directional calls"
    return (
        f"hit {stats.directional_hits}/{stats.directional_samples} "
        f"({stats.hit_rate * 100.0:.1f}%)"
    )


def _verdict(outcome: SnapshotOutcome) -> str:
    if outcome.status != "complete":
        return outcome.error or "not available yet"
    if outcome.directional_correct is True:
        return "hit"
    if outcome.directional_correct is False:
        return "miss"
    return "no directional call"


def _severity_class(value: str) -> str:
    return {"high": "negative", "medium": "warning", "low": "neutral"}.get(
        value, "muted"
    )


def _move_class(value: object) -> str:
    if isinstance(value, (int, float)):
        if value > 0:
            return "positive"
        if value < 0:
            return "negative"
    return "neutral"


def _fmt_time(value: object) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return "n/a"
        if "T" not in text and " " not in text:
            return text
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def _num(value: object, digits: int = 2) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:,.{digits}f}"
    return "n/a"


def _pct(value: object, digits: int = 2) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:+.{digits}f}%"
    return "n/a"


def _bps(value: object) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:+.1f} bps"
    return "n/a"


def _short(value: object, limit: int = 72) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "..."


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _optional_iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


__all__ = ["render_dashboard"]
