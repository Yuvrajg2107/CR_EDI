"""Hardened Document Acquisition, SSRF Defense, Integrity Verification, and Text Persistence Pipeline."""

import uuid
from pathlib import Path
from typing import Optional
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging_config import logger
from app.core.security import safe_file_path, validate_public_http_url
from app.document_processing.extractors import (
    DocumentExtractor,
    ExtractedDocumentContent,
    compute_sha256,
)
from app.models.database import DocumentRecord, utcnow
from app.storage.temp_storage import temp_storage


class DocumentPipeline:
    """Manages safe document acquisition, checksum deduplication, full-text extraction, and storage budgets."""

    ALLOWED_EXTENSIONS = {".pdf", ".html", ".htm", ".json", ".csv", ".txt", ".xml"}

    def __init__(self, storage_dir: Optional[str] = None, cache_dir: Optional[str] = None):
        self.storage_dir = Path(storage_dir or settings.DOCUMENT_STORAGE_PATH)
        self.cache_dir = Path(cache_dir or settings.CACHE_STORAGE_PATH)
        try:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def get_local_storage_bytes(self) -> int:
        total = 0
        for d in (self.storage_dir, self.cache_dir):
            if d.exists():
                total += sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        return total

    def within_storage_budget(self) -> bool:
        budget_bytes = int(settings.PROJECT_STORAGE_BUDGET_GB * 1024 * 1024 * 1024)
        return self.get_local_storage_bytes() < budget_bytes

    def download_and_store(
        self,
        url: str,
        title: str,
        source_name: str,
        source_category: str,
        db: Session,
        authors: Optional[str] = None,
        year: Optional[int] = None,
        external_id: Optional[str] = None,
        license_str: str = "Open",
    ) -> Optional[DocumentRecord]:
        """
        Validate URL (SSRF protection), download within size/storage budgets,
        verify file integrity, deduplicate via SHA-256, and extract readable text.
        """
        try:
            safe_url = validate_public_http_url(url, resolve_dns=True)
        except ValueError as sec_err:
            logger.warning(f"Blocked document download URL '{url}': {sec_err}")
            return None

        if not self.within_storage_budget():
            logger.warning("Project storage budget reached; skipping new document download.")
            return None

        try:
            logger.info(f"Downloading permitted document: {title[:80]} from {safe_url}")
            headers = {"User-Agent": settings.HTTP_USER_AGENT}

            with httpx.Client(
                timeout=settings.HTTP_REQUEST_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers=headers,
            ) as client:
                with client.stream("GET", safe_url) as resp:
                    if resp.status_code != 200:
                        logger.warning(f"Download returned HTTP {resp.status_code} for {safe_url}")
                        return None

                    # Re-validate final redirected URL against SSRF
                    validate_public_http_url(str(resp.url), resolve_dns=True)

                    cl_hdr = resp.headers.get("content-length")
                    content_length = int(cl_hdr) if cl_hdr and cl_hdr.isdigit() else 0
                    if content_length > settings.MAX_DOWNLOAD_SIZE_BYTES:
                        logger.warning(
                            f"File size {content_length} exceeds ceiling ({settings.MAX_DOWNLOAD_SIZE_BYTES})"
                        )
                        return None

                    content_type = resp.headers.get("content-type", "").lower()
                    ext = ".pdf"
                    if "html" in content_type:
                        ext = ".html"
                    elif "json" in content_type:
                        ext = ".json"
                    elif "xml" in content_type:
                        ext = ".xml"
                    elif "csv" in content_type:
                        ext = ".csv"
                    elif "text/plain" in content_type:
                        ext = ".txt"

                    filename = f"{uuid.uuid4().hex[:12]}_doc{ext}"
                    local_path = safe_file_path(str(self.storage_dir), filename)

                    downloaded_bytes = 0
                    first_chunk = b""
                    with open(local_path, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=16384):
                            if not first_chunk:
                                first_chunk = chunk[:16]
                            downloaded_bytes += len(chunk)
                            if downloaded_bytes > settings.MAX_DOWNLOAD_SIZE_BYTES:
                                f.close()
                                local_path.unlink(missing_ok=True)
                                logger.warning("Download aborted: exceeded MAX_DOWNLOAD_SIZE_BYTES.")
                                return None
                            f.write(chunk)

            if downloaded_bytes == 0:
                local_path.unlink(missing_ok=True)
                return None

            # Verify PDF magic bytes if saved as PDF
            if ext == ".pdf" and not first_chunk.lstrip().startswith(b"%PDF-"):
                logger.warning(f"Downloaded file from {safe_url} claimed PDF/binary but lacks %PDF- header; quarantining.")
                local_path.unlink(missing_ok=True)
                return None

            checksum = compute_sha256(local_path)
            existing = db.query(DocumentRecord).filter(DocumentRecord.checksum == checksum).first()
            if existing:
                logger.info(f"Duplicate document detected (SHA-256: {checksum[:10]}). Reusing existing record.")
                local_path.unlink(missing_ok=True)
                return existing

            extracted = self.process_file(local_path)
            doc_id = str(uuid.uuid4())
            full_text_path = safe_file_path(str(self.cache_dir), f"{doc_id}_fulltext.txt")
            if extracted and extracted.text:
                full_text_path.write_text(extracted.text, encoding="utf-8", errors="ignore")

            doc_record = DocumentRecord(
                id=doc_id,
                title=title[:500],
                authors=authors,
                year=year,
                doi=external_id if (external_id and "10." in external_id) else None,
                external_id=external_id,
                source_category=source_category,
                source_name=source_name,
                url=safe_url[:1000],
                file_path=str(local_path),
                file_size=downloaded_bytes,
                checksum=checksum,
                mime_type=content_type or "application/octet-stream",
                open_access_status="OPEN_ACCESS",
                license=license_str,
                download_status="DOWNLOADED",
                processing_status="PROCESSED" if extracted and extracted.text else "NEEDS_REVIEW",
                extraction_status="PENDING",
                validation_status="PENDING",
                archive_status="TEMP_PENDING",
                lifecycle_status="DOWNLOADED",
                retrieval_date=utcnow(),
                full_text_path=str(full_text_path) if full_text_path.exists() else None,
                extracted_text_preview=extracted.text[:2000] if extracted else None,
            )
            db.add(doc_record)
            db.commit()
            db.refresh(doc_record)
            try:
                temp_storage.upload_temp_document(doc_record, local_path, db)
            except Exception as upload_exc:
                logger.warning(f"Temporary Supabase upload deferred for {doc_record.id}: {upload_exc}")
                doc_record.lifecycle_status = "TEMP_UPLOAD_PENDING"
                db.commit()
            return doc_record

        except Exception as exc:
            logger.error(f"Failed to acquire document from {url}: {exc}")
            return None

    def process_file(self, file_path: Path) -> ExtractedDocumentContent:
        suffix = file_path.suffix.lower()
        if suffix == ".pdf":
            return DocumentExtractor.extract_from_pdf(file_path)
        if suffix in [".htm", ".html", ".xml"]:
            return DocumentExtractor.extract_from_html(file_path)
        if suffix == ".json":
            return DocumentExtractor.extract_from_json(file_path)
        if suffix == ".csv":
            return DocumentExtractor.extract_from_csv(file_path)
        return DocumentExtractor.extract_from_txt(file_path)


document_pipeline = DocumentPipeline()
