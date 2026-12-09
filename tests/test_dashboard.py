from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext.alerts import Alert, AlertStateStore
from jarvis_ext.history import (
    SnapshotHistoryRecord,
    SnapshotOutcome,
    SnapshotStore,
)
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import CONFIG_PATH, load_dashboard
from jarvis_ext.ui.health import read_activity
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.server import DashboardServer

NOW = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "decision_reason": "Trend and momentum agree; event risk is low.",
        "technical": {
            "close": 2500.0,
            "change_pct": 0.5,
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
                    "published_at": "2026-12-09T07:00:00+00:00",
                }
            ]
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
        "rules_version": "gold_snapshot_v5",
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
        "payload_sha256": "hash",
        "payload_json": json.dumps(payload or _payload()),
    }
    values.update(overrides)
    return SnapshotHistoryRecord(**values)


def _seed(tmp_path: Path):
    history = SnapshotStore(tmp_path / "history.sqlite3")
    history.save(_record(payload_sha256="first"))
    history.save(
        _record(
            generated_at="2026-12-09T07:45:00+00:00",
            payload_sha256="second",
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
    )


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
    assert data.warnings == ()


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
    assert 'class="price-chart"' in text
    assert 'href="?window=12#price-path"' in text
    assert 'href="?window=all#price-path"' in text
    assert "2 of 2 saved snapshots" in text


def test_render_dashboard_marks_active_window(tmp_path: Path) -> None:
    text = render_dashboard(_dashboard(tmp_path), snapshot_window=12)

    assert (
        'class="segment is-active" href="?window=12#price-path"'
        in text
    )
    assert 'href="?window=24#price-path" aria-current="page"' not in text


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
        with pytest.raises(urllib.error.HTTPError) as found:
            urllib.request.urlopen(server.url + "missing", timeout=5)
        assert found.value.code == 404
    finally:
        server.close()

    assert "<html" in html


@pytest.mark.parametrize("host", ["0.0.0.0", "::1", "example.com"])
def test_server_rejects_non_loopback_hosts(host: str) -> None:
    with pytest.raises(ValueError):
        DashboardServer(host=host)
