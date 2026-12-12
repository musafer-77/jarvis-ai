[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArgs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$config = Join-Path $root "config\jarvis.bonsai.toml"
$previous = $env:JARVIS_CONFIG_PATH
$exitCode = 0

if ($null -eq $CliArgs) {
    $CliArgs = @()
}

try {
    $env:JARVIS_CONFIG_PATH = $config
    & "$PSScriptRoot\jarvis.ps1" @CliArgs
    $exitCode = $LASTEXITCODE
}
finally {
    if ($null -eq $previous) {
        Remove-Item Env:JARVIS_CONFIG_PATH -ErrorAction SilentlyContinue
    }
    else {
        $env:JARVIS_CONFIG_PATH = $previous
    }
}

exit $exitCode
