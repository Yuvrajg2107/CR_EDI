# ChainReaction of Innovation Platform - Start Local Server
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { $venvPython = "python" }

Write-Host "Starting ChainReaction of Innovation Platform (local-first binding)..." -ForegroundColor Cyan
& $venvPython run.py

