$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
D:\Python\Python312\python.exe -m pytest tests/test_cloud_ollama_drive_cleanup.py tests/test_jobs_and_api.py -v

