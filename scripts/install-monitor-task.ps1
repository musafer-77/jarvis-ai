[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateRange(5, 1440)]
    [Alias("IntervalMinutes")]
    [int]$HeartbeatMinutes = 15,
    [string]$TaskName = "JARVIS Gold Monitor",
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

$action = New-ScheduledTaskAction `
    -Execute $pythonw `
    -Argument "`"$launcher`" monitor run" `
    -WorkingDirectory $root

$triggers = @(
    (New-ScheduledTaskTrigger -AtLogOn),
    (New-ScheduledTaskTrigger `
        -Once `
        -At (Get-Date).AddMinutes(1) `
        -RepetitionInterval (New-TimeSpan -Minutes $HeartbeatMinutes) `
        -RepetitionDuration (New-TimeSpan -Days 3650))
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
        -Description "Check the local JARVIS Gold Snapshot monitor every $HeartbeatMinutes minutes without opening a console window." `
        -Force `
        -ErrorAction Stop | Out-Null
    $registered = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $registered) {
        throw "Scheduled task registration did not persist: $TaskName"
    }
    Write-Host "Registered scheduled task: $TaskName (heartbeat every $HeartbeatMinutes minutes)"
}
