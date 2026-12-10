"""Mandatory Deletion Safety Gate & Transactional-Outbox Temporary Document Cleanup."""

from __future__ import annotations

import datetime
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, settings
from app.core.logging_config import logger
from app.models.database import (
    DocumentCleanupJobModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    ProcessingJobModel,
    StorageUsageEventModel,
    utcnow,
)
from app.storage.temp_storage import temp_storage


class SafeCleanupManager:
    """
    Enforces the 17-condition deletion safety gate before removing any temporary
    source document from Supabase Storage or local processing directories.
    """

    ALLOWED_SUBDIRS = ("storage/temp", "storage/documents", "storage/cache")

    def _is_safe_allowlisted_path(self, file_path: Path) -> bool:
        try:
            if file_path.is_symlink():
                return False
            resolved = file_path.resolve()
            base = BASE_DIR.resolve()
            rel = resolved.relative_to(base).as_posix()
            return any(rel.startswith(sub + "/") for sub in self.ALLOWED_SUBDIRS)
        except Exception:
            return False

    def evaluate_document_cleanup(self, db: Session, doc: DocumentRecord) -> Dict[str, Any]:
        """Verify all deletion safety gate conditions before authorizing cleanup."""
        reasons: List[str] = []

        if doc.download_status not in ("DOWNLOADED", "METADATA_ONLY"):
            reasons.append(f"Download not completed ({doc.download_status}).")
        if doc.download_status == "DOWNLOADED" and not doc.checksum:
            reasons.append("Missing SHA-256 checksum for downloaded document.")
        if doc.processing_status != "PROCESSED":
            reasons.append(f"Preprocessing not completed ({doc.processing_status}).")
        if doc.extraction_status != "EXTRACTED":
            reasons.append(f"Extraction not completed ({doc.extraction_status}).")

        if doc.temp_storage_key and not doc.temp_uploaded_at:
            reasons.append("Temporary upload timestamp missing; upload verification incomplete.")

        # Verify durable knowledge & evidence persistence
        evidence = EvidenceRecordModel
        groups = (
            (ExtractedEntityModel, evidence.entity_id, "entities"),
            (ExtractedPropertyModel, evidence.property_id, "properties"),
            (ExtractedRelationshipModel, evidence.relationship_id, "relationships"),
            (MathematicalModelModel, evidence.model_id, "models"),
        )
        total_claims = 0
        for model, link, label in groups:
            claims = db.query(model.id).filter(model.document_id == doc.id)
            count = claims.count()
            total_claims += count
            if not count or not settings.REQUIRE_EVIDENCE_PERSISTENCE_BEFORE_DELETE:
                continue
            passage = select(evidence.id).where(
                link == model.id, evidence.document_id == doc.id,
                func.length(func.trim(evidence.supporting_passage)) > 0,
                evidence.is_heuristic_generated.is_not(True),
            )
            if model is ExtractedEntityModel:
                passage = passage.where(evidence.property_id.is_(None))
            missing = claims.filter(~passage.exists()).count()
            if missing:
                reasons.append(f"Supporting evidence passages missing for {missing} of {count} {label}.")

        if total_claims == 0 and doc.validation_status != "NO_RELEVANT_CONTENT_REVIEWED":
            reasons.append("No structured knowledge committed and not marked NO_RELEVANT_CONTENT_REVIEWED.")

        if not doc.title or not doc.source_name or not doc.source_category:
            reasons.append("Required source metadata missing.")

        active_jobs = (
            db.query(ProcessingJobModel)
            .filter(
                ProcessingJobModel.document_id == doc.id,
                ProcessingJobModel.status.in_(
                    ["PENDING", "QUEUED", "RUNNING", "PAUSED", "WAITING_FOR_CONFIGURATION",
                     "WAITING_FOR_QUOTA", "WAITING_FOR_NETWORK", "WAITING_FOR_REVIEW"]
                ),
            )
            .count()
        )
        if active_jobs > 0:
            reasons.append(f"{active_jobs} active/pending job(s) still reference this document.")

        if settings.REQUIRE_SOURCE_REVIEW_RELEASE_BEFORE_DELETE and (
            not doc.source_review_released or doc.source_review_released_by == "evidence_persistence_gate"
        ):
            reasons.append("Source-review release not yet recorded.")

        has_remote = bool(doc.temp_storage_key and doc.temp_deleted_at is None)
        has_local = bool(doc.file_path and Path(doc.file_path).exists() and self._is_safe_allowlisted_path(Path(doc.file_path)))
        has_cache_txt = bool(
            doc.full_text_path and Path(doc.full_text_path).exists() and self._is_safe_allowlisted_path(Path(doc.full_text_path))
        )
        if not (has_remote or has_local or has_cache_txt):
            reasons.append("No active temporary remote object or local processing file to clean up.")

        return {
            "eligible": len(reasons) == 0,
            "document_id": doc.id,
            "has_remote": has_remote,
            "has_local": has_local or has_cache_txt,
            "temp_storage_bucket": doc.temp_storage_bucket,
            "temp_storage_key": doc.temp_storage_key,
            "reasons": reasons,
        }

    def enqueue_cleanup(self, db: Session, doc: DocumentRecord) -> Optional[DocumentCleanupJobModel]:
        """Durably record a cleanup outbox job if the document passes the safety gate."""
        ev = self.evaluate_document_cleanup(db, doc)
        if not ev["eligible"]:
            return None

        existing = (
            db.query(DocumentCleanupJobModel)
            .filter(
                DocumentCleanupJobModel.document_id == doc.id,
                DocumentCleanupJobModel.status.in_(["CLEANUP_PENDING", "CLEANUP_RUNNING"]),
            )
            .first()
        )
        if existing:
            return existing

        job = DocumentCleanupJobModel(
            document_id=doc.id,
            bucket_name=doc.temp_storage_bucket or settings.SUPABASE_TEMP_STORAGE_BUCKET,
            object_key=doc.temp_storage_key or "",
            local_file_path=doc.file_path,
            status="CLEANUP_PENDING",
            worker_id=settings.get_persistent_worker_id(),
        )
        doc.lifecycle_status = "CLEANUP_PENDING"
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    def execute_cleanup_job(self, db: Session, job: DocumentCleanupJobModel) -> Dict[str, Any]:
        """Execute a single cleanup outbox job with idempotent remote + local deletion."""
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == job.document_id).first()
        if not doc:
            job.status = "COMPLETED"
            job.completed_at = utcnow()
            db.commit()
            return {"status": "COMPLETED", "note": "Document record already absent."}

        ev = self.evaluate_document_cleanup(db, doc)
        if not ev["eligible"]:
            job.status = "CLEANUP_FAILED"
            job.last_error = "; ".join(ev["reasons"])
            db.commit()
            return {"status": "BLOCKED", "reasons": ev["reasons"]}

        # Verify ownership of object key
        if job.object_key and (job.object_key != doc.temp_storage_key or job.bucket_name != doc.temp_storage_bucket):
            job.status = "CLEANUP_FAILED"
            job.last_error = "Object key mismatch against document record."
            db.commit()
            return {"status": "FAILED", "error": job.last_error}

        job.status = "CLEANUP_RUNNING"
        job.attempt_count = (job.attempt_count or 0) + 1
        db.commit()

        reclaimed_remote = 0
        reclaimed_local = 0
        try:
            if settings.DELETE_TEMP_DOCUMENTS_AFTER_VERIFICATION and job.object_key and doc.temp_deleted_at is None:
                deletion = temp_storage.delete_temp_document(job.bucket_name, job.object_key)
                if not deletion.get("verified_absent"):
                    raise RuntimeError("Supabase Storage did not confirm the object is absent.")
                reclaimed_remote = int(doc.file_size or 0)
                doc.temp_deleted_at = utcnow()
                db.add(
                    StorageUsageEventModel(
                        document_id=doc.id,
                        worker_id=settings.get_persistent_worker_id(),
                        event_type="DELETE_REMOTE",
                        bucket_name=job.bucket_name,
                        object_key=job.object_key,
                        bytes_delta=-reclaimed_remote,
                    )
                )

            if settings.DELETE_LOCAL_TEMP_FILES:
                for path_attr in ("file_path", "full_text_path"):
                    raw_path = getattr(doc, path_attr, None)
                    if raw_path:
                        fp = Path(raw_path)
                        if fp.exists() and self._is_safe_allowlisted_path(fp):
                            sz = fp.stat().st_size
                            os.remove(fp)
                            reclaimed_local += sz
                        setattr(doc, path_attr, None)
                if reclaimed_local > 0:
                    doc.local_deleted_at = utcnow()
                    db.add(
                        StorageUsageEventModel(
                            document_id=doc.id,
                            worker_id=settings.get_persistent_worker_id(),
                            event_type="DELETE_LOCAL",
                            bytes_delta=-reclaimed_local,
                        )
                    )

            doc.lifecycle_status = "TEMP_DOCUMENT_DELETED"
            doc.archive_status = "SOURCE_FILE_REMOVED_AFTER_PROCESSING"
            doc.cleanup_error = None
            job.status = "COMPLETED"
            job.bytes_reclaimed_remote = reclaimed_remote
            job.bytes_reclaimed_local = reclaimed_local
            job.completed_at = utcnow()
            job.last_error = None
            db.commit()
            return {
                "status": "COMPLETED",
                "document_id": doc.id,
                "reclaimed_remote_bytes": reclaimed_remote,
                "reclaimed_local_bytes": reclaimed_local,
            }
        except Exception as exc:
            backoff_seconds = min(3600, 30 * (2 ** min(job.attempt_count, 6)))
            job.status = "CLEANUP_FAILED" if job.attempt_count >= job.max_attempts else "CLEANUP_PENDING"
            job.last_error = str(exc)
            job.next_retry_at = utcnow() + datetime.timedelta(seconds=backoff_seconds)
            doc.cleanup_error = str(exc)
            doc.cleanup_attempts = (doc.cleanup_attempts or 0) + 1
            doc.lifecycle_status = "CLEANUP_FAILED" if job.status == "CLEANUP_FAILED" else "CLEANUP_PENDING"
            db.commit()
            logger.warning(f"Temporary document cleanup failed for {doc.id}: {exc}")
            return {"status": job.status, "error": str(exc)}

    def run_cleanup(self, db: Session, dry_run: bool = False) -> Dict[str, Any]:
        """Evaluate eligible documents, enqueue cleanup jobs, and execute pending outbox items."""
        docs = (
            db.query(DocumentRecord)
            .filter(
                DocumentRecord.temp_deleted_at.is_(None),
                DocumentRecord.lifecycle_status != "LEGACY_MIGRATED",
                (
                    DocumentRecord.temp_storage_key.isnot(None)
                    | DocumentRecord.file_path.isnot(None)
                    | DocumentRecord.full_text_path.isnot(None)
                ),
            )
            .all()
        )
        eligible_items: List[Dict[str, Any]] = []
        blocked_count = 0
        deleted_count = 0
        failed_count = 0
        freed_bytes = 0

        for doc in docs:
            ev = self.evaluate_document_cleanup(db, doc)
            if ev["eligible"]:
                eligible_items.append(ev)
                if not dry_run:
                    job = self.enqueue_cleanup(db, doc)
                    if job:
                        res = self.execute_cleanup_job(db, job)
                        if res["status"] == "COMPLETED":
                            deleted_count += 1
                            freed_bytes += res.get("reclaimed_remote_bytes", 0) + res.get("reclaimed_local_bytes", 0)
                        else:
                            failed_count += 1
            else:
                blocked_count += 1

        # Also retry any due pending cleanup jobs
        if not dry_run:
            now = utcnow()
            due_jobs = (
                db.query(DocumentCleanupJobModel)
                .filter(
                    DocumentCleanupJobModel.status == "CLEANUP_PENDING",
                    (DocumentCleanupJobModel.next_retry_at.is_(None)) | (DocumentCleanupJobModel.next_retry_at <= now),
                )
                .all()
            )
            for job in due_jobs:
                res = self.execute_cleanup_job(db, job)
                if res["status"] == "COMPLETED":
                    deleted_count += 1
                    freed_bytes += res.get("reclaimed_remote_bytes", 0) + res.get("reclaimed_local_bytes", 0)
                elif res["status"] != "BLOCKED":
                    failed_count += 1

        return {
            "dry_run": dry_run,
            "eligible_count": len(eligible_items),
            "blocked_count": blocked_count,
            "deleted_count": deleted_count,
            "failed_count": failed_count,
            "freed_bytes": freed_bytes,
            "eligible_items": eligible_items[:25],
        }


cleanup_manager = SafeCleanupManager()
