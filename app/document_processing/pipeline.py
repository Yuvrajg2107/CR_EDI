"""Document Acquisition and Processing Pipeline."""

import os
import uuid
from pathlib import Path
from typing import Optional, Tuple
import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import safe_file_path
from app.core.logging_config import logger
from app.models.database import DocumentRecord
from app.document_processing.extractors import DocumentExtractor, compute_sha256, ExtractedDocumentContent


class DocumentPipeline:
    """Manages document acquisition, integrity verification, extraction, and persistence."""
    
    def __init__(self, storage_dir: Optional[str] = None):
        self.storage_dir = Path(storage_dir or settings.DOCUMENT_STORAGE_PATH)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def download_and_store(
        self,
        url: str,
        title: str,
        source_name: str,
        source_category: str,
        db: Session
    ) -> Optional[DocumentRecord]:
        """
        Download document from permitted public URL, check duplicate checksum,
        and register document record.
        """
        try:
            logger.info(f"Downloading permitted document: {title} from {url}")
            headers = {"User-Agent": settings.HTTP_USER_AGENT}
            
            with httpx.Client(timeout=settings.HTTP_REQUEST_TIMEOUT_SECONDS, follow_redirects=True, headers=headers) as client:
                with client.stream("GET", url) as resp:
                    if resp.status_code != 200:
                        logger.warning(f"Download returned HTTP {resp.status_code} for {url}")
                        return None
                        
                    content_length = int(resp.headers.get("content-length", 0))
                    if content_length > settings.MAX_DOWNLOAD_SIZE_BYTES:
                        logger.warning(f"File size {content_length} exceeds ceiling ({settings.MAX_DOWNLOAD_SIZE_BYTES})")
                        return None
                        
                    # Infer extension
                    ext = ".pdf"
                    content_type = resp.headers.get("content-type", "").lower()
                    if "html" in content_type:
                        ext = ".html"
                    elif "json" in content_type:
                        ext = ".json"
                    elif "xml" in content_type:
                        ext = ".xml"
                        
                    filename = f"{uuid.uuid4().hex[:12]}_{safe_file_path(str(self.storage_dir), 'doc').stem}{ext}"
                    local_path = self.storage_dir / filename
                    
                    downloaded_bytes = 0
                    with open(local_path, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=16384):
                            downloaded_bytes += len(chunk)
                            if downloaded_bytes > settings.MAX_DOWNLOAD_SIZE_BYTES:
                                f.close()
                                local_path.unlink(missing_ok=True)
                                logger.warning(f"Download truncated - exceeded size limit")
                                return None
                            f.write(chunk)
                            
            # Compute checksum
            checksum = compute_sha256(local_path)
            
            # Check duplicate
            existing = db.query(DocumentRecord).filter(DocumentRecord.checksum == checksum).first()
            if existing:
                logger.info(f"Document duplicate detected (checksum: {checksum[:8]}). Reusing existing record.")
                local_path.unlink(missing_ok=True)
                return existing

            # Process content
            extracted = self.process_file(local_path)
            
            doc_record = DocumentRecord(
                title=title[:500],
                source_category=source_category,
                source_name=source_name,
                url=url[:1000],
                file_path=str(local_path),
                file_size=downloaded_bytes,
                checksum=checksum,
                mime_type=content_type or "application/octet-stream",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="PENDING",
                extracted_text_preview=extracted.text[:1500] if extracted else None
            )
            db.add(doc_record)
            db.commit()
            db.refresh(doc_record)
            return doc_record

        except Exception as e:
            logger.error(f"Failed to acquire document from {url}: {e}")
            return None

    def process_file(self, file_path: Path) -> ExtractedDocumentContent:
        """Parse local document according to its file extension."""
        suffix = file_path.suffix.lower()
        if suffix == ".pdf":
            return DocumentExtractor.extract_from_pdf(file_path)
        elif suffix in [".htm", ".html"]:
            return DocumentExtractor.extract_from_html(file_path)
        elif suffix == ".json":
            return DocumentExtractor.extract_from_json(file_path)
        elif suffix == ".csv":
            return DocumentExtractor.extract_from_csv(file_path)
        else:
            return DocumentExtractor.extract_from_txt(file_path)


document_pipeline = DocumentPipeline()
