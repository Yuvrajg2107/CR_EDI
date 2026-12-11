"""Database Backup and Portable Knowledge Graph Export Service (No Google Drive)."""

from __future__ import annotations

import datetime
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import logger
from app.document_processing.extractors import compute_sha256
from app.models.database import (
    DatabaseBackupModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    utcnow,
)


class DatabaseBackupService:
    """Creates consistent PostgreSQL (pg_dump) or SQLite backups in a local protected directory."""

    def __init__(self, backup_dir: Optional[str] = None):
        self.backup_dir = Path(backup_dir or settings.DATABASE_BACKUP_PATH)
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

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
        if settings.is_postgresql and source_db_path is None:
            return self._create_postgresql_backup(db, tag=tag)
        return self._create_sqlite_backup(db, source_db_path=source_db_path, tag=tag)

    def _create_postgresql_backup(self, db: Session, tag: str = "manual") -> DatabaseBackupModel:
        ts = utcnow().strftime("%Y%m%d_%H%M%S")
        pg_dump = shutil.which("pg_dump")
        schema = settings.DATABASE_SCHEMA or "chainreaction"

        if pg_dump:
            filename = f"chainreaction_pg_{tag}_{ts}.sql"
            dest_path = self.backup_dir / filename
            pg_url = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://", 1)
            cmd = [
                pg_dump,
                "--dbname",
                pg_url,
                "--schema",
                schema,
                "--no-owner",
                "--no-privileges",
                "--file",
                str(dest_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode != 0 or not dest_path.exists():
                raise RuntimeError(f"pg_dump failed (code {res.returncode}): {res.stderr.strip()}")
            integrity_label = "pg_dump_ok"
        else:
            # Pure-Python psycopg logical backup when pg_dump binary is not installed locally
            import psycopg
            from psycopg import sql
            filename = f"chainreaction_pg_{tag}_{ts}.json"
            dest_path = self.backup_dir / filename
            pg_url = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://", 1)
            dump_payload: Dict[str, Any] = {
                "exported_at": utcnow().isoformat(),
                "schema": schema,
                "format": "psycopg_logical_json_v1",
                "tables": {},
            }
            with psycopg.connect(pg_url, connect_timeout=15) as conn:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                    cur.execute(
                        "SELECT tablename FROM pg_tables WHERE schemaname = %s ORDER BY tablename",
                        (schema,),
                    )
                    tables = [r[0] for r in cur.fetchall()]
                    for tbl in tables:
                        cur.execute(sql.SQL("SELECT * FROM {}.{}").format(sql.Identifier(schema), sql.Identifier(tbl)))
                        cols = [d.name for d in cur.description]
                        rows = []
                        for row in cur.fetchall():
                            rows.append({c: (v.isoformat() if hasattr(v, "isoformat") else v) for c, v in zip(cols, row)})
                        dump_payload["tables"][tbl] = rows
            dest_path.write_text(json.dumps(dump_payload, indent=2), encoding="utf-8")
            integrity_label = "psycopg_json_ok"

        checksum = compute_sha256(dest_path)
        size = dest_path.stat().st_size
        record = DatabaseBackupModel(
            filename=filename,
            local_path=str(dest_path),
            archive_path=None,
            sha256_checksum=checksum,
            file_size=size,
            integrity_check=integrity_label,
            archive_status="LOCAL_PROTECTED_BACKUP",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        self._enforce_retention()
        logger.info(f"Created PostgreSQL logical backup '{filename}' ({integrity_label}, size={size} bytes)")
        return record

    def _create_sqlite_backup(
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

        src_conn = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        dst_conn = sqlite3.connect(str(dest_path))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        chk_conn = sqlite3.connect(str(dest_path))
        try:
            integrity = chk_conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            chk_conn.close()

        checksum = compute_sha256(dest_path)
        size = dest_path.stat().st_size
        record = DatabaseBackupModel(
            filename=filename,
            local_path=str(dest_path),
            archive_path=None,
            sha256_checksum=checksum,
            file_size=size,
            integrity_check=integrity,
            archive_status="LOCAL_PROTECTED_BACKUP",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        self._enforce_retention()
        logger.info(f"Created SQLite backup '{filename}' (integrity={integrity}, size={size} bytes)")
        return record

    def export_portable_kg_snapshot(self, db: Session, tag: str = "manual") -> Dict[str, Any]:
        """Export approved six-layer Knowledge Graph & models as portable JSON."""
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
        return {
            "filename": filename,
            "local_path": str(dest_path),
            "sha256_checksum": compute_sha256(dest_path),
            "entities_count": len(ents),
            "relationships_count": len(rels),
            "models_count": len(mods),
        }

    def _enforce_retention(self) -> int:
        cutoff = utcnow() - datetime.timedelta(days=max(1, settings.DATABASE_BACKUP_RETENTION_DAYS))
        removed = 0
        for pattern in ("chainreaction_*.db", "chainreaction_pg_*.sql"):
            for f in self.backup_dir.glob(pattern):
                mtime = datetime.datetime.fromtimestamp(f.stat().st_mtime, tz=datetime.timezone.utc).replace(tzinfo=None)
                if mtime < cutoff:
                    f.unlink(missing_ok=True)
                    removed += 1
        return removed

    @staticmethod
    def restore_backup(backup_path: Path, target_db_path: Path) -> Dict[str, Any]:
        """Restore a verified SQLite snapshot to an isolated target_db_path."""
        if not backup_path.exists():
            raise FileNotFoundError(f"Backup file not found: {backup_path}")
        chk = sqlite3.connect(str(backup_path))
        try:
            integrity = chk.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            chk.close()
        if str(integrity).lower() != "ok":
            raise ValueError(f"Backup integrity check failed: {integrity}")
        target_db_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_path, target_db_path)
        return {"restored": True, "target": str(target_db_path), "integrity": integrity}

    @staticmethod
    def list_backups(db: Session, limit: int = 20) -> list:
        rows = (
            db.query(DatabaseBackupModel)
            .order_by(DatabaseBackupModel.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": r.id,
                "filename": r.filename,
                "local_path": r.local_path,
                "sha256_checksum": r.sha256_checksum,
                "file_size": r.file_size,
                "integrity_check": r.integrity_check,
                "archive_status": r.archive_status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


backup_service = DatabaseBackupService()
database_backup_service = backup_service


if __name__ == "__main__":
    from app.database.session import SessionLocal

    if settings.DATABASE_BACKUP_ENABLED:
        if not settings.is_postgresql:
            raise SystemExit("The scheduled backup requires the configured PostgreSQL database.")
        with SessionLocal() as session:
            database_backup_service.create_backup(session, tag="scheduled")
