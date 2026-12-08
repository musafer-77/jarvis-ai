[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateRange(5, 1440)]
    [Alias("IntervalMinutes")]
    [int]$HeartbeatMinutes = 15,
    [string]$TaskName = "JARVIS Gold Monitor",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "scheduled-task-common.ps1")
$root = Split-Path -Parent $PSScriptRoot

if ($Uninstall) {
    if ($PSCmdlet.ShouldProcess($TaskName, "Unregister scheduled task")) {
        Remove-JarvisScheduledTask -TaskName $TaskName | Out-Null
    }
    exit 0
}

$pythonw = Resolve-JarvisPythonw
$launcher = Resolve-JarvisTaskLauncher -Root $root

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

$principal = New-JarvisTaskPrincipal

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
