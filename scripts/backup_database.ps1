# ChainReaction of Innovation Platform - Create Consistent SQLite Backup
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) { $venvPython = "python" }

& $venvPython -c "from app.database.session import init_db, SessionLocal; from app.storage.backup_service import database_backup_service; init_db(); db = SessionLocal(); rec = database_backup_service.create_backup(db, tag='manual_ps1'); print(f'Backup OK: {rec.filename} integrity={rec.integrity_check} archive={rec.archive_status}'); db.close()"

