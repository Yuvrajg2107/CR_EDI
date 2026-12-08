"""Consistent SQLite Database Snapshot Backup and Restoration Service."""

import datetime
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging_config import logger
from app.document_processing.extractors import compute_sha256
from app.models.database import DatabaseBackupModel, utcnow
from app.storage.archive_manager import archive_manager


class DatabaseBackupService:
    """Creates consistent SQLite online backups outside synchronized folders, then optionally archives snapshots."""

    def __init__(self, backup_dir: Optional[str] = None):
        self.backup_dir = Path(backup_dir or settings.DATABASE_BACKUP_PATH)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _resolve_sqlite_path(db_url: str) -> Optional[Path]:
        if not db_url.startswith("sqlite:///"):
            return None
        raw = db_url.replace("sqlite:///", "", 1)
        return Path(raw).resolve()

    def create_backup(
        self,
        db: Session,
        source_db_path: Optional[Path] = None,
        tag: str = "manual",
    ) -> DatabaseBackupModel:
        src_path = source_db_path or self._resolve_sqlite_path(settings.DATABASE_URL)
        if not src_path or not src_path.exists():
            raise FileNotFoundError(f"SQLite database file not found: {src_path}")

        ts = utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"chainreaction_{tag}_{ts}.db"
        dest_path = self.backup_dir / filename

        # Consistent online snapshot via sqlite3.Connection.backup()
        src_conn = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        dst_conn = sqlite3.connect(str(dest_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        # Verify snapshot integrity
        chk_conn = sqlite3.connect(str(dest_path))
        try:
            integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            chk_conn.close()

        checksum = compute_sha256(dest_path)
        size = dest_path.stat().st_size

        archive_rec = archive_manager.archive_file(
            local_file=dest_path,
            subdir="07_Database_Backups",
            artifact_type="DATABASE_BACKUP",
            db=db,
            target_filename=filename,
        )

        record = DatabaseBackupModel(
            filename=filename,
            local_path=str(dest_path),
            archive_path=archive_rec.archive_full_path,
            sha256_checksum=checksum,
            file_size=size,
            integrity_check=integrity,
            archive_status=archive_rec.status,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        self._enforce_retention()
        logger.info(f"Created database backup '{filename}' (integrity={integrity}, size={size} bytes)")
        return record

    def _enforce_retention(self) -> int:
        cutoff = utcnow() - datetime.timedelta(days=max(1, settings.DATABASE_BACKUP_RETENTION_DAYS))
        removed = 0
        for f in self.backup_dir.glob("chainreaction_*.db"):
            mtime = datetime.datetime.fromtimestamp(f.stat().st_mtime, tz=datetime.timezone.utc).replace(tzinfo=None)
            if mtime < cutoff:
                f.unlink(missing_ok=True)
                removed += 1
        return removed

    @staticmethod
    def restore_backup(backup_path: Path, target_db_path: Path) -> Dict[str, Any]:
        """Restore a verified snapshot to target_db_path after integrity verification."""
        if not backup_path.exists():
            raise FileNotFoundError(f"Backup file not found: {backup_path}")
        chk = sqlite3.connect(str(backup_path))
        try:
            integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            chk.close()
        if integrity != "ok":
            raise ValueError(f"Backup failed integrity_check: {integrity}")

        target_db_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_path, target_db_path)
        return {"restored_to": str(target_db_path), "integrity_check": integrity}

    def list_backups(self, db: Session, limit: int = 20) -> List[Dict[str, Any]]:
        rows = db.query(DatabaseBackupModel).order_by(DatabaseBackupModel.created_at.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "filename": r.filename,
                "local_path": r.local_path,
                "archive_path": r.archive_path,
                "sha256_prefix": r.sha256_checksum[:12],
                "file_size": r.file_size,
                "integrity_check": r.integrity_check,
                "archive_status": r.archive_status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


database_backup_service = DatabaseBackupService()

