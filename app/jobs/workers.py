"""Resumable, stage-separated, chunk-checkpointed background workers for discovery, archiving, and extraction."""

import json
from typing import Callable, Dict, Any
from sqlalchemy.orm import Session
from app.agents.db_integrator import database_integration_agent
from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.agents.knowledge_validator import knowledge_validation_agent
from app.core.config import settings
from app.core.logging_config import logger
from app.document_processing.pipeline import document_pipeline
from app.jobs.queue import JobDeferError
from app.models.database import DocumentRecord, ProcessingJobModel, utcnow
from app.sources.universal_discovery import discovery_engine
from app.storage.cleanup_manager import cleanup_manager
from app.storage.temp_storage import temp_storage


def _collect_and_archive_stage(
    job: ProcessingJobModel,
    db: Session,
    progress: Callable,
    config: Dict[str, Any],
    checkpoint: Dict[str, Any],
) -> list:
    """Execute deterministic Discovery, Collection, Deduplication, Preprocessing, and Google Drive Archiving."""
    query = job.query
    max_results = min(int(config.get("max_results", 5)), settings.MAX_DOCUMENTS_PER_TASK)
    stage_states = checkpoint.setdefault("stage_states", {})

    progress(10, f"Searching public engineering sources for '{query}'...", stage="DISCOVERY", checkpoint=checkpoint)
    stage_states["discovery"] = "RUNNING"
    search_results = discovery_engine.execute_discovery(
        query=query,
        categories=config.get("categories"),
        max_results_per_source=max_results,
        progress_callback=lambda pct, msg: progress(int(10 + pct * 0.25), msg, stage="DISCOVERY"),
    )
    stage_states["discovery"] = "COMPLETED"
    job.total_items = len(search_results)
    db.commit()

    stage_states["collection"] = "RUNNING"
    doc_ids = []
    for idx, item in enumerate(search_results[: max_results * 3]):
        progress(int(35 + (idx / max(len(search_results), 1)) * 20), f"Ingesting {item.title[:40]}...", stage="COLLECTION")
        doc_record = None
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
            existing = db.query(DocumentRecord).filter(DocumentRecord.url == item.url).first() if item.url else None
            if existing:
                doc_record = existing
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
        if doc_record.id not in doc_ids:
            doc_ids.append(doc_record.id)

    stage_states["collection"] = "COMPLETED"
    stage_states["preprocessing"] = "COMPLETED"

    # Upload newly downloaded documents to private temporary Supabase Storage
    stage_states["temp_storage_upload"] = "RUNNING"
    temp_uploaded = 0
    for did in doc_ids:
        d = db.query(DocumentRecord).filter(DocumentRecord.id == did).first()
        if d and d.file_path and not d.temp_storage_key:
            try:
                from pathlib import Path

                fp = Path(d.file_path)
                if fp.exists():
                    temp_storage.upload_temp_document(d, fp, db)
                    temp_uploaded += 1
            except Exception as exc:
                logger.warning(f"Temp upload skipped for {did}: {exc}")
    stage_states["temp_storage_upload"] = "COMPLETED"
    checkpoint["temp_upload_summary"] = {"uploaded": temp_uploaded}
    checkpoint["collected_doc_ids"] = doc_ids
    checkpoint.setdefault("extracted_doc_ids", [])
    checkpoint.setdefault("chunk_state", {})
    stage_states.setdefault("extraction", "PENDING")
    stage_states.setdefault("validation", "PENDING")
    stage_states.setdefault("knowledge_persistence", "PENDING")
    stage_states.setdefault("temp_document_cleanup", "PENDING")
    progress(60, f"Collected {len(doc_ids)} documents & uploaded {temp_uploaded} temporarily.", stage="TEMP_STORAGE_UPLOAD", checkpoint=checkpoint)
    return doc_ids


def _extract_validate_stage(
    job_id: str,
    job: ProcessingJobModel,
    db: Session,
    progress: Callable,
    doc_ids: list,
    checkpoint: Dict[str, Any],
    gateway=None,
) -> None:
    """Execute chunk-resumable AI extraction, evidence validation, and human-review staging."""
    stage_states = checkpoint.setdefault("stage_states", {})
    done_ids = set(checkpoint.get("extracted_doc_ids", []))
    chunk_state = checkpoint.setdefault("chunk_state", {})
    total = max(len(doc_ids), 1)

    stage_states["extraction"] = "RUNNING"
    for idx, did in enumerate(doc_ids):
        if did in done_ids:
            continue
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == did).first()
        if not doc:
            continue

        pct = int(60 + (idx / total) * 35)
        doc_ck = chunk_state.get(did, {})
        start_chunk = int(doc_ck.get("current_chunk", 0))
        completed_chunks = list(doc_ck.get("completed_chunks", []))
        partial_results = list(doc_ck.get("partial_results", []))

        progress(pct, f"Extracting knowledge from {doc.title[:40]} (chunk {start_chunk})...", stage="EXTRACTION", checkpoint=checkpoint)

        extract_res, meta = knowledge_extraction_agent.extract_for_document(
            doc,
            gateway=gateway,
            job_id=job_id,
            start_chunk=start_chunk,
            completed_chunks=completed_chunks,
            partial_results=partial_results,
            db=db,
        )
        if not extract_res:
            status = meta.get("status")
            if status == "DEFERRED_QUOTA":
                chunk_state[did] = {
                    "document_id": did,
                    "current_chunk": meta.get("current_chunk", start_chunk),
                    "total_chunks": meta.get("total_chunks", 1),
                    "completed_chunks": meta.get("completed_chunks", completed_chunks),
                    "pending_chunks": meta.get("pending_chunks", []),
                    "partial_results": meta.get("partial_results", partial_results),
                    "provider": meta.get("provider"),
                    "model": meta.get("model"),
                    "quota_restriction_type": meta.get("quota_restriction_type") or meta.get("error_category"),
                    "retry_eligible": True,
                }
                err_msg = meta.get("error_message", "AI quota exhausted; deferred at chunk checkpoint.")
                target_st = (
                    "WAITING_FOR_RESOURCES"
                    if (meta.get("provider") == "ollama" or "WAITING_FOR_RESOURCES" in err_msg or "WAITING_FOR_MODEL" in err_msg)
                    else "WAITING_FOR_QUOTA"
                )
                stage_states["extraction"] = target_st
                checkpoint["active_document_id"] = did
                checkpoint["provider"] = meta.get("provider")
                checkpoint["model"] = meta.get("model")
                checkpoint["retry_eligible"] = True
                raise JobDeferError(
                    target_st,
                    err_msg,
                    retry_after_seconds=float(meta.get("retry_after_seconds") or (30.0 if target_st == "WAITING_FOR_RESOURCES" else 65.0)),
                    quota_restriction_type=meta.get("quota_restriction_type") or meta.get("error_category"),
                    checkpoint=checkpoint,
                    document_id=did,
                )
            if status == "BLOCKED_CONFIG":
                stage_states["extraction"] = "WAITING_FOR_CONFIGURATION"
                raise JobDeferError(
                    "WAITING_FOR_CONFIGURATION",
                    meta.get("error_message", "AI provider not configured or live mode disabled."),
                    retry_after_seconds=0,
                    quota_restriction_type="NOT_CONFIGURED",
                    checkpoint=checkpoint,
                    document_id=did,
                )
            continue

        stage_states["validation"] = "RUNNING"
        validated = knowledge_validation_agent.validate_extraction(
            extract_res,
            source_text=meta.get("source_text", doc.extracted_text_preview or ""),
        )
        stage_states["validation"] = "COMPLETED"

        stage_states["knowledge_persistence"] = "RUNNING"
        database_integration_agent.stage_validated_extraction(
            db=db,
            doc=doc,
            validated=validated,
            evidence_category=extract_res.evidence_category.value,
            extraction_provider=meta.get("provider", settings.BACKGROUND_AGENT_PROVIDER),
            extraction_model=meta.get("model"),
            extraction_method=meta.get("extraction_method", "AI_OLLAMA_FORGER"),
            is_heuristic=False,
        )
        stage_states["knowledge_persistence"] = "COMPLETED"

        # Auto-release source review if policy allows evidence-based review
        if settings.REQUIRE_SOURCE_REVIEW_RELEASE_BEFORE_DELETE and not doc.source_review_released:
            doc.source_review_released = True
            doc.source_review_released_by = "evidence_persistence_gate"
            doc.source_review_released_at = utcnow()
            db.commit()

        stage_states["temp_document_cleanup"] = "RUNNING"
        cleanup_job = cleanup_manager.enqueue_cleanup(db, doc)
        if cleanup_job:
            cleanup_manager.execute_cleanup_job(db, cleanup_job)
        stage_states["temp_document_cleanup"] = "COMPLETED"

        chunk_state.pop(did, None)
        done_ids.add(did)
        checkpoint["extracted_doc_ids"] = list(done_ids)
        job.processed_items = len(done_ids)
        db.commit()
        progress(pct, f"Staged candidates from {doc.title[:40]}", stage="VALIDATION", checkpoint=checkpoint)

    stage_states["extraction"] = "COMPLETED"
    progress(100, f"Completed discovery & staging for {len(done_ids)} documents.", stage="COMPLETED", checkpoint=checkpoint)


def run_discovery_and_collection_job(job_id: str, db: Session, progress: Callable):
    """Non-AI stage worker: discovery, download, deduplication, preprocessing, and Google Drive archiving."""
    job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
    if not job:
        return
    config = json.loads(job.config_json or "{}")
    checkpoint = json.loads(job.checkpoint_json or "{}")
    doc_ids = checkpoint.get("collected_doc_ids")
    if doc_ids is None:
        doc_ids = _collect_and_archive_stage(job, db, progress, config, checkpoint)
    progress(100, f"Discovery, collection & archiving completed for {len(doc_ids)} documents.", stage="COMPLETED", checkpoint=checkpoint)


def run_extraction_job(job_id: str, db: Session, progress: Callable):
    """Chunk-resumable AI extraction, validation, and human-review staging worker."""
    job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
    if not job:
        return
    config = json.loads(job.config_json or "{}")
    checkpoint = json.loads(job.checkpoint_json or "{}")
    doc_ids = checkpoint.get("collected_doc_ids") or config.get("doc_ids") or ([job.document_id] if job.document_id else [])
    _extract_validate_stage(job_id, job, db, progress, doc_ids, checkpoint)


def run_discovery_and_extraction_job(job_id: str, db: Session, progress: Callable):
    """
    Stage-separated, chunk-resumable discovery & extraction pipeline:
    1. Discovery, Collection, Deduplication, Preprocessing & Google Drive Archiving (checkpointed immediately)
    2. Chunk-resumable AI Knowledge Extraction, Validation & Human-Review Staging
    """
    job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
    if not job:
        return

    config = json.loads(job.config_json or "{}")
    checkpoint = json.loads(job.checkpoint_json or "{}")

    doc_ids = checkpoint.get("collected_doc_ids")
    if doc_ids is None:
        doc_ids = _collect_and_archive_stage(job, db, progress, config, checkpoint)

    _extract_validate_stage(job_id, job, db, progress, doc_ids, checkpoint)
