[CmdletBinding()]
param(
    [string]$ModelPath = "$env:USERPROFILE\Downloads\Models\prism-ml\Ternary-Bonsai-2-2B-gguf\Ternary-Bonsai-2-2B-Q2_0.gguf",
    [int]$ContextSize = 32768,
    [int]$Ngl = 99,
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8080,
    [switch]$EnableThinking
)

$ErrorActionPreference = "Stop"

$params = @{
    ModelPath = $ModelPath
    ContextSize = $ContextSize
    Ngl = $Ngl
    HostAddress = $HostAddress
    Port = $Port
    Alias = "bonsai"
}
if ($EnableThinking) {
    $params.EnableThinking = $true
}

& "$PSScriptRoot\start-llama-server.ps1" @params
