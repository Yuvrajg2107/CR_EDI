# Opt-In Minimal Live Provider Smoke Test (Requires user credentials + LIVE_AI_ENABLED=true + FREE_TIER_CONFIRMED=true)
param(
    [ValidateSet("gemini", "groq")]
    [string]$Provider = "groq"
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { $venvPython = "python" }

& $venvPython -c "import json; from app.core.config import settings; from app.ai.gateway import ai_gateway; from app.ai.schemas import AIRequest, AITaskType; r = settings.evaluate_provider_readiness('$Provider'); print('Readiness:', json.dumps(r, indent=2)); exit(1) if not r['live_eligible'] else None; resp = ai_gateway.generate_text(AIRequest(provider='$Provider', agent_role='smoke_test', task_type=AITaskType.SMOKE_TEST, prompt='Reply with OK', max_output_tokens=16)); print('Response:', json.dumps(resp.model_dump(), indent=2))"

