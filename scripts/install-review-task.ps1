[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidatePattern("^\d{2}:\d{2}$")]
    [string]$ReviewTime = "07:00",
    [string]$TaskName = "JARVIS Gold Outcome Review",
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

$time = [TimeSpan]::Parse($ReviewTime)
$at = (Get-Date).Date.Add($time)

$action = New-ScheduledTaskAction `
    -Execute $pythonw `
    -Argument "`"$launcher`" review outcomes --limit 500 --horizons 1,5,10,20 --save" `
    -WorkingDirectory $root

$triggers = @(
    (New-ScheduledTaskTrigger -Daily -At $at)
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
        -Description "Refresh deterministic JARVIS Gold snapshot outcomes daily at $ReviewTime without opening a console window." `
        -Force `
        -ErrorAction Stop | Out-Null
    $registered = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $registered) {
        throw "Scheduled task registration did not persist: $TaskName"
    }
    Write-Host "Registered scheduled task: $TaskName (daily at $ReviewTime)"
}
