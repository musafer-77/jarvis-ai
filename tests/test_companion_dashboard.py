from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from jarvis_ext.alerts import AlertStateStore
from jarvis_ext.companion import (
    ActionRequest,
    CompanionConfig,
    CompanionError,
    CompanionMemoryService,
    CompanionService,
    CompanionTranscriptService,
)
from jarvis_ext.history import SnapshotStore
from jarvis_ext.monitor import MonitorStateStore
from jarvis_ext.ui.data import load_dashboard
from jarvis_ext.ui.render import render_dashboard
from jarvis_ext.ui.types import DashboardData

NOW = datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)


def _load(
    tmp_path: Path,
    config_path: Path,
    *,
    companion_loader=None,
) -> DashboardData:
    return load_dashboard(
        config_path=config_path,
        history_store=SnapshotStore(tmp_path / "history.sqlite3"),
        alert_store=AlertStateStore(tmp_path / "alerts.sqlite3"),
        monitor_state_store=MonitorStateStore(
            tmp_path / "monitor.sqlite3"
        ),
        now=lambda: NOW,
        task_loader=lambda: (),
        activity_loader=lambda: (),
        explanation_loader=lambda: None,
        cot_loader=lambda: None,
        cb_reserves_loader=lambda: None,
        cross_currency_loader=lambda: (),
        drivers_loader=lambda: (),
        forecast_scorecard_loader=lambda: None,
        companion_loader=companion_loader,
    )


def test_dashboard_companion_default_disabled_creates_no_databases(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text("[companion]\nenabled = false\n", encoding="utf-8")
    companion_db = tmp_path / "test-companion.sqlite3"
    memory_db = tmp_path / "test-companion-memory.sqlite3"
    transcript_db = tmp_path / "test-companion-transcripts.sqlite3"

    data = _load(tmp_path, config_path)
    text = render_dashboard(data)
    capsys.readouterr()

    assert data.companion is not None
    assert data.companion.enabled is False
    assert data.companion.database_present is False
    assert data.companion.memory_database_present is False
    assert data.companion.memory_count is None
    assert data.companion.transcripts is False
    assert data.companion.transcript_database_present is False
    assert data.companion.transcript_count is None
    assert "Companion" in text
    assert "Memory entries" in text
    assert "Transcript entries" in text
    assert "n/a" in text
    assert "approval DB absent" in text
    assert "memory DB absent" in text
    assert "transcript DB absent" in text
    payload = data.to_dict()["companion"]
    assert payload["enabled"] is False
    assert payload["memory_count"] is None
    assert payload["transcripts"] is False
    assert payload["transcript_count"] is None
    assert not companion_db.exists()
    assert not memory_db.exists()
    assert not transcript_db.exists()


def test_dashboard_companion_shows_only_counts_and_no_content(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "voice = true\n"
        "stt = true\n"
        "memory = true\n"
        "memory_context = true\n"
        "[companion.allowlist]\n"
        "draft_message = 'low'\n",
        encoding="utf-8",
    )
    config = CompanionConfig(
        enabled=True,
        voice=True,
        stt=True,
        memory=True,
        memory_context=True,
        allowlist=(("draft_message", "low"),),
    )
    approvals = CompanionService(config, now=lambda: NOW)
    pending = approvals.submit(
        ActionRequest(
            action_type="draft_message",
            permission_key="draft_message:digest",
            summary="PRIVATE-APPROVAL-SUMMARY",
            payload={"channel": "local"},
        )
    ).action
    assert pending is not None
    decisions = approvals.submit(
        ActionRequest(
            action_type="draft_message",
            permission_key="draft_message:weekly",
            summary="SECOND-APPROVAL-SUMMARY",
            payload={"channel": "local"},
        )
    ).action
    assert decisions is not None
    approvals.approve(decisions.id)
    memories = CompanionMemoryService(config, now=lambda: NOW)
    memories.add("PRIVATE-MEMORY-CONTENT", tags=("private",))
    memories.add("Likes green tea", kind="preference")

    data = _load(tmp_path, config_path)
    text = render_dashboard(data)
    payload = data.to_dict()["companion"]

    assert data.companion is not None
    assert data.companion.enabled is True
    assert data.companion.memory_count == 2
    assert data.companion.database_present is True
    assert data.companion.memory_database_present is True
    assert payload["pending"] == 1
    assert payload["approved"] == 1
    assert payload["memory_count"] == 2
    assert payload["allowlisted"] == 1
    assert "PRIVATE-MEMORY-CONTENT" not in text
    assert "PRIVATE-APPROVAL-SUMMARY" not in text
    assert "SECOND-APPROVAL-SUMMARY" not in text
    assert "PRIVATE-MEMORY-CONTENT" not in str(payload)
    assert "PRIVATE-APPROVAL-SUMMARY" not in str(payload)
    assert "Pending approvals" in text
    assert "approval DB present" in text
    assert "memory DB present" in text
    assert "approval DB absent" not in text
    assert "memory DB absent" not in text
    assert "<form" not in text
    assert "method=\"post\"" not in text


def test_dashboard_companion_degrades_when_loader_fails(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text("[companion]\nenabled = false\n", encoding="utf-8")

    def broken():
        raise CompanionError("Authorization: Bearer abcdefghijklmnop")

    data = _load(tmp_path, config_path, companion_loader=broken)
    text = render_dashboard(data)

    assert data.companion is None
    assert any("Companion status is unavailable" in item for item in data.warnings)
    assert "abcdefghijklmnop" not in " ".join(data.warnings)
    assert "Companion status is unavailable; see warnings." in text
    assert data.to_dict()["companion"] is None

    def unexpected():
        raise RuntimeError("Authorization: Bearer abcdefghijklmnop")

    unexpected_data = _load(tmp_path, config_path, companion_loader=unexpected)
    unexpected_text = render_dashboard(unexpected_data)
    assert unexpected_data.companion is None
    assert any(
        "Companion status is unavailable" in item
        for item in unexpected_data.warnings
    )
    assert "abcdefghijklmnop" not in " ".join(unexpected_data.warnings)
    assert "Companion status is unavailable; see warnings." in unexpected_text


def test_dashboard_companion_memory_disabled_reports_absent_count(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\nenabled = true\nmemory = false\n",
        encoding="utf-8",
    )
    data = _load(tmp_path, config_path)

    assert data.companion is not None
    assert data.companion.memory is False
    assert data.companion.memory_count is None
    assert data.companion.memory_database_present is False


def test_dashboard_companion_shows_transcript_count_without_content(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\nenabled = true\ntranscripts = true\n",
        encoding="utf-8",
    )
    config = CompanionConfig(enabled=True, transcripts=True)
    service = CompanionTranscriptService(config, now=lambda: NOW)
    service.record(
        "PRIVATE-TRANSCRIPT-USER",
        "PRIVATE-TRANSCRIPT-ANSWER",
        agent="technical",
        route="explicit",
    )

    data = _load(tmp_path, config_path)
    text = render_dashboard(data)
    payload = data.to_dict()["companion"]

    assert data.companion is not None
    assert data.companion.transcripts is True
    assert data.companion.transcript_database_present is True
    assert data.companion.transcript_count == 1
    assert payload["transcripts"] is True
    assert payload["transcript_database_present"] is True
    assert payload["transcript_count"] == 1
    assert "PRIVATE-TRANSCRIPT-USER" not in text
    assert "PRIVATE-TRANSCRIPT-ANSWER" not in text
    assert "PRIVATE-TRANSCRIPT-USER" not in str(payload)
    assert "PRIVATE-TRANSCRIPT-ANSWER" not in str(payload)
    assert "transcript DB present" in text
    assert "transcript DB absent" not in text
    assert "<form" not in text

    config_path.write_text(
        "[companion]\nenabled = true\ntranscripts = false\n",
        encoding="utf-8",
    )
    disabled = _load(tmp_path, config_path)
    disabled_text = render_dashboard(disabled)
    disabled_payload = disabled.to_dict()["companion"]
    assert disabled.companion is not None
    assert disabled.companion.transcripts is False
    assert disabled.companion.transcript_database_present is True
    assert disabled.companion.transcript_count is None
    assert disabled_payload["transcript_database_present"] is True
    assert disabled_payload["transcript_count"] is None
    assert "transcript DB present" in disabled_text
    assert (
        "<span>Transcript entries</span><strong>n/a</strong>"
        in disabled_text
    )
