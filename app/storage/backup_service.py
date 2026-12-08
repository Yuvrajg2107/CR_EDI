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

    def export_portable_kg_snapshot(self, db: Session, tag: str = "manual") -> Dict[str, Any]:
        """Export approved six-layer Knowledge Graph & models as portable JSON and stage to Drive sync folder."""
        import json
        from app.models.database import (
            ExtractedEntityModel,
            ExtractedPropertyModel,
            ExtractedRelationshipModel,
            MathematicalModelModel,
        )

        ts = utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"chainreaction_kg_export_{tag}_{ts}.json"
        dest_path = self.backup_dir / filename

        ents = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED").all()
        rels = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status == "APPROVED").all()
        props = db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.review_status == "APPROVED").all()
        mods = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED").all()

        payload = {
            "exported_at": utcnow().isoformat(),
            "approved_only": True,
            "entities": [{"id": e.id, "name": e.name, "layer": e.layer, "category": e.category} for e in ents],
            "relationships": [{"id": r.id, "source_id": r.source_entity_id, "predicate": r.predicate, "target_id": r.target_entity_id} for r in rels],
            "properties": [{"id": p.id, "entity_id": p.entity_id, "name": p.property_name, "value": p.value, "unit": p.unit} for p in props],
            "mathematical_models": [{"id": m.id, "model_name": m.model_name, "equation": m.equation} for m in mods],
        }
        dest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        archive_rec = archive_manager.archive_file(
            local_file=dest_path,
            subdir="07_Database_Backups",
            artifact_type="KG_JSON_EXPORT",
            db=db,
            target_filename=filename,
        )
        return {
            "filename": filename,
            "local_path": str(dest_path),
            "archive_path": archive_rec.archive_full_path,
            "archive_status": archive_rec.status,
            "entities_count": len(ents),
            "relationships_count": len(rels),
            "models_count": len(mods),
        }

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

