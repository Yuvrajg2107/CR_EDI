$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectRoot "logs\worker.pid"

if (-not (Test-Path $PidFile)) {
    Write-Host "No worker.pid file found; standalone worker is not running."
    exit 0
}

$TargetPid = Get-Content $PidFile -ErrorAction SilentlyContinue
if ($TargetPid) {
    $Proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if ($Proc) {
        Stop-Process -Id $TargetPid -Force
        Write-Host "Stopped standalone Forger worker (PID $TargetPid)."
    } else {
        Write-Host "Worker PID $TargetPid was not active."
    }
}
Remove-Item $PidFile -ErrorAction SilentlyContinue

