[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArgs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$openjarvisSrc = Join-Path $root "openjarvis\src"
if (-not (Test-Path -LiteralPath $openjarvisSrc -PathType Container)) {
    $openjarvisSrc = Join-Path $root "ref\openjarvis\src"
}
if (-not (Test-Path -LiteralPath $openjarvisSrc -PathType Container)) {
    throw "OpenJarvis source not found under openjarvis\src or ref\openjarvis\src in $root."
}
$env:PYTHONPATH = "$openjarvisSrc;$root"

& python -m jarvis_ext @CliArgs
exit $LASTEXITCODE
