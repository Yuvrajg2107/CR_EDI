$ErrorActionPreference = "Stop"
& "$PSScriptRoot\stop_worker.ps1"
& "$PSScriptRoot\stop.ps1"
Write-Host "Local ChainReaction application stopped."

