$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PidFile = Join-Path $ProjectRoot "logs\worker.pid"
New-Item -ItemType Directory -Force -Path (Join-Path $ProjectRoot "logs") | Out-Null

if (Test-Path $PidFile) {
    $ExistingPid = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($ExistingPid -and (Get-Process -Id $ExistingPid -ErrorAction SilentlyContinue)) {
        Write-Host "Standalone Forger worker is already running (PID $ExistingPid)."
        exit 0
    }
}

$PythonExe = "D:\Python\Python312\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$Proc = Start-Process -FilePath $PythonExe -ArgumentList "worker.py" -WorkingDirectory $ProjectRoot -PassThru -WindowStyle Hidden
$Proc.Id | Set-Content $PidFile
Write-Host "Started standalone Forger worker (PID $($Proc.Id))."

