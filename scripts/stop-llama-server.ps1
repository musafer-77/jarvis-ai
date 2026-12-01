[CmdletBinding()]
param()

$procs = Get-Process llama-server -ErrorAction SilentlyContinue
if (-not $procs) {
    Write-Host "No llama-server running."
    return
}

$procs | ForEach-Object {
    Stop-Process -Id $_.Id -Force
    Write-Host "Stopped llama-server PID $($_.Id)"
}
