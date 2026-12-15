from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_LAUNCHER = _ROOT / "scripts" / "run-jarvis-task.pyw"
_START_SERVER = _ROOT / "scripts" / "start-llama-server.ps1"


def test_start_server_ends_thinking_when_disabled() -> None:
    text = _START_SERVER.read_text(encoding="utf-8")

    assert "--reasoning-budget $reasoningBudget" in text
    assert '$reasoningBudget = if ($EnableThinking) { "-1" } else { "0" }' in text


def test_task_launcher_runs_cli_and_logs(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(tmp_path)

    result = subprocess.run(
        [sys.executable, str(_LAUNCHER), "--help"],
        cwd=_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    log = tmp_path / "JARVIS" / "scheduled-tasks.log"
    text = log.read_text(encoding="utf-8")
    assert "--help" in text
    assert "usage: jarvis_ext" in text
