$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$repoRoot\openjarvis\src;$repoRoot"

Push-Location $repoRoot
try {
    python -m compileall -q jarvis_ext tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m py_compile scripts\run-jarvis-task.pyw scripts\bench_explanations.py scripts\calibrate_ta.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m ruff check jarvis_ext tests scripts\run-jarvis-task.pyw scripts\bench_explanations.py scripts\calibrate_ta.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m pytest tests
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
