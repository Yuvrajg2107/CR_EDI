"""Temporary Supabase Object Storage Service for Processing Source Documents.

Documents uploaded here are strictly temporary processing inputs and are
automatically deleted after verified knowledge extraction, evidence persistence,
and source-review release. Never uses Google Drive or public URLs.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import logger
from app.document_processing.extractors import compute_sha256
from app.models.database import (
    DocumentCleanupJobModel,
    DocumentRecord,
    StorageUsageEventModel,
    utcnow,
)

ALLOWED_TEMP_EXTENSIONS = {".pdf", ".html", ".htm", ".txt", ".csv", ".json", ".xml", ".docx"}
ALLOWED_TEMP_MIME_TYPES = {
    "application/pdf",
    "text/html",
    "text/plain",
    "text/csv",
    "application/json",
    "application/xml",
    "text/xml",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class TempStorageService:
    """Manages private temporary document objects in Supabase Storage."""

    def __init__(self):
        self._client = None

    @property
    def bucket_name(self) -> str:
        return settings.SUPABASE_TEMP_STORAGE_BUCKET

    @property
    def is_configured(self) -> bool:
        return bool(
            settings.SUPABASE_TEMP_STORAGE_ENABLED
            and settings.SUPABASE_URL
            and settings.SUPABASE_SERVICE_ROLE_KEY
        )

    def _get_client(self):
        if not self.is_configured:
            return None
        if self._client is None:
            from supabase import create_client

            self._client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
        return self._client

    @staticmethod
    def build_object_key(document_id: str, checksum: str, extension: str) -> str:
        ext = extension if extension.startswith(".") else f".{extension}"
        return f"research/{document_id}/{checksum}{ext.lower()}"

    @staticmethod
    def validate_upload_candidate(local_file: Path, mime_type: Optional[str] = None) -> Dict[str, Any]:
        if not local_file.exists() or not local_file.is_file():
            raise FileNotFoundError(f"Local file does not exist: {local_file}")
        ext = local_file.suffix.lower()
        if ext not in ALLOWED_TEMP_EXTENSIONS:
            raise ValueError(f"Unsupported temporary document extension '{ext}'.")
        size = local_file.stat().st_size
        if size <= 0:
            raise ValueError("Cannot upload empty file.")
        max_bytes = min(settings.MAX_DOWNLOAD_SIZE_BYTES, 50 * 1024 * 1024)
        if size > max_bytes:
            raise ValueError(f"File size ({size} bytes) exceeds allowed limit ({max_bytes} bytes).")
        inferred_mime = (mime_type or mimetypes.guess_type(str(local_file))[0] or "application/octet-stream").split(";")[0].strip().lower()
        if inferred_mime not in ALLOWED_TEMP_MIME_TYPES:
            # Map .htm/.html or fallback by extension
            ext_map = {
                ".pdf": "application/pdf",
                ".html": "text/html",
                ".htm": "text/html",
                ".txt": "text/plain",
                ".csv": "text/csv",
                ".json": "application/json",
                ".xml": "application/xml",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            }
            inferred_mime = ext_map.get(ext, inferred_mime)
        if inferred_mime not in ALLOWED_TEMP_MIME_TYPES:
            raise ValueError(f"Unsupported MIME type '{inferred_mime}'.")
        checksum = compute_sha256(local_file)
        return {"size": size, "ext": ext, "mime_type": inferred_mime, "checksum": checksum}

    def get_estimated_remote_bytes(self, db: Session) -> int:
        active_docs = (
            db.query(DocumentRecord)
            .filter(
                DocumentRecord.temp_storage_key.isnot(None),
                DocumentRecord.temp_deleted_at.is_(None),
            )
            .all()
        )
        return sum(int(d.file_size or 0) for d in active_docs)

    def check_quota_allowance(self, db: Session, incoming_bytes: int = 0) -> Dict[str, Any]:
        occupied = self.get_estimated_remote_bytes(db)
        quota = max(1, int(settings.SUPABASE_STORAGE_FREE_QUOTA_BYTES))
        projected_pct = ((occupied + incoming_bytes) / quota) * 100.0
        current_pct = (occupied / quota) * 100.0
        allowed = projected_pct < settings.SUPABASE_STORAGE_STOP_UPLOAD_PCT
        warning = current_pct >= settings.SUPABASE_STORAGE_WARN_PCT
        return {
            "allowed": allowed,
            "warning": warning,
            "occupied_bytes": occupied,
            "quota_bytes": quota,
            "current_pct": round(current_pct, 2),
            "projected_pct": round(projected_pct, 2),
            "warn_threshold_pct": settings.SUPABASE_STORAGE_WARN_PCT,
            "stop_threshold_pct": settings.SUPABASE_STORAGE_STOP_UPLOAD_PCT,
        }

    def object_exists(self, bucket: str, object_key: str) -> bool:
        client = self._get_client()
        if client is None:
            return False
        parent = "/".join(object_key.split("/")[:-1])
        name = object_key.split("/")[-1]
        items = client.storage.from_(bucket).list(path=parent)
        return any(item.get("name") == name for item in (items or []))

    def upload_temp_document(
        self,
        doc: DocumentRecord,
        local_file: Path,
        db: Session,
    ) -> Dict[str, Any]:
        meta = self.validate_upload_candidate(local_file, mime_type=doc.mime_type)
        quota_check = self.check_quota_allowance(db, incoming_bytes=meta["size"])
        if not quota_check["allowed"]:
            db.add(
                StorageUsageEventModel(
                    document_id=doc.id,
                    worker_id=settings.get_persistent_worker_id(),
                    event_type="QUOTA_PAUSE",
                    bucket_name=self.bucket_name,
                    bytes_delta=0,
                )
            )
            db.commit()
            raise RuntimeError(
                f"Supabase Storage upload paused at {quota_check['projected_pct']}% "
                f"(threshold {settings.SUPABASE_STORAGE_STOP_UPLOAD_PCT}%)."
            )

        object_key = self.build_object_key(doc.id, meta["checksum"], meta["ext"])
        client = self._get_client()
        if client is None:
            # Offline/test mode without live Supabase Storage credentials
            doc.temp_storage_bucket = self.bucket_name
            doc.temp_storage_key = object_key
            doc.temp_uploaded_at = utcnow()
            doc.lifecycle_status = "TEMP_STORED"
            doc.archive_status = "TEMP_STORED_OFFLINE"
            doc.checksum = doc.checksum or meta["checksum"]
            doc.file_size = doc.file_size or meta["size"]
            db.commit()
            return {"uploaded": True, "verified": False, "mode": "offline", "bucket": self.bucket_name, "key": object_key}

        data = local_file.read_bytes()
        client.storage.from_(self.bucket_name).upload(
            path=object_key,
            file=data,
            file_options={"content-type": meta["mime_type"], "upsert": "false"},
        )
        verified = self.object_exists(self.bucket_name, object_key)
        if not verified:
            raise RuntimeError(f"Uploaded temporary object could not be verified: {self.bucket_name}/{object_key}")

        doc.temp_storage_bucket = self.bucket_name
        doc.temp_storage_key = object_key
        doc.temp_uploaded_at = utcnow()
        doc.lifecycle_status = "TEMP_STORED"
        doc.archive_status = "TEMP_STORED"
        doc.checksum = doc.checksum or meta["checksum"]
        doc.file_size = doc.file_size or meta["size"]
        db.add(
            StorageUsageEventModel(
                document_id=doc.id,
                worker_id=settings.get_persistent_worker_id(),
                event_type="UPLOAD",
                bucket_name=self.bucket_name,
                object_key=object_key,
                bytes_delta=meta["size"],
            )
        )
        db.commit()
        logger.info(f"Uploaded and verified temporary source document: {self.bucket_name}/{object_key}")
        return {"uploaded": True, "verified": True, "mode": "supabase", "bucket": self.bucket_name, "key": object_key}

    def delete_temp_document(self, bucket: str, object_key: str) -> Dict[str, Any]:
        """Delete object via official Supabase Storage API and verify absence. Never runs SQL on storage.objects."""
        client = self._get_client()
        if client is None:
            return {"deleted": True, "verified_absent": False, "mode": "offline"}

        if not self.object_exists(bucket, object_key):
            return {"deleted": True, "verified_absent": True, "already_absent": True, "mode": "supabase"}

        client.storage.from_(bucket).remove([object_key])
        still_exists = self.object_exists(bucket, object_key)
        if still_exists:
            raise RuntimeError(f"Temporary object still exists after deletion: {bucket}/{object_key}")
        return {"deleted": True, "verified_absent": True, "already_absent": False, "mode": "supabase"}

    def create_signed_url(self, bucket: str, object_key: str, expires_in: int = 300) -> Optional[str]:
        client = self._get_client()
        if client is None:
            return None
        res = client.storage.from_(bucket).create_signed_url(object_key, expires_in)
        if isinstance(res, dict):
            return res.get("signedURL") or res.get("signedUrl")
        return None

    def get_storage_usage(self, db: Session) -> Dict[str, Any]:
        local_bytes = 0
        local_files = 0
        for p in (Path(settings.TEMP_STORAGE_PATH), Path(settings.DOCUMENT_STORAGE_PATH), Path(settings.CACHE_STORAGE_PATH)):
            if p.exists():
                for f in p.rglob("*"):
                    if f.is_file():
                        local_bytes += f.stat().st_size
                        local_files += 1

        quota_info = self.check_quota_allowance(db)
        active_temp = db.query(DocumentRecord).filter(
            DocumentRecord.temp_storage_key.isnot(None),
            DocumentRecord.temp_deleted_at.is_(None),
        ).count()
        pending_extraction = db.query(DocumentRecord).filter(
            DocumentRecord.extraction_status.in_(["PENDING", "QUEUED", "PROCESSING"])
        ).count()
        awaiting_release = db.query(DocumentRecord).filter(
            DocumentRecord.temp_storage_key.isnot(None),
            DocumentRecord.temp_deleted_at.is_(None),
            DocumentRecord.source_review_released == False,  # noqa: E712
        ).count()
        deleted_docs = db.query(DocumentRecord).filter(DocumentRecord.temp_deleted_at.isnot(None)).count()
        cleanup_pending = db.query(DocumentCleanupJobModel).filter(
            DocumentCleanupJobModel.status.in_(["CLEANUP_PENDING", "CLEANUP_RUNNING"])
        ).count()
        cleanup_failed = db.query(DocumentCleanupJobModel).filter(
            DocumentCleanupJobModel.status == "CLEANUP_FAILED"
        ).count()

        completed_jobs = db.query(DocumentCleanupJobModel).filter(DocumentCleanupJobModel.status == "COMPLETED").all()
        reclaimed_remote = sum(int(j.bytes_reclaimed_remote or 0) for j in completed_jobs)
        reclaimed_local = sum(int(j.bytes_reclaimed_local or 0) for j in completed_jobs)

        return {
            "storage_backend": "supabase_storage" if self.is_configured else "local_temp_only",
            "supabase_storage_configured": self.is_configured,
            "supabase_temp_bucket": self.bucket_name,
            "occupied_bytes": quota_info["occupied_bytes"],
            "occupied_mb": round(quota_info["occupied_bytes"] / (1024 * 1024), 3),
            "quota_bytes": quota_info["quota_bytes"],
            "occupied_pct": quota_info["current_pct"],
            "quota_warning": quota_info["warning"],
            "upload_paused": not quota_info["allowed"],
            "active_temp_documents": active_temp,
            "pending_extraction_documents": pending_extraction,
            "awaiting_source_release": awaiting_release,
            "cleanup_pending": cleanup_pending,
            "cleanup_failed": cleanup_failed,
            "documents_deleted": deleted_docs,
            "reclaimed_remote_bytes": reclaimed_remote,
            "reclaimed_local_bytes": reclaimed_local,
            "total_bytes_reclaimed": reclaimed_remote + reclaimed_local,
            "local_temp_bytes": local_bytes,
            "local_temp_mb": round(local_bytes / (1024 * 1024), 3),
            "local_temp_files": local_files,
            "retention_mode": settings.DOCUMENT_RETENTION_MODE,
        }


temp_storage = TempStorageService()
