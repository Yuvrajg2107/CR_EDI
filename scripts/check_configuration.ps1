# ChainReaction of Innovation Platform - Safe Configuration Diagnostics (Secrets Redacted)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { $venvPython = "python" }

& $venvPython -c "import json; from app.core.config import settings; print(json.dumps(settings.get_configuration_diagnostics(), indent=2))"

