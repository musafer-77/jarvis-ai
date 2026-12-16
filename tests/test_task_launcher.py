from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_LAUNCHER = _ROOT / "scripts" / "run-jarvis-task.pyw"
_START_SERVER = _ROOT / "scripts" / "start-llama-server.ps1"
_REASONING_BUDGET = re.compile(
    r'\$reasoningBudget\s*=\s*if\s*\(\s*\$EnableThinking\s*\)\s*\{\s*"-1"\s*\}\s*else\s*\{\s*"0"\s*\}'
)
_REASONING_BUDGET_FLAG = re.compile(r"--reasoning-budget\s+\$reasoningBudget\b")


def test_start_server_ends_thinking_when_disabled() -> None:
    text = _START_SERVER.read_text(encoding="utf-8")

    assert _REASONING_BUDGET.search(text), (
        "reasoning budget must be 0 when thinking is disabled and -1 when enabled"
    )
    launch_lines = [line for line in text.splitlines() if "--reasoning-budget" in line]
    assert len(launch_lines) == 1, "server launch must pass --reasoning-budget exactly once"
    assert _REASONING_BUDGET_FLAG.search(launch_lines[0])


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
