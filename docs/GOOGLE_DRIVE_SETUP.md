# Google Drive Archive & Database Backup Setup

**Implementation:** `app/storage/archive_manager.py`, `app/storage/backup_service.py`

## 1. Architecture Rules

- **Live SQLite Database Stays Local:** `chainreaction.db` MUST remain outside synchronized Google Drive folders to prevent SQLite locking/corruption.
- **Snapshots Only:** `DatabaseBackupService` uses `sqlite3.Connection.backup()` + `PRAGMA integrity_check` to produce clean snapshots in `backups/db/`, then stages copies into `07_Database_Backups/`.
- **Conservative Local Retention:** `ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD=false` by default. Copying a file into Google Drive for Desktop marks it `STAGED_IN_SYNC_FOLDER`, never `CLOUD_CONFIRMED`.
- **Bounded Project Budget:** `PROJECT_STORAGE_BUDGET_GB=50` prevents consuming your entire ~5 TB personal entitlement.

## 2. Windows Google Drive for Desktop Configuration

1. Install and sign in to **Google Drive for Desktop** on Windows 11.
2. Locate your mounted/synced Drive folder (do not hardcode a letter; check File Explorer, e.g., `G:\My Drive` or `C:\Users\<User>\Google Drive`).
3. Create a target folder, e.g., `G:\My Drive\ChainReaction_Archive`.
4. Update `.env`:
   ```dotenv
   GOOGLE_DRIVE_ARCHIVE_ENABLED=true
   GOOGLE_DRIVE_ARCHIVE_PATH=G:\My Drive\ChainReaction_Archive
   PROJECT_STORAGE_BUDGET_GB=50
   ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD=false
   ```
5. The platform automatically initializes `ChainReaction_Innovation_Storage/` with subdirectories `01_Research_Papers/` through `10_Quarantine/` and maintains `storage_manifest.json` with SHA-256 checksums.

## 3. Backup & Restoration Commands

- Create backup: `.\scripts\backup_database.ps1` (or click **Create DB Backup** in the **Drive & Storage** tab).
- Restore onto an isolated file using `DatabaseBackupService.restore_backup(backup_path, target_db_path)`.

