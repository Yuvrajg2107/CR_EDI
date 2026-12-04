# ChainReaction of Innovation Platform - Windows 11 Setup Script
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host " ChainReaction of Innovation Platform - Automated Setup & Start " -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

# 1. Check Python installation
$pythonVersion = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: Python is not detected in PATH. Please install Python 3.10+." -ForegroundColor Red
    exit 1
}
Write-Host "Detected Python: $pythonVersion" -ForegroundColor Green

# 2. Install / Verify Dependencies
Write-Host "Installing dependencies from requirements.txt..." -ForegroundColor Yellow
python -m pip install -r requirements.txt

# 3. Verify .env exists
if (-not (Test-Path ".env")) {
    Write-Host "WARNING: .env not found. Create .env in the project root before enabling live AI." -ForegroundColor Yellow
}

# 4. Launch Application
Write-Host "`nStarting ChainReaction of Innovation Platform on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
python run.py

