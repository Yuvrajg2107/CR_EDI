# ChainReaction of Innovation Platform - Windows Setup Script
param([switch]$SkipInstall)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== ChainReaction of Innovation - Windows Setup ===" -ForegroundColor Cyan

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host "ERROR: Python 3.10+ not found in PATH." -ForegroundColor Red
    exit 1
}
Write-Host "Python: $(python --version)" -ForegroundColor Green

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment in .venv ..." -ForegroundColor Yellow
    python -m venv .venv
}

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

if (-not $SkipInstall) {
    Write-Host "Installing dependencies from requirements.txt ..." -ForegroundColor Yellow
    & $venvPython -m pip install -r requirements.txt
}

if (-not (Test-Path ".env")) {
    Write-Host "WARNING: .env not found in project root. Please create .env with your settings." -ForegroundColor Yellow
} else {
    Write-Host "Using existing .env configuration." -ForegroundColor Green
}

Write-Host "Initializing database and running safe migrations..." -ForegroundColor Cyan
& $venvPython -c "from app.database.session import init_db; init_db()"

Write-Host "Setup complete. Run .\scripts\check_configuration.ps1 next." -ForegroundColor Green

