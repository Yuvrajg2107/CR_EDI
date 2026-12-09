$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$OllamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
if (-not (Test-Path $OllamaExe)) {
    $OllamaExe = "ollama"
}

try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
    Write-Host "Ollama API is already running on http://127.0.0.1:11434"
} catch {
    Write-Host "Starting Ollama daemon (loopback 127.0.0.1:11434)..."
    $env:OLLAMA_HOST = "127.0.0.1:11434"
    if (-not $env:OLLAMA_MODELS) {
        if (Test-Path "D:\Ollama_Models") {
            $env:OLLAMA_MODELS = "D:\Ollama_Models"
        } elseif (Test-Path "E:\Ollama_Models") {
            $env:OLLAMA_MODELS = "E:\Ollama_Models"
        }
    }
    Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
}

& "$PSScriptRoot\stop.ps1"
& "$PSScriptRoot\start.ps1"

