# ChainReaction of Innovation Platform - Offline/Mocked Test Suite (Zero API Tokens)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { $venvPython = "python" }

Write-Host "Running isolated offline test suite (no live AI tokens consumed)..." -ForegroundColor Cyan
& $venvPython -m pytest -v --ignore=tests/test_live_sources_integration.py
exit $LASTEXITCODE

