"""Resumable, stage-separated, chunk-checkpointed background workers for discovery, archiving, and extraction."""

import json
import re
import unicodedata
from pathlib import Path
from typing import Callable, Dict, Any
from sqlalchemy.exc import OperationalError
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


def _topic_words(value: str) -> set[str]:
    ignored = {
        "and", "for", "the", "use", "into", "can", "are", "that", "this",
        "with", "what", "which", "when", "from", "replace", "improve", "reduce", "increase",
        "trace", "changes", "affects", "effect", "effects", "using", "engineering",
        "mechanism", "study", "application", "based", "downstream", "upstream",
        "add", "does", "how", "affect", "conditions", "limit", "design",
    }
    return set(re.findall(r"[a-z0-9]{3,}", value.casefold())) - ignored


def _research_source_matches(query: str, title: str, abstract: str) -> bool:
    topic = _topic_words(query)
    # A common technique can match across unrelated domains. Use the remaining
    # topic terms when the query also specifies what the technique applies to.
    qualified = _topic_words(re.sub(r"\breal[-\s]+time(?:\s+control)?\b", " ", query, flags=re.I))
    if len(qualified) >= 2:
        topic = qualified
    if not topic:
        return True
    title_terms = _topic_words(title)
    abstract_terms = _topic_words(abstract)
    # Keep the proposed replacement central even when the question also
    # mentions generic operating conditions shared with unrelated fields.
    replacement = re.search(r"\breplace\b[^.!?;]*?\bwith\s+(.+?)(?=\s+(?:on|in|for|to|at)\b|[.!?;,]|$)", query, re.I)
    installation = re.search(
        r"\b(?:install|deploy|add|introduce)\s+(.+?)(?=\s+(?:on|in|into|for|to|at)\b|[.!?;,]|$)", query, re.I
    )
    conditional = re.search(
        r"\bif\s+(?:a|an|the)\s+([^.!?,;]+?)\s+(?:can|could|would|were|was|had|has)\b", query, re.I
    )
    focus = replacement or installation or conditional
    if focus:
        anchors = _topic_words(focus[1])
        def singular(word):
            if word.endswith("ies"):
                return word[:-3] + "y"
            return word.rstrip("s")

        available = {singular(word) for word in title_terms | abstract_terms}
        if conditional and focus is conditional:
            head = re.findall(r"[a-z0-9]{3,}", conditional[1].casefold())[-1:]
            if head and singular(head[0]) not in available:
                return False
        if len({singular(word) for word in anchors} & available) < min(2, len(anchors)):
            return False
    scope = re.search(r"\b(?:in|for)\s+[^.!?;]+$", query, re.I)
    if scope:
        subject = _topic_words(query[:scope.start()])
        application = _topic_words(scope[0]) - {"for"}
        if len(subject) >= 3 and len(application) >= 2 and len(subject & (title_terms | abstract_terms)) < 2:
            return False
    title_hits = topic & title_terms
    return len(title_hits) >= min(2, len(topic)) or (
        bool(title_hits) and len(topic & abstract_terms) >= min(3, len(topic))
    )


def _followup_query(query):
    """Refocus a repeated search on the requested evidence gap."""
    focus, separator, _ = query.partition(". ")
    if separator and (focus.endswith("design constraints and operating limits")
                      or focus.endswith("downstream effects and performance")):
        return focus.replace(" and ", " ")
    match = re.search(r"\breplace\b[^.!?;]*?\bwith\s+(.+?)(?=\s+(?:on|in|for|to|at)\b|[.!?;,]|$)", query, re.I)
    subject = match[1] if match else query
    terms = [w for w in re.findall(r"[a-z0-9]+", subject.lower()) if w in _topic_words(subject)]
    outcome = re.search(r"\b(?:affect|influence|improve|reduce|increase)\s+([^,.;?!]+)", query, re.I)
    focus = outcome[1].lower().split()[:3] if outcome else ["performance"]
    return " ".join(dict.fromkeys(terms[:5] + focus))


def _expand_repeated_sources(db, query, results, categories, limit):
    titles = [r.title for r in results if r.title]
    known = {t for (t,) in db.query(DocumentRecord.title).filter(DocumentRecord.title.in_(titles)).all()} if titles else set()
    if any(t not in known for t in titles):
        return results
    db.commit()  # Release the worker's read transaction before network calls.
    # One bounded second search. Keep the original results if providers fail.
    try:
        more = discovery_engine.execute_discovery(query=_followup_query(query), categories=categories,
            max_results_per_source=min(10, max(5, limit * 2)))
    except Exception:
        logger.warning("Additional source search failed. Keeping original sources.")
        return results
    seen = {" ".join(t.lower().split()) for t in titles}
    fresh = []
    for item in more:
        key = " ".join((item.title or "").lower().split())
        if not key or key in seen or not _research_source_matches(query, item.title, item.abstract or ""):
            continue
        seen.add(key)
        if (item.download_url or len((item.abstract or "").strip()) >= 80) and not db.query(DocumentRecord.id).filter_by(title=item.title).first():
            fresh.append(item)
    return fresh or results


def _doc_source_scope(doc: DocumentRecord) -> str:
    if doc.full_text_path and Path(doc.full_text_path).exists():
        return "full_text"
    if doc.download_status == "DOWNLOADED" and doc.file_path:
        return "full_text"
    if doc.extracted_text_preview:
        return "metadata_only"
    return "title_only"


def _collect_and_archive_stage(
    job: ProcessingJobModel,
    db: Session,
    progress: Callable,
    config: Dict[str, Any],
    checkpoint: Dict[str, Any],
) -> list:
    """Discover, collect, preprocess, and store research sources temporarily."""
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
    if job.agent_role == "user_discovery_worker":
        original_count = len(search_results)
        search_results = [item for item in search_results if _research_source_matches(query, item.title, item.abstract or "")]
        checkpoint["off_topic_sources_filtered"] = original_count - len(search_results)
        search_results = _expand_repeated_sources(db, query, search_results, config.get("categories"), max_results)
    stage_states["discovery"] = "COMPLETED"
    # Prefer sources with downloadable full text or substantive abstracts; skip empty stubs when richer docs exist.
    topic = _topic_words(query)
    to_collect = sorted(
        search_results,
        key=lambda item: (
            not bool(item.download_url),
            not (bool(item.abstract) and len((item.abstract or "").strip()) >= 80),
            -len(topic & _topic_words(item.title)),
            -len(topic & _topic_words(item.abstract or "")),
        ),
    )[: max_results * 3]
    rich_collect = [item for item in to_collect if item.download_url or len((item.abstract or "").strip()) >= 80]
    if rich_collect:
        to_collect = rich_collect
    job.total_items = len(to_collect)
    db.commit()

    stage_states["collection"] = "RUNNING"
    doc_ids = []
    for idx, item in enumerate(to_collect):
        progress(int(35 + (idx / len(to_collect)) * 20), f"Ingesting {item.title[:40]}...", stage="COLLECTION")
        doc_record = None
        for download_url in [item.download_url, *item.metadata.get("alternate_download_urls", [])][:3]:
            if not download_url:
                continue
            doc_record = document_pipeline.download_and_store(
                url=download_url,
                title=item.title,
                source_name=item.source_name,
                source_category=item.source_category.value,
                db=db,
                authors=item.authors,
                year=item.year,
                external_id=item.identifier,
                license_str=item.license,
            )
            if doc_record:
                break
        if not doc_record:
            existing = db.query(DocumentRecord).filter(DocumentRecord.url == item.url).first() if item.url else None
            if existing:
                doc_record = existing
            else:
                raw_preview = unicodedata.normalize("NFKC", item.abstract or item.title or "")
                clean_preview = " ".join(re.sub(r"<[^>]+>", " ", raw_preview).split())[:2000]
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
                    extracted_text_preview=clean_preview,
                )
                db.add(doc_record)
                db.commit()
                db.refresh(doc_record)
        if doc_record.id not in doc_ids:
            doc_ids.append(doc_record.id)

    job.total_items = len(doc_ids)
    stage_states["collection"] = "COMPLETED"
    stage_states["preprocessing"] = "COMPLETED"

    # Upload newly downloaded documents to private temporary Supabase Storage
    stage_states["temp_storage_upload"] = "RUNNING"
    temp_uploaded = 0
    already_uploaded = 0
    upload_failed = 0
    not_applicable = 0
    doc_outcomes = checkpoint.setdefault("document_outcomes", {})
    for did in doc_ids:
        d = db.query(DocumentRecord).filter(DocumentRecord.id == did).first()
        if not d:
            continue
        scope = _doc_source_scope(d)
        storage_outcome = "not_applicable"
        if d.temp_storage_key:
            storage_outcome = "already_uploaded"
            already_uploaded += 1
        elif d.file_path:
            fp = Path(d.file_path)
            if fp.exists():
                try:
                    uploaded = temp_storage.upload_temp_document(d, fp, db)
                    if uploaded.get("verified"):
                        storage_outcome = "newly_uploaded"
                        temp_uploaded += 1
                    else:
                        storage_outcome = "upload_failed"
                        upload_failed += 1
                except Exception as exc:
                    logger.warning(f"Temp upload skipped for {did}: {exc}")
                    storage_outcome = "upload_failed"
                    upload_failed += 1
            else:
                not_applicable += 1
        else:
            not_applicable += 1
        doc_outcomes[did] = {
            "document_id": did,
            "title": d.title,
            "source_name": d.source_name,
            "source_scope": scope,
            "storage_status": storage_outcome,
            "extraction_status": "PENDING",
            "candidates_committed": 0,
            "deduplicated_claims": 0,
            "unresolved_relationships": 0,
            "no_usable_claims": False,
        }
    stage_states["temp_storage_upload"] = "COMPLETED"
    checkpoint["temp_upload_summary"] = {
        "uploaded": temp_uploaded,
        "already_uploaded": already_uploaded,
        "failed": upload_failed,
        "not_applicable": not_applicable,
    }
    checkpoint["collected_doc_ids"] = doc_ids
    checkpoint.setdefault("extracted_doc_ids", [])
    checkpoint.setdefault("chunk_state", {})
    stage_states.setdefault("extraction", "PENDING")
    stage_states.setdefault("validation", "PENDING")
    stage_states.setdefault("knowledge_persistence", "PENDING")
    stage_states.setdefault("temp_document_cleanup", "PENDING")
    progress(60, f"Collected {len(doc_ids)} documents & uploaded {temp_uploaded} temporarily ({already_uploaded} reused).", stage="TEMP_STORAGE_UPLOAD", checkpoint=checkpoint)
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
    """Run resumable extraction, automatic evidence decisions, and durable persistence."""
    stage_states = checkpoint.setdefault("stage_states", {})
    done_ids = set(checkpoint.get("extracted_doc_ids", []))
    chunk_state = checkpoint.setdefault("chunk_state", {})
    doc_outcomes = checkpoint.setdefault("document_outcomes", {})
    total = max(len(doc_ids), 1)
    failed_ids = []

    stage_states["extraction"] = "RUNNING"
    for idx, did in enumerate(doc_ids):
        if did in done_ids:
            continue
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == did).first()
        if not doc:
            continue
        outcome = doc_outcomes.setdefault(did, {
            "document_id": did,
            "title": doc.title,
            "source_name": doc.source_name,
            "source_scope": _doc_source_scope(doc),
            "storage_status": "already_uploaded" if doc.temp_storage_key else "not_applicable",
        })

        pct = int(60 + (idx / total) * 35)
        doc_ck = chunk_state.get(did, {})
        start_chunk = int(doc_ck.get("current_chunk", 0))
        completed_chunks = list(doc_ck.get("completed_chunks", []))
        partial_results = list(doc_ck.get("partial_results", []))
        bg_provider = (settings.BACKGROUND_AGENT_PROVIDER or "groq").strip().lower()
        use_groq = (
            (bg_provider == "groq" or settings.GROQ_RESEARCH_EXTRACTION)
            and bg_provider != "mock"
            and gateway is None
        )
        ollama_model = None
        if bg_provider == "ollama" and not use_groq:
            ollama_model = (doc_ck.get("model") if completed_chunks else None) or settings.OLLAMA_PRIMARY_MODEL

        progress(pct, f"Extracting knowledge from {doc.title[:40]} (chunk {start_chunk})...", stage="EXTRACTION", checkpoint=checkpoint)
        # Release any open DB transaction before long-running AI calls over remote pools
        db.commit()

        extract_res, meta = knowledge_extraction_agent.extract_for_document(
            doc,
            gateway=gateway,
            provider="groq" if use_groq else None,
            model=None if use_groq else ollama_model,
            job_id=job_id,
            start_chunk=start_chunk,
            completed_chunks=completed_chunks,
            partial_results=partial_results,
            db=db,
            research_query=job.query,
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
                outcome["extraction_status"] = "DEFERRED"
                outcome["error_category"] = meta.get("quota_restriction_type") or meta.get("error_category")
                outcome["error_message"] = err_msg
                outcome["retry_eligible"] = True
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
                outcome["extraction_status"] = "BLOCKED_CONFIG"
                outcome["error_message"] = meta.get("error_message", "AI provider not configured or live mode disabled.")
                raise JobDeferError(
                    "WAITING_FOR_CONFIGURATION",
                    meta.get("error_message", "AI provider not configured or live mode disabled."),
                    retry_after_seconds=0,
                    quota_restriction_type="NOT_CONFIGURED",
                    checkpoint=checkpoint,
                    document_id=did,
                )
            if status in {"SKIPPED_EMPTY", "SKIPPED_NO_TEXT"}:
                outcome["extraction_status"] = "NO_TEXT"
                outcome["no_usable_claims"] = True
                outcome["candidates_committed"] = 0
                outcome["deduplicated_claims"] = 0
                outcome["unresolved_relationships"] = 0
                done_ids.add(did)
                checkpoint["extracted_doc_ids"] = list(done_ids)
                job.processed_items = len(done_ids)
                db.commit()
            else:
                outcome["extraction_status"] = "FAILED"
                outcome["error_category"] = meta.get("error_category") or status
                outcome["error_message"] = meta.get("error_message")
                outcome["retry_eligible"] = status != "SOURCE_UNAVAILABLE"
                failed_ids.append(did)
            continue

        stage_states["validation"] = "RUNNING"
        validated = knowledge_validation_agent.validate_extraction(
            extract_res,
            source_text=meta.get("source_text", doc.extracted_text_preview or ""),
        )
        stage_states["validation"] = "COMPLETED"

        stage_states["knowledge_persistence"] = "RUNNING"
        for attempt in range(2):
            try:
                stage_counts = database_integration_agent.stage_validated_extraction(
                    db=db,
                    doc=doc,
                    validated=validated,
                    evidence_category=extract_res.evidence_category.value,
                    extraction_provider=meta.get("provider", settings.BACKGROUND_AGENT_PROVIDER),
                    extraction_model=meta.get("model"),
                    extraction_method=meta.get("extraction_method", "AI_OLLAMA_FORGER"),
                    is_heuristic=False,
                )
                break
            except OperationalError as db_exc:
                db.rollback()
                if attempt == 1:
                    raise
                logger.warning(f"Transient DB connection drop staging {doc.id}, retrying after pool refresh: {db_exc}")
                db.bind.dispose()
                doc = db.query(DocumentRecord).filter(DocumentRecord.id == did).first() or doc
        stage_states["knowledge_persistence"] = "COMPLETED"

        committed_total = (
            int(stage_counts.get("entities", 0))
            + int(stage_counts.get("properties", 0))
            + int(stage_counts.get("relationships", 0))
            + int(stage_counts.get("models", 0))
        )
        dedup_total = (
            int(stage_counts.get("deduplicated_entities", 0))
            + int(stage_counts.get("deduplicated_relationships", 0))
            + int(stage_counts.get("deduplicated_models", 0))
        )
        unresolved_rels = int(stage_counts.get("unresolved_relationships", 0))
        outcome.update({
            "extraction_status": "EXTRACTED",
            "source_scope": meta.get("source_scope") or outcome.get("source_scope") or _doc_source_scope(doc),
            "candidates_committed": committed_total,
            "automatically_validated": sum(int(stage_counts.get(key, 0)) for key in (
                "automatic_entities", "automatic_relationships", "automatic_models", "automatic_properties")),
            "automatically_insufficient": int(stage_counts.get("automatically_insufficient", 0)),
            "deduplicated_claims": dedup_total,
            "unresolved_relationships": unresolved_rels,
            "unresolved_details": stage_counts.get("unresolved_details", []),
            "no_usable_claims": committed_total == 0 and dedup_total == 0,
            "error_message": None,
            "error_category": None,
            "retry_eligible": False,
        })

        stage_states["temp_document_cleanup"] = "RUNNING"
        cleanup_job = cleanup_manager.enqueue_cleanup(db, doc)
        if cleanup_job:
            cleanup_result = cleanup_manager.execute_cleanup_job(db, cleanup_job)
            stage_states["temp_document_cleanup"] = cleanup_result["status"]
        elif not (doc.temp_storage_key or doc.file_path or doc.full_text_path):
            stage_states["temp_document_cleanup"] = "NOT_APPLICABLE"
        else:
            stage_states["temp_document_cleanup"] = "RETAINED_FOR_EVIDENCE"

        chunk_state.pop(did, None)
        done_ids.add(did)
        checkpoint["extracted_doc_ids"] = list(done_ids)
        job.processed_items = len(done_ids)
        db.commit()
        progress(pct, f"Staged candidates from {doc.title[:40]}", stage="VALIDATION", checkpoint=checkpoint)

    checkpoint["failed_extraction_document_ids"] = failed_ids
    checkpoint.pop("retry_failed_only", None)
    upload_summary = checkpoint.get("temp_upload_summary") or {}
    all_outcomes = list(doc_outcomes.values())
    checkpoint["outcome_summary"] = {
        "collected": len(doc_ids),
        "full_text": sum(1 for o in all_outcomes if o.get("source_scope") == "full_text"),
        "metadata_only": sum(1 for o in all_outcomes if o.get("source_scope") in {"metadata_only", "title_only"}),
        "extracted": len(done_ids),
        "no_usable_claims": sum(1 for o in all_outcomes if o.get("no_usable_claims")),
        "failed": len(failed_ids),
        "candidates_committed": sum(int(o.get("candidates_committed") or 0) for o in all_outcomes),
        "deduplicated_claims": sum(int(o.get("deduplicated_claims") or 0) for o in all_outcomes),
        "unresolved_relationship_endpoints": sum(int(o.get("unresolved_relationships") or 0) for o in all_outcomes),
        "automatically_validated": sum(int(o.get("automatically_validated") or 0) for o in all_outcomes),
        "automatically_insufficient": sum(int(o.get("automatically_insufficient", o.get("automatically_withheld")) or 0)
                                          for o in all_outcomes),
        "off_topic_sources_filtered": int(checkpoint.get("off_topic_sources_filtered", 0)),
        "storage_already_uploaded": int(upload_summary.get("already_uploaded", 0)),
        "storage_newly_uploaded": int(upload_summary.get("uploaded", 0)),
    }
    if failed_ids and not done_ids:
        stage_states["extraction"] = "FAILED"
        checkpoint["outcome_status"] = "FAILED"
        progress(95, "Extraction returned no usable responses.", stage="EXTRACTION", checkpoint=checkpoint)
        raise RuntimeError(f"Extraction returned no usable responses for {len(failed_ids)} documents. The collected sources are preserved.")
    stage_states["extraction"] = "COMPLETED" if not failed_ids else "PARTIAL"
    checkpoint["outcome_status"] = "COMPLETED_WITH_ISSUES" if failed_ids else "COMPLETED"
    progress(100, f"Staged {len(done_ids)} documents. Extraction failed for {len(failed_ids)}.", stage="COMPLETED", checkpoint=checkpoint)


def run_discovery_and_collection_job(job_id: str, db: Session, progress: Callable):
    """Discover, download, deduplicate, preprocess, and stage temporary sources."""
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
    """Chunk-resumable AI extraction, automatic validation and persistence."""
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
    1. Discovery, collection, deduplication, preprocessing, and temporary source storage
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
