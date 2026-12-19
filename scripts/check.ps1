$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$openjarvisSrc = Join-Path $repoRoot "openjarvis\src"
if (-not (Test-Path -LiteralPath $openjarvisSrc -PathType Container)) {
    $openjarvisSrc = Join-Path $repoRoot "ref\openjarvis\src"
}
if (-not (Test-Path -LiteralPath $openjarvisSrc -PathType Container)) {
    throw "OpenJarvis source not found under openjarvis\src or ref\openjarvis\src in $repoRoot."
}
$env:PYTHONPATH = "$openjarvisSrc;$repoRoot"

Push-Location $repoRoot
try {
    python -m compileall -q jarvis_ext tests
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m py_compile scripts\run-jarvis-task.pyw scripts\bench_explanations.py scripts\calibrate_ta.py scripts\purge_fred.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m ruff check jarvis_ext tests scripts\run-jarvis-task.pyw scripts\bench_explanations.py scripts\calibrate_ta.py scripts\purge_fred.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    python -m pytest tests
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
