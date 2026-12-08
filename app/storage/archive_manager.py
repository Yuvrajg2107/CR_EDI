"""Google Drive Synchronized-Folder & Local Archive Storage Abstraction."""

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import safe_file_path
from app.document_processing.extractors import compute_sha256
from app.models.database import ArchiveRecordModel, DocumentRecord, utcnow

ARCHIVE_SUBDIRS = [
    "01_Research_Papers",
    "02_Patents",
    "03_Product_Datasheets",
    "04_Engineering_Reports",
    "05_Scientific_Material_Data",
    "06_Processed_Knowledge/Extracted_Text",
    "06_Processed_Knowledge/Structured_JSON",
    "06_Processed_Knowledge/Evidence_Records",
    "07_Database_Backups",
    "08_Innovation_Reports",
    "09_Agent_Logs",
    "10_Quarantine",
]

CATEGORY_TO_SUBDIR = {
    "category1_papers": "01_Research_Papers",
    "category2_patents": "02_Patents",
    "category3_datasheets": "03_Product_Datasheets",
    "category4_reports": "04_Engineering_Reports",
    "category5_scientific": "05_Scientific_Material_Data",
}


class ArchiveManager:
    """
    Manages long-term document and artifact archiving to a user-configured
    Google Drive for Desktop synchronized folder (or local staging fallback).
    Operates completely independently of AI API quotas and never deletes local originals
    until cloud upload is independently verified.
    """

    ROOT_FOLDER_NAME = "ChainReaction_Innovation_Storage"

    def get_drive_root(self) -> Optional[Path]:
        if not settings.GOOGLE_DRIVE_ARCHIVE_ENABLED or not settings.GOOGLE_DRIVE_ARCHIVE_PATH:
            return None
        base = Path(settings.GOOGLE_DRIVE_ARCHIVE_PATH)
        if not base.exists() or not base.is_dir():
            return None
        # Avoid double-nesting if user already pointed GOOGLE_DRIVE_ARCHIVE_PATH to .../ChainReaction_Innovation_Storage
        if base.name == self.ROOT_FOLDER_NAME:
            return base
        return base / self.ROOT_FOLDER_NAME

    def ensure_structure(self, root: Path) -> None:
        for sub in ARCHIVE_SUBDIRS:
            (root / sub).mkdir(parents=True, exist_ok=True)

    def get_storage_usage(self) -> Dict[str, Any]:
        doc_dir = Path(settings.DOCUMENT_STORAGE_PATH)
        cache_dir = Path(settings.CACHE_STORAGE_PATH)
        local_bytes = 0
        local_files = 0
        for d in (doc_dir, cache_dir):
            if d.exists():
                for f in d.rglob("*"):
                    if f.is_file():
                        local_bytes += f.stat().st_size
                        local_files += 1

        drive_root = self.get_drive_root()
        archive_bytes = 0
        archive_files = 0
        if drive_root and drive_root.exists():
            for f in drive_root.rglob("*"):
                if f.is_file():
                    archive_bytes += f.stat().st_size
                    archive_files += 1

        budget_bytes = int(settings.PROJECT_STORAGE_BUDGET_GB * 1024 * 1024 * 1024)
        return {
            "local_bytes": local_bytes,
            "local_mb": round(local_bytes / (1024 * 1024), 2),
            "local_files": local_files,
            "archive_enabled": settings.GOOGLE_DRIVE_ARCHIVE_ENABLED,
            "archive_path_configured": bool(settings.GOOGLE_DRIVE_ARCHIVE_PATH),
            "archive_root_path": str(drive_root) if drive_root else settings.GOOGLE_DRIVE_ARCHIVE_PATH,
            "archive_accessible": drive_root is not None,
            "archive_bytes": archive_bytes,
            "archive_mb": round(archive_bytes / (1024 * 1024), 2),
            "archive_files": archive_files,
            "project_storage_budget_gb": settings.PROJECT_STORAGE_BUDGET_GB,
            "budget_used_pct": round(((local_bytes + archive_bytes) / max(budget_bytes, 1)) * 100, 3),
            "delete_local_after_upload": settings.ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD,
            "entitlement_gb_note": (
                f"Configured entitlement ceiling: {settings.GOOGLE_DRIVE_STORAGE_ENTITLEMENT_GB} GB "
                "(staged in local Google Drive sync folder; independent cloud confirmation is not assumed)."
            ),
        }

    def archive_file(
        self,
        local_file: Path,
        subdir: str,
        artifact_type: str,
        db: Session,
        document_id: Optional[str] = None,
        target_filename: Optional[str] = None,
    ) -> ArchiveRecordModel:
        if not local_file.exists() or not local_file.is_file():
            raise FileNotFoundError(f"Local file does not exist: {local_file}")

        checksum = compute_sha256(local_file)
        size = local_file.stat().st_size
        fname = target_filename or local_file.name
        rel_path = f"{subdir}/{fname}"

        # Prevent duplicate archival ONLY if record exists AND destination file is actually present on disk
        existing = (
            db.query(ArchiveRecordModel)
            .filter(
                ArchiveRecordModel.sha256_checksum == checksum,
                ArchiveRecordModel.archive_relative_path == rel_path,
                ArchiveRecordModel.status.in_(["STAGED_IN_SYNC_FOLDER", "SYNC_UNKNOWN", "CLOUD_CONFIRMED"]),
            )
            .first()
        )
        if existing and existing.archive_full_path and Path(existing.archive_full_path).exists():
            if document_id:
                doc = db.query(DocumentRecord).filter(DocumentRecord.id == document_id).first()
                if doc and doc.archive_status != existing.status:
                    doc.archive_status = existing.status
                    doc.archive_path = existing.archive_full_path
                    db.commit()
            return existing

        drive_root = self.get_drive_root()
        if drive_root is None:
            rec = ArchiveRecordModel(
                document_id=document_id,
                artifact_type=artifact_type,
                local_path=str(local_file),
                archive_relative_path=rel_path,
                archive_full_path=None,
                sha256_checksum=checksum,
                file_size=size,
                status="LOCAL_CREATED",
                error_message="Google Drive archive disabled or path inaccessible; retained locally.",
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        # Check project storage budget before writing
        usage = self.get_storage_usage()
        budget_bytes = int(settings.PROJECT_STORAGE_BUDGET_GB * 1024 * 1024 * 1024)
        if usage["archive_bytes"] + size > budget_bytes:
            rec = ArchiveRecordModel(
                document_id=document_id,
                artifact_type=artifact_type,
                local_path=str(local_file),
                archive_relative_path=rel_path,
                sha256_checksum=checksum,
                file_size=size,
                status="FAILED",
                error_message=f"Project storage budget ({settings.PROJECT_STORAGE_BUDGET_GB} GB) reached.",
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return rec

        try:
            self.ensure_structure(drive_root)
            dest_dir = drive_root / subdir
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file = safe_file_path(str(dest_dir), fname)

            if dest_file.exists():
                dest_checksum = compute_sha256(dest_file)
                if dest_checksum != checksum:
                    shutil.copy2(local_file, dest_file)
                    dest_checksum = compute_sha256(dest_file)
            else:
                shutil.copy2(local_file, dest_file)
                dest_checksum = compute_sha256(dest_file)

            if dest_checksum != checksum:
                dest_file.unlink(missing_ok=True)
                raise IOError("Checksum mismatch after copying to synchronized archive folder.")

            # Copying into Drive sync folder stages the file locally; cloud upload cannot be assumed confirmed automatically
            rec = ArchiveRecordModel(
                document_id=document_id,
                artifact_type=artifact_type,
                local_path=str(local_file),
                archive_relative_path=rel_path,
                archive_full_path=str(dest_file),
                sha256_checksum=checksum,
                file_size=size,
                status="STAGED_IN_SYNC_FOLDER",
                archived_at=utcnow(),
            )
            db.add(rec)
            if document_id:
                doc = db.query(DocumentRecord).filter(DocumentRecord.id == document_id).first()
                if doc:
                    doc.archive_status = "STAGED_IN_SYNC_FOLDER"
                    doc.archive_path = str(dest_file)
            db.commit()
            db.refresh(rec)
            self._update_manifest(drive_root, rec)
            logger.info(f"Archived '{fname}' -> '{dest_file}' (SHA-256: {checksum[:12]}...)")
            return rec

        except Exception as exc:
            logger.error(f"Archive copy failed for {local_file}: {exc}")
            rec = ArchiveRecordModel(
                document_id=document_id,
                artifact_type=artifact_type,
                local_path=str(local_file),
                archive_relative_path=rel_path,
                sha256_checksum=checksum,
                file_size=size,
                status="FAILED",
                error_message=str(exc)[:500],
            )
            db.add(rec)
            if document_id:
                doc = db.query(DocumentRecord).filter(DocumentRecord.id == document_id).first()
                if doc:
                    doc.archive_status = "FAILED"
            db.commit()
            db.refresh(rec)
            return rec

    def ensure_document_archived(self, doc: DocumentRecord, db: Session) -> Optional[ArchiveRecordModel]:
        """
        Archive a single eligible DocumentRecord (downloaded with existing local file)
        and its extracted full-text cache if available. Idempotent and quota-independent.
        """
        if doc.download_status != "DOWNLOADED" or not doc.file_path:
            return None
        local_path = Path(doc.file_path)
        if not local_path.exists() or not local_path.is_file():
            return None

        # Skip if already staged/confirmed AND destination file exists
        if doc.archive_status in ("STAGED_IN_SYNC_FOLDER", "CLOUD_CONFIRMED") and doc.archive_path:
            if Path(doc.archive_path).exists():
                return None

        subdir = CATEGORY_TO_SUBDIR.get(doc.source_category, "04_Engineering_Reports")
        fname = f"{doc.id[:8]}_{local_path.name}"
        rec = self.archive_file(
            local_file=local_path,
            subdir=subdir,
            artifact_type=doc.source_category.upper(),
            db=db,
            document_id=doc.id,
            target_filename=fname,
        )

        # Also archive extracted full text if present
        if doc.full_text_path and Path(doc.full_text_path).exists():
            try:
                self.archive_file(
                    local_file=Path(doc.full_text_path),
                    subdir="06_Processed_Knowledge/Extracted_Text",
                    artifact_type="EXTRACTED_TEXT",
                    db=db,
                    document_id=doc.id,
                    target_filename=Path(doc.full_text_path).name,
                )
            except Exception as exc:
                logger.warning(f"Failed archiving extracted text for doc {doc.id}: {exc}")

        return rec

    def _update_manifest(self, drive_root: Path, rec: ArchiveRecordModel) -> None:
        manifest_path = drive_root / "storage_manifest.json"
        entries: Dict[str, Any] = {}
        if manifest_path.exists():
            try:
                entries = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                entries = {}
        entries[rec.archive_relative_path] = {
            "sha256": rec.sha256_checksum,
            "file_size": rec.file_size,
            "artifact_type": rec.artifact_type,
            "status": rec.status,
            "archived_at": rec.archived_at.isoformat() if rec.archived_at else None,
        }
        manifest_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    def archive_pending_documents(self, db: Session, limit: Optional[int] = None) -> Dict[str, Any]:
        """Resumable backfill/recovery of all eligible unarchived documents."""
        q = db.query(DocumentRecord).filter(DocumentRecord.download_status == "DOWNLOADED")
        docs = q.order_by(DocumentRecord.created_at.asc()).all()

        staged = 0
        already_archived = 0
        local_only = 0
        failed = 0
        skipped_missing_file = 0

        for doc in docs:
            if limit is not None and (staged + local_only + failed) >= limit:
                break
            if not doc.file_path or not Path(doc.file_path).exists():
                skipped_missing_file += 1
                continue
            if doc.archive_status in ("STAGED_IN_SYNC_FOLDER", "CLOUD_CONFIRMED") and doc.archive_path and Path(doc.archive_path).exists():
                already_archived += 1
                continue
            rec = self.ensure_document_archived(doc, db)
            if rec is None:
                continue
            if rec.status == "STAGED_IN_SYNC_FOLDER":
                staged += 1
            elif rec.status == "LOCAL_CREATED":
                local_only += 1
            else:
                failed += 1

        return {
            "staged": staged,
            "already_archived": already_archived,
            "local_only": local_only,
            "failed": failed,
            "skipped_missing_file": skipped_missing_file,
        }

    def get_archive_summary(self, db: Session) -> Dict[str, Any]:
        usage = self.get_storage_usage()
        total_records = db.query(ArchiveRecordModel).count()
        by_status = {}
        for st in ["LOCAL_CREATED", "QUEUED", "STAGED_IN_SYNC_FOLDER", "SYNC_UNKNOWN", "CLOUD_CONFIRMED", "FAILED"]:
            by_status[st] = db.query(ArchiveRecordModel).filter(ArchiveRecordModel.status == st).count()

        downloaded_docs = db.query(DocumentRecord).filter(DocumentRecord.download_status == "DOWNLOADED").all()
        eligible_with_file = sum(1 for d in downloaded_docs if d.file_path and Path(d.file_path).exists())
        docs_staged = sum(
            1 for d in downloaded_docs
            if d.archive_status in ("STAGED_IN_SYNC_FOLDER", "CLOUD_CONFIRMED")
            and d.file_path and Path(d.file_path).exists()
        )
        docs_pending_archive = max(0, eligible_with_file - docs_staged)

        recent = (
            db.query(ArchiveRecordModel)
            .order_by(ArchiveRecordModel.created_at.desc())
            .limit(15)
            .all()
        )
        recent_errors = (
            db.query(ArchiveRecordModel)
            .filter(ArchiveRecordModel.status == "FAILED", ArchiveRecordModel.error_message.isnot(None))
            .order_by(ArchiveRecordModel.created_at.desc())
            .limit(5)
            .all()
        )
        last_ok = (
            db.query(ArchiveRecordModel)
            .filter(ArchiveRecordModel.archived_at.isnot(None))
            .order_by(ArchiveRecordModel.archived_at.desc())
            .first()
        )
        return {
            "storage": usage,
            "documents_eligible": eligible_with_file,
            "documents_staged": docs_staged,
            "documents_pending_archive": docs_pending_archive,
            "total_archive_records": total_records,
            "by_status": by_status,
            "last_successful_archive": last_ok.archived_at.isoformat() if last_ok and last_ok.archived_at else None,
            "recent_errors": [
                {
                    "id": e.id,
                    "local_path": e.local_path,
                    "error_message": e.error_message,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in recent_errors
            ],
            "recent_records": [
                {
                    "id": r.id,
                    "artifact_type": r.artifact_type,
                    "archive_relative_path": r.archive_relative_path,
                    "status": r.status,
                    "file_size": r.file_size,
                    "sha256_prefix": r.sha256_checksum[:12],
                    "archived_at": r.archived_at.isoformat() if r.archived_at else None,
                }
                for r in recent
            ],
        }


archive_manager = ArchiveManager()
