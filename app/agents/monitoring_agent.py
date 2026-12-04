"""Agent 5.9: Monitoring Agent (deterministic system, quota, queue, and storage telemetry)."""

from pathlib import Path
from typing import Any, Dict
from sqlalchemy.orm import Session
from app.ai.quota_manager import quota_manager
from app.core.config import settings
from app.models.database import (
    DocumentRecord,
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    KnowledgeGapModel,
    ProcessingJobModel,
)


class MonitoringAgent:
    """Collects factual operational telemetry across workers, queues, quotas, and storage."""

    role = "monitoring_agent"

    def collect_metrics(self, db: Session) -> Dict[str, Any]:
        job_counts = {}
        for st in [
            "PENDING",
            "RUNNING",
            "WAITING_FOR_QUOTA",
            "WAITING_FOR_CONFIGURATION",
            "WAITING_FOR_NETWORK",
            "WAITING_FOR_REVIEW",
            "PAUSED",
            "COMPLETED",
            "FAILED",
            "CANCELLED",
        ]:
            job_counts[st] = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == st).count()

        pending_docs = db.query(DocumentRecord).filter(DocumentRecord.extraction_status == "PENDING").count()
        extracted_docs = db.query(DocumentRecord).filter(DocumentRecord.extraction_status == "EXTRACTED").count()
        pending_reviews = (
            db.query(ExtractedEntityModel)
            .filter(ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
            .count()
            + db.query(ExtractedRelationshipModel)
            .filter(ExtractedRelationshipModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
            .count()
        )
        open_gaps = db.query(KnowledgeGapModel).filter(KnowledgeGapModel.status == "OPEN").count()

        doc_dir = Path(settings.DOCUMENT_STORAGE_PATH)
        total_bytes = sum(f.stat().st_size for f in doc_dir.rglob("*") if f.is_file()) if doc_dir.exists() else 0

        return {
            "jobs": job_counts,
            "documents": {
                "total": db.query(DocumentRecord).count(),
                "pending_extraction": pending_docs,
                "extracted": extracted_docs,
            },
            "review_queue_count": pending_reviews,
            "open_knowledge_gaps": open_gaps,
            "storage": {
                "documents_bytes": total_bytes,
                "documents_mb": round(total_bytes / (1024 * 1024), 2),
                "budget_gb": settings.PROJECT_STORAGE_BUDGET_GB,
            },
            "quotas": {
                "gemini": quota_manager.get_provider_status("gemini"),
                "groq": quota_manager.get_provider_status("groq"),
            },
        }


monitoring_agent = MonitoringAgent()

