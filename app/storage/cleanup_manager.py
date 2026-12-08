"""Phase 13: Safe Temporary Raw Data Cleanup Manager (Fail-Closed & Audit-Preserving)."""

import os
from pathlib import Path
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, settings
from app.core.logging_config import logger
from app.models.database import (
    DocumentRecord,
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    ProcessingJobModel,
)


class SafeCleanupManager:
    """
    Safely cleans eligible temporary local files ONLY when all scientific, archive,
    and active-task prerequisites are verified. Disabled by default unless explicitly authorized.
    """

    ALLOWED_SUBDIRS = ("storage/documents", "storage/cache")

    def _is_safe_allowlisted_path(self, file_path: Path) -> bool:
        try:
            if file_path.is_symlink():
                return False
            resolved = file_path.resolve()
            base = BASE_DIR.resolve()
            rel = resolved.relative_to(base).as_posix()
            return any(rel.startswith(sub) for sub in self.ALLOWED_SUBDIRS)
        except Exception:
            return False

    def evaluate_document_cleanup(self, db: Session, doc: DocumentRecord) -> Dict[str, Any]:
        reasons: List[str] = []
        if not doc.file_path:
            return {"eligible": False, "reasons": ["No local file_path."]}
        fp = Path(doc.file_path)
        if not fp.exists():
            return {"eligible": False, "reasons": ["Local file already absent."]}
        if not self._is_safe_allowlisted_path(fp):
            return {"eligible": False, "reasons": ["Path outside allowlisted temporary storage or symlink detected."]}

        if doc.extraction_status != "EXTRACTED":
            reasons.append(f"Extraction not complete ({doc.extraction_status}).")
        if doc.archive_status not in ("REMOTE_VERIFIED", "CLOUD_CONFIRMED"):
            reasons.append(f"Remote archive not verified ({doc.archive_status}).")

        pending_entities = (
            db.query(ExtractedEntityModel)
            .filter(ExtractedEntityModel.document_id == doc.id, ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
            .count()
        )
        if pending_entities > 0:
            reasons.append(f"{pending_entities} extracted entities still awaiting human review.")

        active_jobs = (
            db.query(ProcessingJobModel)
            .filter(
                ProcessingJobModel.document_id == doc.id,
                ProcessingJobModel.status.in_(["PENDING", "RUNNING", "WAITING_FOR_QUOTA", "WAITING_FOR_NETWORK"]),
            )
            .count()
        )
        if active_jobs > 0:
            reasons.append(f"{active_jobs} active/pending job(s) reference this document.")

        return {
            "eligible": len(reasons) == 0,
            "document_id": doc.id,
            "file_path": str(fp),
            "size_bytes": fp.stat().st_size,
            "reasons": reasons,
        }

    def run_cleanup(self, db: Session, dry_run: bool = True) -> Dict[str, Any]:
        """
        Inspect or delete eligible temporary document files.
        Never deletes anything if ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD is False or dry_run is True.
        """
        docs = db.query(DocumentRecord).filter(DocumentRecord.file_path.isnot(None)).all()
        eligible_items: List[Dict[str, Any]] = []
        blocked_count = 0
        deleted_count = 0
        freed_bytes = 0

        for doc in docs:
            ev = self.evaluate_document_cleanup(db, doc)
            if ev["eligible"]:
                eligible_items.append(ev)
                if not dry_run and settings.ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD:
                    try:
                        os.remove(ev["file_path"])
                        doc.file_path = None
                        deleted_count += 1
                        freed_bytes += ev["size_bytes"]
                    except Exception as exc:
                        logger.warning(f"Cleanup skipped {ev['file_path']}: {exc}")
            else:
                blocked_count += 1

        if deleted_count > 0:
            db.commit()

        return {
            "dry_run": dry_run or not settings.ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD,
            "auto_delete_enabled": settings.ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD,
            "eligible_count": len(eligible_items),
            "blocked_count": blocked_count,
            "deleted_count": deleted_count,
            "freed_bytes": freed_bytes,
            "eligible_items": eligible_items[:25],
        }


cleanup_manager = SafeCleanupManager()
