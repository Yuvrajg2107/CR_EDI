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

# 3. Setup .env if missing
if (-not (Test-Path ".env")) {
    Write-Host "Copying .env.example to .env..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env. You can optionally add your GEMINI_API_KEY there." -ForegroundColor Green
}

# 4. Launch Application
Write-Host "`nStarting ChainReaction of Innovation Platform on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
python run.py
