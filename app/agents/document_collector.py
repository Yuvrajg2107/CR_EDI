"""Agent 5.5: Document Collection Agent (deterministic retrieval, backpressure, and dedup)."""

import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging_config import logger
from app.document_processing.pipeline import document_pipeline
from app.models.database import DocumentRecord, utcnow
from app.sources.base import SearchResultItem
from app.storage.archive_manager import archive_manager


class DocumentCollectionAgent:
    """
    Deterministic Python retrieval service enforcing backpressure, content hashing,
    duplicate detection, and safe storage prior to AI extraction.
    """

    role = "document_collection_agent"

    def check_backpressure(self, db: Session) -> Dict[str, Any]:
        pending_count = (
            db.query(DocumentRecord)
            .filter(DocumentRecord.extraction_status.in_(["PENDING", "QUEUED"]))
            .count()
        )
        day_ago = utcnow() - datetime.timedelta(hours=24)
        daily_count = db.query(DocumentRecord).filter(DocumentRecord.created_at >= day_ago).count()

        blocked_reasons: List[str] = []
        if pending_count >= settings.MAX_PENDING_DOCUMENTS:
            blocked_reasons.append(
                f"Pending extraction queue full ({pending_count}/{settings.MAX_PENDING_DOCUMENTS})."
            )
        if daily_count >= settings.MAX_DOCUMENTS_PER_DAY:
            blocked_reasons.append(
                f"Daily document collection cap reached ({daily_count}/{settings.MAX_DOCUMENTS_PER_DAY})."
            )

        return {
            "allowed": len(blocked_reasons) == 0,
            "pending_documents": pending_count,
            "daily_documents": daily_count,
            "reasons": blocked_reasons,
        }

    def collect_documents(
        self,
        candidates: List[Dict[str, Any]],
        db: Session,
        max_docs: Optional[int] = None,
    ) -> List[DocumentRecord]:
        limit = min(max_docs or settings.MAX_DOCUMENTS_PER_TASK, settings.MAX_DOCUMENTS_PER_TASK)
        collected: List[DocumentRecord] = []

        for cand in candidates:
            if len(collected) >= limit:
                break
            bp = self.check_backpressure(db)
            if not bp["allowed"]:
                logger.warning(f"DocumentCollectionAgent backpressure triggered: {bp['reasons']}")
                break

            item: SearchResultItem = cand["item"]
            doc_record: Optional[DocumentRecord] = None

            if item.download_url:
                doc_record = document_pipeline.download_and_store(
                    url=item.download_url,
                    title=item.title,
                    source_name=item.source_name,
                    source_category=item.source_category.value,
                    db=db,
                    authors=item.authors,
                    year=item.year,
                    external_id=item.identifier,
                    license_str=item.license,
                )

            if not doc_record:
                # Store metadata-only record accurately without claiming full text
                existing = None
                if item.url:
                    existing = db.query(DocumentRecord).filter(DocumentRecord.url == item.url).first()
                if existing:
                    doc_record = existing
                    archive_manager.ensure_document_archived(doc_record, db)
                else:
                    doc_record = DocumentRecord(
                        title=item.title[:500],
                        authors=item.authors,
                        year=item.year,
                        doi=item.identifier if (item.identifier and "10." in item.identifier) else None,
                        external_id=item.identifier,
                        source_category=item.source_category.value,
                        source_name=item.source_name,
                        url=item.url or item.download_url,
                        open_access_status="OPEN_ACCESS" if item.open_access else "METADATA_ONLY",
                        license=item.license,
                        download_status="METADATA_ONLY",
                        processing_status="PROCESSED",
                        extraction_status="PENDING",
                        validation_status="PENDING",
                        retrieval_date=utcnow(),
                        extracted_text_preview=(item.abstract or item.title)[:2000],
                    )
                    db.add(doc_record)
                    db.commit()
                    db.refresh(doc_record)

            if doc_record:
                collected.append(doc_record)

        return collected


document_collection_agent = DocumentCollectionAgent()

