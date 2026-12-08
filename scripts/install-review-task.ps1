[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidatePattern("^\d{2}:\d{2}$")]
    [string]$ReviewTime = "07:00",
    [string]$TaskName = "JARVIS Gold Outcome Review",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $root "scripts\run-jarvis-task.pyw"
$pythonwCommand = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($null -eq $pythonwCommand) {
    throw "pythonw.exe was not found on PATH."
}
$pythonw = $pythonwCommand.Source

if ($Uninstall) {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        Write-Host "Scheduled task not found: $TaskName"
        exit 0
    }
    if ($PSCmdlet.ShouldProcess($TaskName, "Unregister scheduled task")) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
        Write-Host "Removed scheduled task: $TaskName"
    }
    exit 0
}

if (-not (Test-Path -LiteralPath $launcher)) {
    throw "JARVIS task launcher not found: $launcher"
}

$time = [TimeSpan]::Parse($ReviewTime)
$at = (Get-Date).Date.Add($time)

$action = New-ScheduledTaskAction `
    -Execute $pythonw `
    -Argument "`"$launcher`" review outcomes --limit 500 --horizons 1,5 --save" `
    -WorkingDirectory $root

$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At $at)
)

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

if ($PSCmdlet.ShouldProcess($TaskName, "Register scheduled task")) {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $action `
        -Trigger $triggers `
        -Settings $settings `
        -Principal $principal `
        -Description "Refresh deterministic JARVIS Gold snapshot outcomes daily at $ReviewTime without opening a console window." `
        -Force `
        -ErrorAction Stop | Out-Null
    $registered = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $registered) {
        throw "Scheduled task registration did not persist: $TaskName"
    }
    Write-Host "Registered scheduled task: $TaskName (daily at $ReviewTime)"
}
