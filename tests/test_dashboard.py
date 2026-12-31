from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext.alerts import Alert, AlertStateStore
from jarvis_ext.cot import build_cot_context
from jarvis_ext.data.cot import COT_GOLD_CODE, CotReport, CotResult
from jarvis_ext.evidence import EvidenceSource
from jarvis_ext.explanations import ExplanationRecord
from jarvis_ext.history import (
    SnapshotHistoryRecord,
    SnapshotOutcome,
    SnapshotStore,
    compare_snapshots,
)
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import (
    CONFIG_PATH,
    load_dashboard,
    load_snapshot_comparison,
)
from jarvis_ext.ui.health import read_activity
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer

NOW = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)
_SHA_FIRST = "a" * 64
_SHA_SECOND = "b" * 64


@pytest.fixture(autouse=True)
def _isolate_cot_cache(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(
        "JARVIS_COT_CACHE_PATH", str(tmp_path / "missing-cot.json")
    )
    monkeypatch.setenv(
        "JARVIS_INTEL_CACHE_DIR", str(tmp_path / "intel-cache")
    )


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "symbol": "XAU/USD",
        "interval": "1day",
        "generated_at": "2026-12-09T07:30:00+00:00",
        "bias": "buy_bias",
        "confidence": "high",
        "confidence_reasons": ["Trend and momentum agree."],
        "decision_reason": "Trend and momentum agree; event risk is low.",
        "contradictions": [],
        "missing": [],
        "technical": {
            "close": 2500.0,
            "change_pct": 0.5,
            "regime": "trending_up",
            "as_of": "2026-12-09",
        },
        "macro": [
            {
                "key": "DXY",
                "price": 104.2,
                "percent_change": -0.2,
                "as_of": "2026-12-09T07:00:00+00:00",
            },
            {
                "key": "US10Y",
                "price": 4.1,
                "change_bps": -2.5,
                "as_of": "2026-12-09T07:00:00+00:00",
            },
        ],
        "event_risk": {
            "level": "low",
            "summary": "No high-impact USD events in the next 24 hours.",
            "events": [],
        },
        "evidence": [
            {
                "factor": "trend",
                "stance": "bullish",
                "detail": "Price is above the long moving average.",
            }
        ],
        "explanation": {
            "watch_next": ["Watch DXY for a reversal."],
        },
        "weekly_context": {
            "alignment": "confirms",
            "analysis": {"trend": "up", "momentum": "strong"},
        },
        "four_hour_context": {
            "alignment": "neutral",
            "analysis": {"trend": "sideways", "momentum": "flat"},
        },
        "news_context": {
            "items": [
                {
                    "title": "<script>alert(1)</script>",
                    "source": "Test",
                    "sources": ["Test", "Other Feed"],
                    "published_at": "2026-12-09T07:00:00+00:00",
                }
            ],
            "category_coverage": [
                {
                    "category": "gold",
                    "headline_count": 1,
                    "sources": ["Test", "Other Feed"],
                    "official_source": False,
                }
            ],
        },
        "quality": {"gold": {"usable": True}},
    }
    payload.update(overrides)
    return payload


def _record(
    *,
    record_id: int | None = None,
    generated_at: str = "2026-12-09T07:30:00+00:00",
    payload: dict[str, object] | None = None,
    **overrides: object,
) -> SnapshotHistoryRecord:
    values: dict[str, object] = {
        "id": record_id,
        "recorded_at": generated_at,
        "generated_at": generated_at,
        "rules_version": "gold_snapshot_v6",
        "symbol": "XAU/USD",
        "interval": "1day",
        "bias": "buy_bias",
        "confidence": "high",
        "regime": "trending_up",
        "close": 2500.0,
        "change_pct": 0.5,
        "event_risk_level": "low",
        "event_blackout": False,
        "missing_count": 0,
        "warning_count": 0,
        "surprise_events": 1,
        "reaction_events": 1,
        "payload_sha256": _SHA_FIRST,
        "payload_json": json.dumps(payload or _payload()),
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


def _seed(tmp_path: Path):
    history = SnapshotStore(tmp_path / "history.sqlite3")
    history.save(_record(payload_sha256=_SHA_FIRST))
    history.save(
        _record(
            generated_at="2026-12-09T07:45:00+00:00",
            payload_sha256=_SHA_SECOND,
            payload=_payload(decision_reason="Latest decision reason."),
        )
    )
    alert_store = AlertStateStore(tmp_path / "alerts.sqlite3")
    alert_store.record_sent(
        Alert(
            fingerprint="phase:trend",
            severity="high",
            title="Gold change",
            body="Bias changed.",
            record_id=2,
            generated_at="2026-12-09T07:45:00+00:00",
        ),
        "high",
        NOW,
    )
    monitor = MonitorStateStore(tmp_path / "monitor.sqlite3")
    monitor.record_success(NOW, "interval", 4)
    return history, alert_store, monitor


def _dashboard(tmp_path: Path):
    history, alert_store, monitor = _seed(tmp_path)
    return load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
    )


def _dashboard_from_history(
    tmp_path: Path,
    history: SnapshotStore,
):
    alert_store = AlertStateStore(tmp_path / "diagnostic-alerts.sqlite3")
    monitor = MonitorStateStore(tmp_path / "diagnostic-monitor.sqlite3")
    monitor.record_success(NOW, "interval", 4)
    return load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
    )


def _diagnostic_dashboard(
    tmp_path: Path,
    payloads: list[dict[str, object]],
):
    history = SnapshotStore(tmp_path / "diagnostic-history.sqlite3")
    for index, payload in enumerate(payloads, start=1):
        history.save(
            _record(
                generated_at=f"2026-12-09T07:{index:02d}:00+00:00",
                payload_sha256=f"{index:064d}",
                payload=payload,
            )
        )
    return _dashboard_from_history(tmp_path, history)


def _outcome(
    *,
    snapshot_id: int,
    confidence: str = "high",
    return_pct: float = 1.0,
    bias: str = "buy_bias",
) -> SnapshotOutcome:
    return SnapshotOutcome(
        id=None,
        snapshot_id=snapshot_id,
        payload_sha256=f"outcome-{snapshot_id}",
        symbol="XAU/USD",
        interval="1day",
        generated_at="2026-12-09T07:30:00+00:00",
        baseline_date="2026-12-01",
        horizon_days=1,
        status="complete",
        target_date="2026-12-02",
        baseline_close=2500.0,
        target_close=2500.0 + return_pct,
        return_pct=return_pct,
        bias=bias,
        confidence=confidence,
        regime="trending_up",
        event_risk_level="low",
        source="fake",
        error=None,
        computed_at="2026-12-09T08:00:00+00:00",
    )


def _explanation(**overrides: object) -> ExplanationRecord:
    values: dict[str, object] = {
        "version": 1,
        "snapshot_id": 2,
        "payload_sha256": _SHA_SECOND,
        "generated_at": "2026-12-09T07:45:00+00:00",
        "recorded_at": "2026-12-09T08:00:00+00:00",
        "model": "fake-model",
        "content": "Bias: BUY BIAS\nConfidence: HIGH",
        "bias": "buy_bias",
        "confidence": "high",
        "consensus": "mixed",
        "fallback": False,
        "error": False,
    }
    values.update(overrides)
    return ExplanationRecord(**values)  # type: ignore[arg-type]


def test_dashboard_exposes_synthesis_and_fresh_explanation(
    tmp_path: Path,
) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    cached = _explanation()
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: cached,
    )

    assert data.synthesis is not None
    assert data.synthesis.bias == "buy_bias"
    assert data.master_explanation == cached
    assert data.master_explanation_fresh is True

    text = render_dashboard(data)
    assert "Specialist panel" in text
    assert "Deterministic views; no averaging or voting." in text
    assert "Master explanation (cached)" in text
    assert "matches snapshot #2" in text
    assert "Bias: BUY BIAS" in text
    payload = data.to_dict()
    assert payload["synthesis"]["bias"] == "buy_bias"
    assert payload["master_explanation"]["fresh"] is True


def test_dashboard_labels_stale_cached_explanation(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    cached = _explanation(payload_sha256=_SHA_FIRST, snapshot_id=1)
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: cached,
    )

    assert data.master_explanation_fresh is False
    text = render_dashboard(data)
    assert "cached snapshot #1" in text
    assert "matches snapshot" not in text
    assert data.to_dict()["master_explanation"]["fresh"] is False


def test_dashboard_handles_missing_cached_explanation(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)

    text = render_dashboard(data)
    assert "No cached explanation. Run" in text
    assert "jarvis explain --save" in text
    assert data.to_dict()["master_explanation"] is None


def test_dashboard_handles_missing_cot_cache(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)

    text = render_dashboard(data)
    assert "No cached COT context" in text
    assert "jarvis cot --save" in text
    assert data.to_dict()["cot_context"] is None


def test_dashboard_warns_when_cot_cache_is_unreadable(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)

    def broken() -> None:
        from jarvis_ext.cot import CotCacheError

        raise CotCacheError("bad cache")

    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=broken,
    )

    assert any("COT context is unavailable" in item for item in data.warnings)


def test_dashboard_escapes_cached_model_text(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    cached = _explanation(content="Bias: <script>alert(1)</script>")
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: cached,
    )

    text = render_dashboard(data)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>alert(1)</script>" not in text


def test_dashboard_renders_news_sources_and_coverage(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)

    text = render_dashboard(data)

    assert "Test; Other Feed" in text
    assert "Coverage:" in text
    assert "gold: 2 src/1" in text
    assert "Source counts are not truth verification." in text


def test_dashboard_renders_outcome_analytics(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    history.save_outcomes(
        [
            _outcome(snapshot_id=1, confidence="high", return_pct=2.0),
            _outcome(snapshot_id=2, confidence="medium", return_pct=-1.0, bias="sell_bias"),
        ]
    )
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
    )

    text = render_dashboard(data)

    assert "Calibration" in text
    assert "Context patterns" in text
    assert "95% CI" in text
    assert "n&lt;10" in text
    assert "trending_up / buy_bias" in text
    analytics = data.to_dict()["outcomes"]["analytics"]
    assert analytics[0]["horizon_days"] == 1
    assert analytics[0]["calibration"][0]["confidence"] == "high"


def test_dashboard_exposes_and_renders_decision_diagnostics(
    tmp_path: Path,
) -> None:
    data = _diagnostic_dashboard(
        tmp_path,
        [
            _payload(
                bias="no_clear_direction",
                confidence="low",
                decision_reason="Technical evidence is weak or neutral; no "
                "directional setup is confirmed.",
            ),
            _payload(
                bias="buy_bias",
                confidence="high",
                decision_reason="Strong bullish trend with 2 independent "
                "technical confirmations.",
            ),
        ],
    )

    assert data.diagnostics is not None
    payload = data.to_dict()["diagnostics"]
    assert payload["blocks"] == {
        "directional": 1,
        "technical_neutral": 1,
    }
    assert payload["biases"] == {
        "buy_bias": 1,
        "no_clear_direction": 1,
    }
    gates = {gate["gate"]: gate for gate in payload["gates"]}
    assert gates["technical_directional"]["passed"] == 1
    assert gates["directional_call"]["passed"] == 1

    text = render_dashboard(data)
    assert "Decision diagnostics" in text
    assert "Read-only blocker analysis over saved snapshots" in text
    assert "Primary blockers" in text
    assert "technical neutral: 1" in text
    assert "Blockers by bias" in text
    assert "NO CLEAR DIRECTION" in text
    assert "Technical direction confirmed" in text
    assert "50.0%" in text


def test_dashboard_handles_empty_decision_diagnostics(tmp_path: Path) -> None:
    data = _diagnostic_dashboard(tmp_path, [])

    assert data.diagnostics is not None
    assert data.diagnostics.snapshots == ()
    assert data.to_dict()["diagnostics"]["snapshots"] == []
    text = render_dashboard(data)
    assert "Decision diagnostics" in text
    assert "No saved snapshots to diagnose." in text


def test_dashboard_renders_unavailable_diagnostics(tmp_path: Path) -> None:
    data = replace(_dashboard(tmp_path), diagnostics=None)

    text = render_dashboard(data)
    assert "Decision diagnostics" in text
    assert "Diagnostics unavailable; see warnings." in text
    assert "No saved snapshots to diagnose." not in text


def test_dashboard_handles_malformed_and_unknown_diagnostics(
    tmp_path: Path,
) -> None:
    history = SnapshotStore(tmp_path / "diagnostic-history.sqlite3")
    history.save(
        _record(
            generated_at="2026-12-09T07:01:00+00:00",
            payload_sha256="a" * 64,
            payload_json="not-json",
        )
    )
    history.save(
        _record(
            generated_at="2026-12-09T07:02:00+00:00",
            payload_sha256="b" * 64,
            payload=_payload(
                bias="wait",
                decision_reason="A brand new decision reason.",
            ),
        )
    )
    data = _dashboard_from_history(tmp_path, history)

    assert data.diagnostics is not None
    assert len(data.diagnostics.warnings) == 2
    assert data.diagnostics.unknown_reasons == (
        "A brand new decision reason.",
    )
    text = render_dashboard(data)
    assert "could not be parsed" in text
    assert "Unrecognized decision reasons" in text


def test_dashboard_escapes_diagnostic_reason(tmp_path: Path) -> None:
    data = _diagnostic_dashboard(
        tmp_path,
        [
            _payload(
                bias="wait",
                decision_reason="A brand new <script>alert(1)</script> reason.",
            )
        ],
    )

    text = render_dashboard(data)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>alert(1)</script>" not in text


def test_dashboard_exposes_evidence_and_historical_analogs(
    tmp_path: Path,
) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    history.save_outcomes(
        [
            _outcome(snapshot_id=1, return_pct=2.0),
            _outcome(snapshot_id=3, return_pct=-1.0),
        ]
    )
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
    )

    assert data.evidence_manifest is not None
    assert data.evidence_manifest.sources[0].id == "S1"
    assert data.analog_report is not None
    assert data.analog_report.sample_size == 2
    assert data.analog_report.sufficient is False

    text = render_dashboard(data)
    assert "Evidence sources" in text
    assert "[S1]" in text
    assert "Historical analogs" in text
    assert "+1d" in text
    payload = data.to_dict()
    assert payload["evidence"]["sources"][0]["id"] == "S1"
    assert payload["historical_analogs"]["sample_size"] == 2


def test_dashboard_exposes_cached_cot_context(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    report = CotReport(
        report_date=date(2026, 12, 1),
        contract_code=COT_GOLD_CODE,
        market="GOLD - COMMODITY EXCHANGE INC.",
        open_interest=349_733,
        noncommercial_long=205_002,
        noncommercial_short=53_764,
        noncommercial_spread=53_635,
        commercial_long=50_639,
        commercial_short=222_229,
        nonreportable_long=40_457,
        nonreportable_short=20_105,
    )
    context = build_cot_context(
        CotResult(
            reports=(report,),
            fetched_at="2026-12-11T03:00:00+00:00",
        ),
        as_of="2026-12-11T04:00:00+00:00",
    )
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: context,
    )

    assert data.cot_context == context
    text = render_dashboard(data)
    assert "CFTC positioning (COT)" in text
    assert "+151,238" in text
    assert "349,733" in text
    assert "Official free data" in text
    payload = data.to_dict()
    assert payload["cot_context"]["report_date"] == "2026-12-01"
    assert payload["cot_context"]["noncommercial_net"] == 151_238


def test_dashboard_labels_citation_audit(tmp_path: Path) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    source = EvidenceSource("S1", "trend", "Uptrend.", "evidence[0]", "bullish")
    cached = _explanation(
        version=2,
        sources=(source,),
        cited_source_ids=("S1",),
        citation_count=1,
    )
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: cached,
    )

    text = render_dashboard(data)
    assert "1 source(s) cited" in text
    assert "cached source(s)" in text
    assert "Cached explanation #2 sources" in text


def test_load_dashboard_assembles_local_state(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)

    assert data.latest is not None
    assert data.latest.id == 2
    assert data.history_count == 2
    assert len(data.records) == 2
    assert data.latest_payload is not None
    assert data.latest_payload["decision_reason"] == "Latest decision reason."
    assert data.alerts.condition_count == 1
    assert data.alerts.pending_count == 0
    assert data.alerts.conditions[0].severity == "high"
    assert data.alerts.conditions[0].record_id == 2
    assert data.monitor_state.runs_today == 1
    assert data.decision.session in ("open", "closed")
    assert data.monitor_health is not None
    assert data.monitor_health.status == "ok"
    assert data.to_dict()["monitor"]["health"]["status"] == "ok"
    assert data.warnings == ()


def test_dashboard_exposes_and_renders_stale_monitor_health(
    tmp_path: Path,
) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    monitor.record_success(NOW - timedelta(hours=7), "seed", 4)
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
    )

    assert data.monitor_health is not None
    assert data.monitor_health.status == "stale"
    assert data.monitor_health.alertable is True
    assert data.to_dict()["monitor"]["health"]["alertable"] is True
    text = render_dashboard(data)
    assert "Monitor" in text
    assert "stale" in text
    assert "last success 7.0h ago" in text


def test_load_dashboard_keeps_partial_data_when_tasks_fail(
    tmp_path: Path,
) -> None:
    history, alert_store, monitor = _seed(tmp_path)
    data = load_dashboard(
        config_path=CONFIG_PATH,
        history_store=history,
        alert_store=alert_store,
        monitor_state_store=monitor,
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
    )

    assert data.tasks == ()
    assert data.latest is not None


def test_alert_condition_listing_is_newest_first_and_validated(
    tmp_path: Path,
) -> None:
    store = AlertStateStore(tmp_path / "alerts.sqlite3")
    for index in range(3):
        store.record_sent(
            Alert(
                fingerprint=f"phase:{index}",
                severity="high",
                title=f"Gold change {index}",
                body="Bias changed.",
                record_id=index + 1,
                generated_at=f"2026-12-09T07:0{index}:00+00:00",
            ),
            "high",
            datetime(2026, 12, 9, 7, index, tzinfo=timezone.utc),
        )

    conditions = store.list_conditions(limit=2)

    assert len(conditions) == 2
    assert conditions[0].fingerprint == "phase:2"
    with pytest.raises(ValueError):
        store.list_conditions(limit=0)


def test_render_dashboard_is_escaped_and_uses_saved_state(
    tmp_path: Path,
) -> None:
    text = render_dashboard(_dashboard(tmp_path))

    assert "BUY BIAS" in text
    assert "2,500.00" in text
    assert "Latest decision reason." in text
    assert "Watch DXY for a reversal." in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>" not in text
    assert "Auto-refresh 60s" in text
    assert '<script src="/static/dashboard.js" defer></script>' in text
    assert 'class="price-chart"' in text
    assert 'class="price-canvas"' in text
    assert "data-chart-points=" in text
    assert "&quot;close&quot;:2500.0" in text
    assert 'href="?window=12#price-path"' in text
    assert 'href="?window=all#price-path"' in text
    assert 'href="?compare=1#changes"' in text
    assert 'href="?compare=2#changes"' in text
    assert "2 of 2 saved snapshots" in text


def test_render_dashboard_comparison_panel(tmp_path: Path) -> None:
    history = SnapshotStore(tmp_path / "comparison-history.sqlite3")
    first, _ = history.save(
        _record(payload_sha256=_SHA_FIRST, close=2500.0)
    )
    second, _ = history.save(
        _record(
            generated_at="2026-12-09T07:45:00+00:00",
            payload_sha256=_SHA_SECOND,
            close=2550.0,
            bias="sell_bias",
            payload=_payload(decision_reason="Latest decision reason."),
        )
    )
    data = _dashboard_from_history(tmp_path, history)

    text = render_dashboard(
        data,
        comparison=compare_snapshots(first, second),
    )

    assert "Compared with snapshot #1" in text
    assert "Latest #2 vs #1; deterministic diff only." in text
    assert "+50.00" in text
    assert "+2.00%" in text
    assert "Bias changed from buy_bias to sell_bias." in text
    assert "Changed since previous" not in text
    assert 'id="changes"' in text


def test_render_dashboard_comparison_error_falls_back(tmp_path: Path) -> None:
    text = render_dashboard(
        _dashboard(tmp_path),
        comparison_error="<script>alert(1)</script> not found",
    )

    assert "Comparison notice" in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt; not found" in text
    assert "<script>alert(1)</script>" not in text
    assert "Changed since previous" in text
    assert "Compared with snapshot" not in text


def test_load_snapshot_comparison_lookup_and_errors(tmp_path: Path) -> None:
    history = SnapshotStore(tmp_path / "history.sqlite3")
    first, _ = history.save(
        _record(payload_sha256=_SHA_FIRST, close=2500.0)
    )
    second, _ = history.save(
        _record(
            generated_at="2026-12-09T07:45:00+00:00",
            payload_sha256=_SHA_SECOND,
            close=2550.0,
            bias="sell_bias",
            payload=_payload(decision_reason="Latest decision reason."),
        )
    )

    comparison, error = load_snapshot_comparison(
        first.id,
        history_store=history,
    )

    assert error is None
    assert comparison is not None
    assert comparison.base.id == first.id
    assert comparison.current.id == second.id
    assert comparison.close_delta == pytest.approx(50.0)
    assert [change.field for change in comparison.changes] == ["bias"]

    comparison, error = load_snapshot_comparison(
        99,
        history_store=history,
    )

    assert comparison is None
    assert "Snapshot #99 was not found in saved history." == error

    comparison, error = load_snapshot_comparison(
        0,
        history_store=history,
    )

    assert comparison is None
    assert error == "Comparison snapshot id must be a positive integer."

    missing_path = tmp_path / "missing.sqlite3"
    comparison, error = load_snapshot_comparison(
        1,
        history_store=SnapshotStore(missing_path),
    )

    assert comparison is None
    assert error == "Snapshot #1 was not found in saved history."
    assert missing_path.exists() is False


def test_render_dashboard_marks_active_window(tmp_path: Path) -> None:
    text = render_dashboard(_dashboard(tmp_path), snapshot_window=12)

    assert (
        'class="segment is-active" href="?window=12#price-path"'
        in text
    )
    assert 'href="?window=24#price-path" aria-current="page"' not in text


def _hex_luminance(color: str) -> float:
    channels = [
        int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)
    ]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(first: str, second: str) -> float:
    high, low = sorted(
        (_hex_luminance(first), _hex_luminance(second)),
        reverse=True,
    )
    return (high + 0.05) / (low + 0.05)


def test_dashboard_css_keeps_responsive_layout_and_readable_helpers() -> None:
    root = Path(__file__).resolve().parents[1]
    styles = (
        root / "jarvis_ext" / "ui" / "static" / "dashboard.css"
    ).read_text(encoding="utf-8")
    tokens = dict(
        re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6});", styles)
    )

    for surface in ("bg", "panel", "panel-2", "gold-soft"):
        assert _contrast_ratio(tokens["faint"], tokens[surface]) >= 4.5
    assert (
        ".decision-meta div {\n  min-width: 0;\n"
        "  padding: 10px 12px;" in styles
    )
    assert "overflow-wrap: anywhere;" in styles
    assert "@media (max-width: 1120px)" in styles
    assert "@media (max-width: 370px)" in styles
    assert "@media (max-width: 760px), (pointer: coarse)" in styles
    assert "min-height: 34px;" in styles
    assert "height: 32px;" in styles


def test_read_activity_returns_latest_headers(tmp_path: Path) -> None:
    path = tmp_path / "scheduled-tasks.log"
    path.write_text(
        "noise\n"
        "--- 2026-12-09T07:00:00+05:30 monitor run ---\n"
        "tail\n"
        "--- 2026-12-09T07:15:00+05:30 monitor run ---\n",
        encoding="utf-8",
    )

    entries = read_activity(path, limit=1)

    assert len(entries) == 1
    assert entries[0].at == "2026-12-09T07:15:00+05:30"
    assert entries[0].command == "monitor run"


def _request(
    server: DashboardServer,
    method: str,
    path: str,
    headers: dict[str, str],
) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection(
        "127.0.0.1",
        server.port,
        timeout=5,
    )
    try:
        connection.putrequest(
            method,
            path,
            skip_host=True,
            skip_accept_encoding=True,
        )
        for name, value in headers.items():
            connection.putheader(name, value)
        connection.endheaders()
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_server_rejects_foreign_host_and_origin(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=lambda: data,
    ).start()
    port = server.port
    try:
        status, body = _request(
            server,
            "GET",
            "/api/dashboard.json",
            {"Host": "evil.example:8765"},
        )
        assert status == 403
        assert body == b"Forbidden.\n"

        status, _ = _request(
            server,
            "HEAD",
            "/",
            {"Host": "evil.example:8765"},
        )
        assert status == 403

        status, _ = _request(
            server,
            "GET",
            "/healthz",
            {
                "Host": f"127.0.0.1:{port}",
                "Origin": "http://evil.example:8765",
            },
        )
        assert status == 403

        status, _ = _request(
            server,
            "GET",
            "/api/dashboard.json",
            {
                "Host": f"127.0.0.1:{port}",
                "Origin": f"http://127.0.0.1:{port}",
            },
        )
        assert status == 200

        status, _ = _request(
            server,
            "GET",
            "/healthz",
            {"Host": f"localhost:{port}"},
        )
        assert status == 200
    finally:
        server.close()


def test_server_serves_dashboard_json_and_css(tmp_path: Path) -> None:
    data = _dashboard(tmp_path)
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=lambda: data,
    ).start()
    try:
        with urllib.request.urlopen(server.url, timeout=5) as response:
            html = response.read().decode("utf-8")
            assert response.status == 200
            assert "text/html" in response.headers["Content-Type"]
            assert response.headers["X-Frame-Options"] == "DENY"
        with urllib.request.urlopen(
            server.url + "?window=12", timeout=5
        ) as response:
            filtered = response.read().decode("utf-8")
            assert response.status == 200
            assert (
                'class="segment is-active" '
                'href="?window=12#price-path"' in filtered
            )
        with urllib.request.urlopen(
            server.url + "?window=bogus", timeout=5
        ) as response:
            assert response.status == 200
        with urllib.request.urlopen(
            server.url + "api/dashboard.json", timeout=5
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
            assert payload["history"]["latest"]["id"] == 2
        with urllib.request.urlopen(
            server.url + "static/dashboard.css", timeout=5
        ) as response:
            css = response.read().decode("utf-8")
            assert "--gold" in css
        with urllib.request.urlopen(
            server.url + "static/dashboard.js", timeout=5
        ) as response:
            script = response.read().decode("utf-8")
            assert "class PriceChart" in script
            assert "data-chart-points" in script
            assert "text/javascript" in response.headers["Content-Type"]
            assert "script-src 'self'" in response.headers[
                "Content-Security-Policy"
            ]
        with pytest.raises(urllib.error.HTTPError) as found:
            urllib.request.urlopen(server.url + "missing", timeout=5)
        assert found.value.code == 404
    finally:
        server.close()

    assert "<html" in html


def test_server_serves_snapshot_comparison_and_falls_back(
    monkeypatch, tmp_path: Path
) -> None:
    data = _dashboard(tmp_path)
    monkeypatch.setenv(
        "JARVIS_SNAPSHOT_DB",
        str(tmp_path / "history.sqlite3"),
    )
    server = DashboardServer(
        port=0,
        refresh_seconds=0,
        loader=lambda: data,
    ).start()
    try:
        with urllib.request.urlopen(
            server.url + "?window=12&compare=1",
            timeout=5,
        ) as response:
            compared = response.read().decode("utf-8")
            assert response.status == 200
        assert "Compared with snapshot #1" in compared
        assert "Latest #2 vs #1" in compared
        assert (
            'class="segment is-active" href="?window=12#price-path"'
            in compared
        )

        with urllib.request.urlopen(
            server.url + "?compare=99",
            timeout=5,
        ) as response:
            missing = response.read().decode("utf-8")
            assert response.status == 200
        assert "Snapshot #99 was not found in saved history." in missing
        assert "Changed since previous" in missing

        with urllib.request.urlopen(
            server.url + "?compare=bogus",
            timeout=5,
        ) as response:
            invalid = response.read().decode("utf-8")
            assert response.status == 200
        assert (
            "Comparison snapshot id must be a positive integer." in invalid
        )
        assert "Changed since previous" in invalid

        with urllib.request.urlopen(
            server.url + "?compare=9999999999999999999",
            timeout=5,
        ) as response:
            huge = response.read().decode("utf-8")
            assert response.status == 200
        assert (
            "Comparison snapshot id must be a positive integer." in huge
        )
    finally:
        server.close()


@pytest.mark.parametrize("host", ["0.0.0.0", "::1", "example.com"])
def test_server_rejects_non_loopback_hosts(host: str) -> None:
    with pytest.raises(ValueError):
        DashboardServer(host=host)
