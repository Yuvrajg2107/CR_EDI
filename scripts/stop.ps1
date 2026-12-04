# ChainReaction of Innovation Platform - Stop Local Server
$procs = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match "^python" -and ($_.CommandLine -match "\brun\.py\b" -or $_.CommandLine -match "uvicorn\s+app\.main:app")
}
if (-not $procs) {
    Write-Host "No running ChainReaction server processes found." -ForegroundColor Yellow
    exit 0
}
foreach ($p in $procs) {
    Write-Host "Stopping PID $($p.ProcessId) ($($p.Name))..." -ForegroundColor Cyan
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
Write-Host "Stopped." -ForegroundColor Green
