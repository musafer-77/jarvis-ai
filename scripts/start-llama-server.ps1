[CmdletBinding()]
param(
    [string]$ModelPath = "$env:USERPROFILE\Downloads\Models\AtomicChat\LFM3-1.7B-Uncensored-GGUF\LFM3-1.7B-Uncensored-AD-Q4_K_M.gguf",
    [int]$ContextSize = 16384,
    [int]$Ngl = 99,
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8080,
    [string]$Alias = "lfm3",
    [switch]$EnableThinking
)

$ErrorActionPreference = "Stop"
$server = "C:\Users\rmjaw\tools\llama.cpp-cuda\llama-server.exe"

if (-not (Test-Path -LiteralPath $server)) { throw "llama-server not found: $server" }
if (-not (Test-Path -LiteralPath $ModelPath)) { throw "Model not found: $ModelPath" }

$reasoning = if ($EnableThinking) { "on" } else { "off" }
$reasoningBudget = if ($EnableThinking) { "-1" } else { "0" }

Write-Host "Starting llama-server (ctx=$ContextSize ngl=$Ngl alias=$Alias) on http://${HostAddress}:${Port}" -ForegroundColor Cyan
Write-Host "OpenAI endpoint: http://${HostAddress}:${Port}/v1" -ForegroundColor Cyan
Write-Host "Reasoning: $reasoning (budget $reasoningBudget; pass -EnableThinking for unrestricted thinking)" -ForegroundColor DarkGray

& $server -m $ModelPath -c $ContextSize -ngl $Ngl --jinja -a $Alias -rea $reasoning --reasoning-budget $reasoningBudget --host $HostAddress --port $Port
