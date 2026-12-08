function Resolve-JarvisPythonw {
    $command = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($null -eq $command) {
        throw "pythonw.exe was not found on PATH."
    }
    return $command.Source
}

function Resolve-JarvisTaskLauncher {
    param([Parameter(Mandatory = $true)][string]$Root)
    $launcher = Join-Path $Root "scripts\run-jarvis-task.pyw"
    if (-not (Test-Path -LiteralPath $launcher)) {
        throw "JARVIS task launcher not found: $launcher"
    }
    return $launcher
}

function Remove-JarvisScheduledTask {
    param([Parameter(Mandatory = $true)][string]$TaskName)
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        Write-Host "Scheduled task not found: $TaskName"
        return $false
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
    Write-Host "Removed scheduled task: $TaskName"
    return $true
}

function New-JarvisTaskPrincipal {
    New-ScheduledTaskPrincipal `
        -UserId "$env:USERDOMAIN\$env:USERNAME" `
        -LogonType Interactive `
        -RunLevel Limited
}
