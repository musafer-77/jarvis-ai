from __future__ import annotations

import importlib
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

log_dir = Path(
    os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or ROOT
) / "JARVIS"
try:
    log_dir.mkdir(parents=True, exist_ok=True)
    log = open(
        log_dir / "scheduled-tasks.log", "a", encoding="utf-8", buffering=1
    )
except OSError:
    log = open(os.devnull, "w", encoding="utf-8", buffering=1)
sys.stdout = log
sys.stderr = log

print(
    f"--- {datetime.now(timezone.utc).isoformat()} {' '.join(sys.argv[1:])} ---",
    file=log,
)

openjarvis_src = ROOT / "openjarvis" / "src"
if not openjarvis_src.is_dir():
    openjarvis_src = ROOT / "ref" / "openjarvis" / "src"
if not openjarvis_src.is_dir():
    print(
        "OpenJarvis source not found under "
        f"{ROOT / 'openjarvis' / 'src'} or "
        f"{ROOT / 'ref' / 'openjarvis' / 'src'}",
        file=log,
    )
    raise SystemExit(1)
sys.path[:0] = [str(openjarvis_src), str(ROOT)]

main = importlib.import_module("jarvis_ext.__main__").main

_DAILY_REVIEW_COMMANDS = (
    ("review", "outcomes", "--limit", "500", "--horizons", "1,5,10,20", "--save"),
    ("intel", "gold", "--refresh", "--save"),
)
if sys.argv[1:] == ["daily-review"]:
    exit_code = 0
    for task_args in _DAILY_REVIEW_COMMANDS:
        print(f"--- task: {' '.join(task_args)} ---", file=log)
        code = main(task_args)
        if code:
            exit_code = code
    raise SystemExit(exit_code)

raise SystemExit(main(sys.argv[1:]))
