$ErrorActionPreference = "SilentlyContinue"
Write-Host "=== Ollama Status ==="
try {
    $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
    Write-Host "Ollama OK. Models:" ($tags.models | ForEach-Object { $_.name } | Out-String)
} catch {
    Write-Host "Ollama NOT responding on 127.0.0.1:11434"
}
Write-Host "=== Web App Status ==="
try {
    $ov = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/cloud/status" -TimeoutSec 3
    Write-Host "Web App OK. Conversational=$($ov.conversational_provider) | Forger=$($ov.background_provider) | OllamaHealthy=$($ov.ollama.health.healthy)"
} catch {
    Write-Host "Web App NOT responding on http://127.0.0.1:8000"
}

