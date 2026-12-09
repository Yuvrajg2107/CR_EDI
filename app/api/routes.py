"""FastAPI REST API Routes for the ChainReaction Innovation Platform."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.agents.conversational_agent import conversational_agent
from app.agents.db_integrator import database_integration_agent
from app.agents.domain_manager import domain_manager
from app.agents.gap_discovery import gap_discovery_agent
from app.agents.master_orchestrator import master_orchestrator
from app.agents.monitoring_agent import monitoring_agent
from app.agents.technology_discovery import technology_discovery_agent
from app.ai.gateway import ai_gateway
from app.ai.quota_manager import quota_manager
from app.ai.schemas import AIRequest, AITaskType, AIWorkload
from app.core.config import get_masked_key, settings
from app.database.session import get_db
from app.extraction.gemini_client import gemini_client
from app.graph.manager import graph_manager
from app.innovation.opportunity_engine import innovation_engine
from app.jobs.queue import job_queue
from app.jobs.workers import run_discovery_and_extraction_job
from app.models.database import (
    ChatMessageModel,
    ChatSessionModel,
    DiscoveredTechnologyModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    InnovationReportModel,
    KnowledgeGapModel,
    MathematicalModelModel,
    ProcessingJobModel,
    ResearchHistoryModel,
    ReviewHistoryModel,
    utcnow,
)
from app.reasoning.backward_constraint import backward_constraint_engine
from app.reasoning.forward_impact import forward_impact_engine
from app.reasoning.gap_detector import gap_detector
from app.reasoning.math_engine import safe_math_engine
from app.reports.report_generator import report_generator
from app.sources.registry import source_registry
from app.sources.universal_discovery import discovery_engine
from app.storage.backup_service import database_backup_service
from app.storage.cleanup_manager import cleanup_manager
from app.storage.temp_storage import temp_storage
from app.validation.data_quality import (
    generate_data_quality_report,
    quarantine_unverified_legacy_records,
)

router = APIRouter()


class ChatRequestPayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class ReportGeneratePayload(BaseModel):
    report_type: str = "innovation_opportunities"
    user_objective: str = Field(..., min_length=3, max_length=2000)
    target_entity: Optional[str] = None
    limitation_or_change: Optional[str] = None


class AgentLimitsPayload(BaseModel):
    research_interval_minutes: Optional[int] = None
    max_tasks_per_cycle: Optional[int] = None
    max_documents_per_task: Optional[int] = None


class MathCalcPayload(BaseModel):
    model_name: str
    variable_values: Dict[str, float]


@router.get("/overview")
def get_overview_statistics(db: Session = Depends(get_db)):
    """Real backend metrics across sources, documents, six-layer KB, agents, and quotas."""
    doc_count = db.query(DocumentRecord).count()
    paper_count = db.query(DocumentRecord).filter(DocumentRecord.source_category == "category1_papers").count()
    patent_count = db.query(DocumentRecord).filter(DocumentRecord.source_category == "category2_patents").count()
    datasheet_count = db.query(DocumentRecord).filter(DocumentRecord.source_category == "category3_datasheets").count()
    report_count = db.query(DocumentRecord).filter(DocumentRecord.source_category == "category4_reports").count()
    dataset_count = db.query(DocumentRecord).filter(DocumentRecord.source_category == "category5_scientific").count()

    entity_count = db.query(ExtractedEntityModel).count()
    prop_count = db.query(ExtractedPropertyModel).count()
    rel_count = db.query(ExtractedRelationshipModel).count()
    model_count = db.query(MathematicalModelModel).count()
    pending_reviews = (
        db.query(ExtractedEntityModel)
        .filter(ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
        .count()
    )
    approved_entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED").count()
    active_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status.in_(["PENDING", "QUEUED", "RUNNING"])).count()
    open_gaps = db.query(KnowledgeGapModel).filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED"])).count()

    g_stats = graph_manager.get_subgraph(approved_only=True)

    return {
        "sources": {
            "total_adapters": len(source_registry.list_adapters()),
            "categories": 5,
        },
        "documents": {
            "total": doc_count,
            "research_papers": paper_count,
            "patents": patent_count,
            "datasheets": datasheet_count,
            "technical_reports": report_count,
            "scientific_datasets": dataset_count,
        },
        "extracted_knowledge": {
            "entities": entity_count,
            "properties": prop_count,
            "relationships": rel_count,
            "mathematical_models": model_count,
            "pending_reviews": pending_reviews,
            "approved_records": approved_entities,
            "open_gaps": open_gaps,
        },
        "knowledge_graph": {
            "total_nodes": g_stats["stats"]["total_nodes"],
            "total_edges": g_stats["stats"]["total_edges"],
        },
        "operations": {
            "active_background_jobs": active_jobs,
            "gemini_status": gemini_client.get_status(),
            "ai_diagnostics": ai_gateway.get_diagnostics(),
            "orchestrator": master_orchestrator.get_status()["orchestrator"],
            "storage": temp_storage.get_storage_usage(db),
        },
    }


@router.post("/discovery/plan")
def plan_discovery_query(query: str = Query(..., description="Engineering query or topic")):
    return discovery_engine.plan_query(query).model_dump()


@router.post("/discovery/search")
def start_discovery_job(
    query: str = Query(..., min_length=1, description="Engineering topic to discover"),
    categories: Optional[List[str]] = Query(None, description="Categories to target"),
    max_results: int = Query(5, ge=1, le=20, description="Maximum results per source"),
):
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(status_code=400, detail="Discovery query must not be empty.")
    job_id = job_queue.submit_job(
        job_type="DISCOVERY_AND_EXTRACTION",
        query=cleaned_query,
        worker_func=run_discovery_and_extraction_job,
        config={"categories": categories, "max_results": max_results},
        agent_role="user_discovery_worker",
        research_objective=f"User-directed discovery: {cleaned_query}",
        priority=1,
    )
    return {"job_id": job_id, "status": "PENDING", "priority": 1, "query": cleaned_query}


@router.get("/discovery/stage-summary")
def get_discovery_stage_summary(db: Session = Depends(get_db)):
    docs_total = db.query(DocumentRecord).count()
    docs_downloaded = db.query(DocumentRecord).filter(DocumentRecord.download_status == "DOWNLOADED").count()
    docs_temp_stored = db.query(DocumentRecord).filter(
        DocumentRecord.temp_storage_key.isnot(None), DocumentRecord.temp_deleted_at.is_(None)
    ).count()
    docs_temp_deleted = db.query(DocumentRecord).filter(DocumentRecord.temp_deleted_at.isnot(None)).count()
    docs_preprocessed = db.query(DocumentRecord).filter(DocumentRecord.processing_status == "PROCESSED").count()
    docs_awaiting_ext = db.query(DocumentRecord).filter(DocumentRecord.extraction_status == "PENDING").count()
    docs_extracted = db.query(DocumentRecord).filter(DocumentRecord.extraction_status == "EXTRACTED").count()

    running_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "RUNNING").all()
    extracting_now = sum(1 for j in running_jobs if j.current_stage == "EXTRACTION")
    completed_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "COMPLETED").count()
    failed_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "FAILED").count()
    waiting_quota_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "WAITING_FOR_QUOTA").count()
    next_retry_job = (
        db.query(ProcessingJobModel)
        .filter(ProcessingJobModel.status == "WAITING_FOR_QUOTA", ProcessingJobModel.next_eligible_at.isnot(None))
        .order_by(ProcessingJobModel.next_eligible_at.asc())
        .first()
    )

    extracted_records = (
        db.query(ExtractedEntityModel).count()
        + db.query(ExtractedRelationshipModel).count()
        + db.query(MathematicalModelModel).count()
    )
    awaiting_review = (
        db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])).count()
        + db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])).count()
        + db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])).count()
    )

    return {
        "source_discovery_status": "RUNNING" if any(j.current_stage == "DISCOVERY" for j in running_jobs) else "IDLE",
        "documents_discovered": docs_total,
        "documents_downloaded": docs_downloaded,
        "documents_temp_stored": docs_temp_stored,
        "documents_temp_deleted": docs_temp_deleted,
        "documents_preprocessed": docs_preprocessed,
        "documents_awaiting_extraction": docs_awaiting_ext,
        "documents_currently_extracting": extracting_now,
        "documents_extracted": docs_extracted,
        "extracted_records": extracted_records,
        "candidates_awaiting_review": awaiting_review,
        "completed_jobs": completed_jobs,
        "failed_jobs": failed_jobs,
        "waiting_for_quota_jobs": waiting_quota_jobs,
        "next_eligible_retry_at": next_retry_job.next_eligible_at.isoformat() if next_retry_job and next_retry_job.next_eligible_at else None,
    }


@router.get("/sources")
def list_source_adapters():
    items = source_registry.get_capability_registry()
    return {"total": len(items), "adapters": items}


@router.get("/sources/capabilities")
def get_source_capabilities():
    caps = source_registry.get_capability_registry()
    return {"total": len(caps), "capabilities": caps}


@router.get("/sources/{name}/health")
def check_source_health(name: str):
    adapter = source_registry.get_adapter(name)
    if not adapter:
        raise HTTPException(status_code=404, detail="Source adapter not found")
    return {"source": name, "health": adapter.check_health()}


@router.get("/documents")
def list_documents(
    category: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    q = db.query(DocumentRecord)
    if category:
        q = q.filter(DocumentRecord.source_category == category)
    total = q.count()
    docs = q.order_by(DocumentRecord.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id": d.id,
                "title": d.title,
                "authors": d.authors,
                "year": d.year,
                "source_category": d.source_category,
                "source_name": d.source_name,
                "url": d.url,
                "open_access_status": d.open_access_status,
                "download_status": d.download_status,
                "processing_status": d.processing_status,
                "extraction_status": d.extraction_status,
                "validation_status": d.validation_status,
                "archive_status": d.archive_status,
                "checksum_prefix": d.checksum[:12] if d.checksum else None,
                "preview": d.extracted_text_preview[:300] if d.extracted_text_preview else "",
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
    }


@router.get("/extraction/status")
def get_extraction_status():
    return gemini_client.get_status()


# --- AI Gateway & Quotas (Phases 2 & 3) ---

@router.get("/ai/status")
@router.get("/ai/quotas")
def get_ai_quota_status():
    return {
        "configuration": settings.get_configuration_diagnostics(),
        "diagnostics": ai_gateway.get_diagnostics(),
    }


@router.post("/ai/smoke-test")
def run_opt_in_live_smoke_test(
    provider: str = Query("gemini", pattern="^(gemini|groq)$"),
    workload: Optional[str] = Query(None, pattern="^(CHAT|FORGER)$"),
):
    """Opt-in minimal live smoke test; fail-closed unless LIVE_AI_ENABLED and workload free-tier confirmation are true."""
    if provider == "groq" and not settings.GROQ_ENABLED:
        raise HTTPException(
            status_code=400,
            detail={"message": "Groq is disabled (GROQ_ENABLED=false). Dual Gemini is active.", "blockers": ["GROQ_DISABLED"]},
        )
    target_workload = (workload or AIWorkload.CHAT.value).upper()
    if provider == "gemini":
        readiness = settings.evaluate_workload_readiness(target_workload)
        if not readiness["ready"]:
            raise HTTPException(
                status_code=400,
                detail={"message": f"Live smoke test blocked for {target_workload} by fail-closed policy.", "blockers": readiness["blockers"]},
            )
        model = settings.GEMINI_CHAT_MODEL if target_workload == AIWorkload.CHAT.value else settings.GEMINI_FORGER_MODEL
    else:
        readiness = settings.evaluate_provider_readiness(provider)
        if not readiness["live_eligible"]:
            raise HTTPException(
                status_code=400,
                detail={"message": "Live smoke test blocked by fail-closed policy.", "blockers": readiness["blockers"]},
            )
        model = settings.GROQ_LIGHT_MODEL
    req = AIRequest(
        provider=provider,
        workload=target_workload,
        model=model,
        agent_role="smoke_test",
        task_type=AITaskType.SMOKE_TEST,
        request_purpose=f"live_smoke_test_{target_workload.lower()}",
        prompt="Reply with exactly the single word: OK",
        temperature=0.0,
        max_output_tokens=16,
    )
    resp = ai_gateway.generate_text(req)
    return resp.model_dump()


# --- Autonomous Multi-Agent Control Center (Phases 4 & 5) ---

@router.get("/agents/status")
def get_agents_status():
    return master_orchestrator.get_status()


@router.post("/agents/start")
def start_autonomous_agents():
    return master_orchestrator.start()


@router.post("/agents/pause")
def pause_autonomous_agents():
    return master_orchestrator.pause()


@router.post("/agents/resume")
def resume_autonomous_agents():
    return master_orchestrator.resume()


@router.post("/agents/stop")
def stop_autonomous_agents():
    return master_orchestrator.stop()


@router.post("/agents/run-cycle")
def run_single_autonomous_cycle(collect_online: bool = Query(True)):
    return master_orchestrator.run_one_cycle(collect_online=collect_online)


class UserDirectivePayload(BaseModel):
    objective: str = Field(..., min_length=4, max_length=500)
    domain: Optional[str] = None


@router.post("/agents/limits")
def update_agent_limits(payload: AgentLimitsPayload):
    return master_orchestrator.configure_limits(
        research_interval_minutes=payload.research_interval_minutes,
        max_tasks_per_cycle=payload.max_tasks_per_cycle,
        max_documents_per_task=payload.max_documents_per_task,
    )


@router.post("/agents/objective")
def queue_user_research_objective(payload: UserDirectivePayload):
    return master_orchestrator.set_user_directed_objective(
        objective=payload.objective,
        domain=payload.domain,
    )


@router.get("/domains")
def list_engineering_domains(db: Session = Depends(get_db)):
    return {"domains": domain_manager.list_domains(db)}


@router.post("/domains/refresh")
def refresh_engineering_domains(db: Session = Depends(get_db)):
    return {"domains": domain_manager.refresh_coverage(db)}


@router.get("/technologies/discovered")
def list_discovered_technologies(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    rows = db.query(DiscoveredTechnologyModel).order_by(DiscoveredTechnologyModel.id.desc()).limit(limit).all()
    return {
        "total": len(rows),
        "technologies": [technology_discovery_agent.serialize_technology(t) for t in rows],
    }


@router.get("/research/history")
def list_research_history(limit: int = Query(30, ge=1, le=100), db: Session = Depends(get_db)):
    rows = db.query(ResearchHistoryModel).order_by(ResearchHistoryModel.id.desc()).limit(limit).all()
    return {
        "total": len(rows),
        "history": [
            {
                "id": h.id,
                "research_objective": h.research_objective,
                "engineering_domain": h.engineering_domain,
                "research_mode": h.research_mode,
                "selection_reason": h.selection_reason,
                "search_queries": json.loads(h.search_queries_json or "[]"),
                "sources_searched": json.loads(h.sources_searched_json or "[]"),
                "documents_discovered": h.documents_discovered,
                "documents_retrieved": h.documents_retrieved,
                "duplicate_documents": h.duplicate_documents,
                "extracted_candidates": h.extracted_candidates,
                "approved_knowledge": h.approved_knowledge,
                "rejected_candidates": h.rejected_candidates,
                "remaining_gaps": h.remaining_gaps,
                "outcome_status": h.outcome_status,
                "outcome_summary": h.outcome_summary,
                "api_requests_used": h.api_requests_used,
                "tokens_used": h.tokens_used,
                "started_at": h.started_at.isoformat() if h.started_at else None,
                "completed_at": h.completed_at.isoformat() if h.completed_at else None,
            }
            for h in rows
        ],
    }


# --- Knowledge Gaps (Phase 5 & 14.4) ---

@router.get("/gaps")
def list_knowledge_gaps(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(KnowledgeGapModel)
    if status:
        q = q.filter(KnowledgeGapModel.status == status)
    rows = q.order_by(KnowledgeGapModel.priority.asc(), KnowledgeGapModel.created_at.desc()).limit(50).all()
    return {"total": len(rows), "gaps": [gap_discovery_agent.serialize_gap(g) for g in rows]}


@router.post("/gaps/discover")
def trigger_gap_discovery(db: Session = Depends(get_db)):
    created = gap_discovery_agent.discover_and_persist(db)
    return {"discovered": len(created), "gaps": created}


@router.post("/gaps/{gap_id}/dismiss")
def dismiss_knowledge_gap(gap_id: str, db: Session = Depends(get_db)):
    g = db.query(KnowledgeGapModel).filter(KnowledgeGapModel.id == gap_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Gap not found")
    g.status = "DISMISSED"
    db.commit()
    return {"id": gap_id, "status": "DISMISSED"}


# --- Reviews & Data Quality (Phases 10 & 14.6) ---

@router.get("/reviews/pending")
def list_pending_reviews(
    extraction_provider: Optional[str] = None,
    extraction_model: Optional[str] = None,
    layer: Optional[str] = None,
    source_category: Optional[str] = None,
    validation_status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    ent_q = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
    if extraction_model:
        ent_q = ent_q.filter(ExtractedEntityModel.extraction_model == extraction_model)
    if layer:
        ent_q = ent_q.filter(ExtractedEntityModel.layer == layer)
    entities = ent_q.order_by(ExtractedEntityModel.created_at.desc()).limit(60).all()

    rel_q = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
    if extraction_model:
        rel_q = rel_q.filter(ExtractedRelationshipModel.extraction_model == extraction_model)
    rels = rel_q.order_by(ExtractedRelationshipModel.created_at.desc()).limit(60).all()

    mod_q = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status.in_(["PENDING", "NEEDS_REVIEW"]))
    if extraction_model:
        mod_q = mod_q.filter(MathematicalModelModel.extraction_model == extraction_model)
    models = mod_q.order_by(MathematicalModelModel.created_at.desc()).limit(40).all()

    def _ev_for(col, val):
        ev = db.query(EvidenceRecordModel).filter(col == val).first()
        if not ev:
            return None
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == ev.document_id).first() if ev.document_id else None
        return {
            "source_title": ev.source_title,
            "original_url": ev.original_url,
            "passage": ev.supporting_passage,
            "validation_status": ev.validation_status,
            "validation_notes": ev.validation_notes,
            "is_heuristic_generated": ev.is_heuristic_generated,
            "extraction_provider": ev.extraction_provider,
            "extraction_model": ev.extraction_model,
            "source_category": doc.source_category if doc else None,
        }

    def _matches_ev_filters(ev_dict, method):
        if extraction_provider and (not ev_dict or ev_dict.get("extraction_provider") != extraction_provider):
            return False
        if source_category and (not ev_dict or ev_dict.get("source_category") != source_category):
            return False
        if validation_status and (not ev_dict or ev_dict.get("validation_status") != validation_status):
            return False
        return True

    rel_items = []
    for r in rels:
        ev_dict = _ev_for(EvidenceRecordModel.relationship_id, r.id)
        if not _matches_ev_filters(ev_dict, r.extraction_method):
            continue
        s = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == r.source_entity_id).first()
        t = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == r.target_entity_id).first()
        rel_items.append({
            "id": r.id,
            "source": s.name if s else r.source_entity_id,
            "predicate": r.predicate,
            "target": t.name if t else r.target_entity_id,
            "explanation": r.explanation,
            "extraction_method": r.extraction_method,
            "extraction_model": r.extraction_model,
            "is_heuristic": bool(r.extraction_method == "heuristic" or (ev_dict and ev_dict.get("is_heuristic_generated"))),
            "confidence": round(r.confidence or 0.8, 2),
            "review_status": r.review_status,
            "evidence": ev_dict,
        })

    ent_items = []
    for e in entities:
        ev_dict = _ev_for(EvidenceRecordModel.entity_id, e.id)
        if not _matches_ev_filters(ev_dict, e.extraction_method):
            continue
        ent_items.append({
            "id": e.id,
            "name": e.name,
            "layer": e.layer,
            "category": e.category,
            "description": e.description,
            "technical_function": e.technical_function,
            "extraction_method": e.extraction_method,
            "extraction_model": e.extraction_model,
            "is_heuristic": bool(e.extraction_method == "heuristic" or (ev_dict and ev_dict.get("is_heuristic_generated"))),
            "confidence": round(e.confidence or 0.8, 2),
            "review_status": e.review_status,
            "evidence": ev_dict,
        })

    mod_items = []
    for m in models:
        ev_dict = _ev_for(EvidenceRecordModel.model_id, m.id)
        if not _matches_ev_filters(ev_dict, m.extraction_method):
            continue
        mod_items.append({
            "id": m.id,
            "model_name": m.model_name,
            "equation": m.equation,
            "assumptions": m.assumptions,
            "extraction_method": m.extraction_method,
            "extraction_model": m.extraction_model,
            "is_heuristic": bool(m.extraction_method == "heuristic" or (ev_dict and ev_dict.get("is_heuristic_generated"))),
            "confidence": round(m.confidence or 0.8, 2),
            "review_status": m.review_status,
            "evidence": ev_dict,
        })

    return {
        "pending_entities": ent_items,
        "pending_relationships": rel_items,
        "pending_models": mod_items,
    }


@router.get("/reviews/history")
def get_review_history(limit: int = 30, db: Session = Depends(get_db)):
    rows = db.query(ReviewHistoryModel).order_by(ReviewHistoryModel.reviewed_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "previous_status": r.previous_status,
            "new_status": r.new_status,
            "reviewer": r.reviewer,
            "reviewer_notes": r.reviewer_notes,
            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        }
        for r in rows
    ]


@router.post("/reviews/{target_type}/{target_id}/action")
def submit_review_decision(
    target_type: str,
    target_id: str,
    action: str = Query(..., description="APPROVE, REJECT, or EDIT"),
    notes: Optional[str] = None,
    edited_name: Optional[str] = None,
    edited_layer: Optional[str] = None,
    edited_description: Optional[str] = None,
    db: Session = Depends(get_db),
):
    act = action.upper()
    if act == "APPROVE":
        new_status = "APPROVED"
    elif act == "REJECT":
        new_status = "REJECTED"
    elif act == "EDIT":
        new_status = "APPROVED" if edited_name or edited_layer or edited_description else "NEEDS_REVIEW"
    else:
        raise HTTPException(status_code=400, detail="Unsupported action")

    ttype = target_type.upper()
    if ttype == "ENTITY":
        item = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Entity not found")
        prev = item.review_status
        if edited_name:
            item.name = edited_name.strip()
            item.normalized_name = edited_name.strip().title()
        if edited_layer:
            item.layer = edited_layer
        if edited_description:
            item.description = edited_description
        item.review_status = new_status
        if new_status == "APPROVED":
            item.approved_by = "human_expert"
            item.approved_at = utcnow()
    elif ttype == "RELATIONSHIP":
        item = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Relationship not found")
        prev = item.review_status
        if edited_description:
            item.explanation = edited_description
        item.review_status = new_status
        if new_status == "APPROVED":
            item.approved_by = "human_expert"
            item.approved_at = utcnow()
    elif ttype == "MODEL":
        item = db.query(MathematicalModelModel).filter(MathematicalModelModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Model not found")
        prev = item.review_status
        item.review_status = new_status
        if new_status == "APPROVED":
            item.approved_by = "human_expert"
            item.approved_at = utcnow()
    elif ttype == "PROPERTY":
        item = db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Property not found")
        prev = item.review_status
        item.review_status = new_status
        if new_status == "APPROVED":
            item.approved_by = "human_expert"
            item.approved_at = utcnow()
    else:
        raise HTTPException(status_code=400, detail="Unsupported target_type")

    db.add(
        ReviewHistoryModel(
            target_type=ttype,
            target_id=target_id,
            previous_status=prev,
            new_status=new_status,
            reviewer_notes=notes,
            reviewer="human_expert",
        )
    )
    db.commit()
    database_integration_agent.sync_approved_to_graph(db)
    return {"target_id": target_id, "status": new_status}


@router.get("/validation/data-quality")
def get_data_quality_report(db: Session = Depends(get_db)):
    return generate_data_quality_report(db)


@router.post("/validation/data-quality/quarantine")
def run_data_quality_quarantine(db: Session = Depends(get_db)):
    stats = quarantine_unverified_legacy_records(db)
    database_integration_agent.sync_approved_to_graph(db)
    return {"quarantine_stats": stats}


# --- Graph & Reasoning (Phases 9 & 11) ---

@router.get("/graph/subgraph")
def get_graph_visualization(
    center: Optional[str] = None,
    depth: int = Query(2, ge=1, le=5),
    approved_only: bool = Query(True),
):
    return graph_manager.get_subgraph(center_node=center, depth=depth, approved_only=approved_only)


@router.post("/reasoning/forward")
def run_forward_impact(
    starting_entity: str = Query(...),
    property_change: str = Query("10% increase in thermal conductivity"),
    db: Session = Depends(get_db),
):
    return forward_impact_engine.analyze_impact(starting_entity, property_change, db=db).model_dump()


@router.post("/reasoning/backward")
def run_backward_constraints(
    product_name: str = Query(...),
    limitation: str = Query("Thermal dissipation bottleneck"),
    db: Session = Depends(get_db),
):
    return backward_constraint_engine.analyze_bottleneck(product_name, limitation, db=db).model_dump()


@router.get("/reasoning/gaps")
def scan_knowledge_gaps():
    gaps = gap_detector.detect_gaps()
    return {"total_gaps": len(gaps), "gaps": [g.model_dump() for g in gaps]}


@router.post("/math/calculate")
def calculate_approved_model(payload: MathCalcPayload, db: Session = Depends(get_db)):
    return safe_math_engine.evaluate_model(payload.model_name, payload.variable_values, db=db)


# --- Quantitative & Mechanism-Aware Reasoning v2 (WP7 / Student 2 Evaluation Contract) ---

@router.post("/reasoning/v2/forward")
def run_forward_reasoning_v2(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from app.reasoning.contracts import ReasoningForwardRequest
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningForwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid forward reasoning request: {exc}")
    res = reasoning_service.run_forward(req, db=db)
    return reasoning_service.to_evaluation_export(res)


@router.post("/reasoning/v2/backward")
def run_backward_reasoning_v2(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from app.reasoning.contracts import ReasoningBackwardRequest
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningBackwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid backward reasoning request: {exc}")
    res = reasoning_service.run_backward(req, db=db)
    return reasoning_service.to_evaluation_export(res)


@router.get("/reasoning/models")
def list_approved_reasoning_models(db: Session = Depends(get_db)):
    from app.models.database import MathematicalModelModel, ExtractedPropertyModel, ExtractedRelationshipModel
    from app.reasoning.model_registry import model_registry
    rows = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED").all()
    models_out = []
    for r in rows:
        try:
            spec = model_registry.load_from_db(db, r.id, approved_only=True)
            models_out.append({
                "model_id": r.id,
                "model_name": r.model_name,
                "equation": r.equation,
                "evaluable": spec is not None,
                "output": spec.output.model_dump() if spec else None,
                "inputs": [i.model_dump() for i in spec.inputs] if spec else [],
                "assumptions": spec.assumptions if spec else [],
                "evidence_ids": spec.evidence_ids if spec else [],
            })
        except Exception as exc:
            models_out.append({"model_id": r.id, "model_name": r.model_name, "equation": r.equation, "evaluable": False, "error": str(exc)})
    approved_props = db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.review_status == "APPROVED").count()
    approved_causal = db.query(ExtractedRelationshipModel).filter(
        ExtractedRelationshipModel.review_status == "APPROVED",
        ExtractedRelationshipModel.predicate.in_(["influences", "drives", "controls", "depends_on", "produces", "enables"]),
    ).count()
    return {
        "approved_models": models_out,
        "data_readiness": {
            "approved_models_count": len(models_out),
            "approved_properties_count": approved_props,
            "approved_causal_edges_count": approved_causal,
            "ready_for_production_quantitative": len(models_out) > 0 and approved_props > 0 and approved_causal > 0,
        },
    }


@router.get("/reasoning/models/{model_id}")
def get_reasoning_model_requirements(model_id: str, db: Session = Depends(get_db)):
    from app.reasoning.model_registry import model_registry
    try:
        spec = model_registry.load_from_db(db, model_id, approved_only=True)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not spec:
        raise HTTPException(status_code=404, detail=f"Approved model '{model_id}' not found.")
    return spec.model_dump()


@router.post("/reasoning/models/{model_id}/evaluate")
def evaluate_reasoning_model_v2(model_id: str, payload: Dict[str, Any], db: Session = Depends(get_db)):
    from app.reasoning.contracts import QuantityValue
    from app.reasoning.model_registry import model_registry
    from app.reasoning.sensitivity import compute_local_sensitivity
    from app.reasoning.solver import evaluate_model_spec
    try:
        spec = model_registry.load_from_db(db, model_id, approved_only=True)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not spec:
        raise HTTPException(status_code=404, detail=f"Approved model '{model_id}' not found.")
    try:
        base_inputs = {k: QuantityValue(**v) for k, v in (payload.get("baseline") or {}).items()}
        chg_raw = payload.get("changed")
        chg_inputs = {k: QuantityValue(**v) for k, v in chg_raw.items()} if chg_raw else None
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid quantity inputs: {exc}")
    trace = evaluate_model_spec(spec, base_inputs, changed_inputs=chg_inputs, context=payload.get("context"), approved_only=True)
    sens_param = payload.get("sensitivity_parameter")
    if sens_param and trace.status_code.value == "OK":
        try:
            trace.sensitivity = compute_local_sensitivity(spec, base_inputs, sens_param, context=payload.get("context"))
        except Exception:
            pass
    return trace.model_dump(mode="json")


@router.post("/reasoning/synthetic-demo/forward")
def run_synthetic_forward_demo(payload: Dict[str, Any]):
    """Isolated synthetic conduction software test endpoint (fixture_only=true, never touches production DB)."""
    from app.reasoning.contracts import ReasoningForwardRequest
    from app.reasoning.fixtures import build_synthetic_conduction_snapshot
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningForwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid synthetic forward request: {exc}")
    snap = build_synthetic_conduction_snapshot()
    res = reasoning_service.run_forward(req, snapshot=snap)
    return reasoning_service.to_evaluation_export(res)


@router.post("/reasoning/synthetic-demo/backward")
def run_synthetic_backward_demo(payload: Dict[str, Any]):
    """Isolated synthetic conduction software test endpoint (fixture_only=true, never touches production DB)."""
    from app.reasoning.contracts import ReasoningBackwardRequest
    from app.reasoning.fixtures import build_synthetic_conduction_snapshot
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningBackwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid synthetic backward request: {exc}")
    snap = build_synthetic_conduction_snapshot()
    res = reasoning_service.run_backward(req, snapshot=snap)
    return reasoning_service.to_evaluation_export(res)


@router.get("/innovation/opportunities")
def get_innovation_opportunities(domain: Optional[str] = None, db: Session = Depends(get_db)):
    opps = innovation_engine.discover_opportunities(domain, db=db)
    return {"total": len(opps), "opportunities": [o.to_dict() for o in opps]}


# --- Conversational AI Agent (Phase 12) ---

@router.get("/chat/sessions")
def list_chat_sessions(db: Session = Depends(get_db)):
    rows = db.query(ChatSessionModel).order_by(ChatSessionModel.updated_at.desc()).limit(20).all()
    return [
        {
            "id": s.id,
            "title": s.title,
            "provider": s.provider,
            "model": s.model,
            "updated_at": s.updated_at.isoformat() if s.updated_at else None,
        }
        for s in rows
    ]


@router.get("/chat/sessions/{session_id}")
def get_chat_session_messages(session_id: str, db: Session = Depends(get_db)):
    s = db.query(ChatSessionModel).filter(ChatSessionModel.id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Chat session not found")
    msgs = db.query(ChatMessageModel).filter(ChatMessageModel.session_id == session_id).order_by(ChatMessageModel.created_at.asc()).all()
    return {
        "session": {"id": s.id, "title": s.title, "provider": s.provider, "model": s.model},
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls": json.loads(m.tool_calls_json) if m.tool_calls_json else [],
                "status": m.status,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ],
    }


@router.post("/chat/message")
def send_chat_message(payload: ChatRequestPayload, db: Session = Depends(get_db)):
    return conversational_agent.chat(
        user_message=payload.message,
        db=db,
        session_id=payload.session_id,
        provider=payload.provider,
        model=payload.model,
    )


# --- Customized Reports (Phase 13) ---

@router.get("/reports")
def list_saved_reports(db: Session = Depends(get_db)):
    return {"reports": report_generator.list_reports(db)}


@router.post("/reports/generate")
def generate_custom_report(payload: ReportGeneratePayload, db: Session = Depends(get_db)):
    return report_generator.generate_report(
        report_type=payload.report_type,
        user_objective=payload.user_objective,
        db=db,
        target_entity=payload.target_entity,
        limitation_or_change=payload.limitation_or_change,
    )


@router.get("/reports/{report_id}")
def get_saved_report(report_id: str, db: Session = Depends(get_db)):
    row = db.query(InnovationReportModel).filter(InnovationReportModel.id == report_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    return {**json.loads(row.content_json), "markdown": row.markdown_content, "html_path": row.html_path}


@router.get("/reports/{report_id}/download")
def download_saved_report_html(report_id: str, db: Session = Depends(get_db)):
    row = db.query(InnovationReportModel).filter(InnovationReportModel.id == report_id).first()
    if not row or not row.html_path or not Path(row.html_path).exists():
        raise HTTPException(status_code=404, detail="Report HTML file not found")
    return FileResponse(row.html_path, media_type="text/html", filename=f"chainreaction_report_{report_id[:8]}.html")


# --- Temporary Supabase Storage, Cleanup & DB Backups ---

@router.get("/storage/status")
def get_storage_and_archive_status(db: Session = Depends(get_db)):
    return {
        "temp_storage": temp_storage.get_storage_usage(db),
        "cleanup_preview": cleanup_manager.run_cleanup(db, dry_run=True),
        "backups": database_backup_service.list_backups(db, limit=10),
    }


@router.get("/cloud/status")
def get_cloud_infrastructure_status(db: Session = Depends(get_db)):
    import shutil
    from app.ai.inference_scheduler import inference_scheduler
    from app.core.config import BASE_DIR
    from app.providers.ollama_client import OllamaProviderAdapter
    from infrastructure.recover import inspect_resources

    ollama_adapter = OllamaProviderAdapter()
    ollama_health = ollama_adapter.health_check() if settings.OLLAMA_ENABLED else {"healthy": False, "reason": "OLLAMA_ENABLED is false", "models": []}
    disk = shutil.disk_usage(str(BASE_DIR))
    sys_resources = {
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "disk_total_gb": round(disk.total / (1024 ** 3), 2),
    }
    try:
        import psutil  # type: ignore
        vm = psutil.virtual_memory()
        sys_resources["cpu_percent"] = psutil.cpu_percent(interval=0.05)
        sys_resources["ram_used_gb"] = round(vm.used / (1024 ** 3), 2)
        sys_resources["ram_total_gb"] = round(vm.total / (1024 ** 3), 2)
    except ImportError:
        pass

    return {
        "background_provider": settings.BACKGROUND_AGENT_PROVIDER,
        "conversational_provider": settings.CONVERSATIONAL_AGENT_PROVIDER,
        "ollama": {
            "readiness": settings.evaluate_ollama_readiness(),
            "health": ollama_health,
            "chat_model": settings.OLLAMA_CHAT_MODEL,
            "primary_model": settings.OLLAMA_PRIMARY_MODEL,
            "light_model": settings.OLLAMA_LIGHT_MODEL,
            "context_window": settings.OLLAMA_CONTEXT_WINDOW,
            "scheduler": inference_scheduler.get_status(),
        },
        "infrastructure": inspect_resources(),
        "temp_storage": temp_storage.get_storage_usage(db),
        "cleanup_preview": cleanup_manager.run_cleanup(db, dry_run=True),
        "system_resources": sys_resources,
    }


@router.post("/storage/cleanup-pending")
def cleanup_pending_documents_now(dry_run: bool = False, db: Session = Depends(get_db)):
    return cleanup_manager.run_cleanup(db, dry_run=dry_run)


@router.post("/documents/{doc_id}/release-source")
def release_document_source_for_cleanup(
    doc_id: str,
    reviewer: str = Query("human_expert"),
    db: Session = Depends(get_db),
):
    doc = db.query(DocumentRecord).filter(DocumentRecord.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    doc.source_review_released = True
    doc.source_review_released_by = reviewer
    doc.source_review_released_at = utcnow()
    db.commit()
    return {
        "document_id": doc.id,
        "source_review_released": True,
        "released_by": reviewer,
        "cleanup_evaluation": cleanup_manager.evaluate_document_cleanup(db, doc),
    }


@router.get("/documents/{doc_id}/temp-source-url")
def get_document_temp_source_url(doc_id: str, db: Session = Depends(get_db)):
    doc = db.query(DocumentRecord).filter(DocumentRecord.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    if doc.temp_deleted_at is not None or not doc.temp_storage_key:
        return {
            "document_id": doc.id,
            "available": False,
            "status": "SOURCE_FILE_REMOVED_AFTER_PROCESSING" if doc.temp_deleted_at else doc.lifecycle_status,
            "external_url": doc.url,
            "signed_url": None,
        }
    signed = temp_storage.create_signed_url(
        doc.temp_storage_bucket or settings.SUPABASE_TEMP_STORAGE_BUCKET,
        doc.temp_storage_key,
        expires_in=300,
    )
    return {
        "document_id": doc.id,
        "available": bool(signed),
        "status": doc.lifecycle_status,
        "external_url": doc.url,
        "signed_url": signed,
    }


@router.get("/workers/status")
def get_shared_workers_status(db: Session = Depends(get_db)):
    from app.models.database import WorkerRegistrationModel
    workers = db.query(WorkerRegistrationModel).order_by(WorkerRegistrationModel.last_heartbeat_at.desc()).all()
    lease = master_orchestrator.get_scheduler_lease()
    return {
        "local_worker_id": settings.get_persistent_worker_id(),
        "scheduler_lease": lease,
        "workers": [
            {
                "worker_id": w.worker_id,
                "hostname": w.hostname,
                "platform": w.platform,
                "ollama_model": w.ollama_model,
                "status": w.status,
                "is_scheduler_owner": w.is_scheduler_owner,
                "current_job_id": w.current_job_id,
                "last_heartbeat_at": w.last_heartbeat_at.isoformat() if w.last_heartbeat_at else None,
            }
            for w in workers
        ],
    }


@router.get("/backups")
def list_db_backups(db: Session = Depends(get_db)):
    return {"backups": database_backup_service.list_backups(db)}


@router.post("/backups/create")
def create_db_backup(db: Session = Depends(get_db)):
    rec = database_backup_service.create_backup(db, tag="manual")
    return {
        "id": rec.id,
        "filename": rec.filename,
        "integrity_check": rec.integrity_check,
        "archive_status": rec.archive_status,
        "file_size": rec.file_size,
    }


# --- Jobs & Monitoring (Phase 4) ---

@router.get("/jobs")
def list_background_jobs(status: Optional[str] = None):
    return job_queue.list_jobs(limit=30, status=status)


@router.get("/jobs/{job_id}")
def get_background_job(job_id: str):
    job = job_queue.get_job_status(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


@router.post("/jobs/{job_id}/pause")
def pause_background_job(job_id: str):
    return {"job_id": job_id, "paused": job_queue.pause_job(job_id)}


@router.post("/jobs/{job_id}/resume")
def resume_background_job(job_id: str):
    return {"job_id": job_id, "resumed": job_queue.resume_job(job_id)}


@router.post("/jobs/{job_id}/retry")
def retry_background_job(job_id: str):
    return {"job_id": job_id, "retried": job_queue.retry_job(job_id)}


@router.post("/jobs/{job_id}/cancel")
def cancel_background_job(job_id: str):
    return {"job_id": job_id, "cancelled": job_queue.cancel_job(job_id)}


@router.get("/settings")
def get_system_settings():
    return {
        "project_name": settings.APP_NAME,
        "version": settings.VERSION,
        "database_backend": "postgresql" if settings.is_postgresql else "sqlite",
        "database_schema": settings.DATABASE_SCHEMA if settings.is_postgresql else "main",
        "neo4j_enabled": settings.NEO4J_ENABLED,
        "max_worker_concurrency": settings.MAX_BACKGROUND_WORKERS,
        "gemini_chat_model": settings.GEMINI_CHAT_MODEL,
        "gemini_chat_key_configured": bool(settings.GEMINI_CHAT_API_KEY),
        "gemini_chat_key_masked": get_masked_key(settings.GEMINI_CHAT_API_KEY),
        "gemini_forger_model": settings.GEMINI_FORGER_MODEL,
        "gemini_forger_key_configured": bool(settings.GEMINI_FORGER_API_KEY),
        "gemini_forger_key_masked": get_masked_key(settings.GEMINI_FORGER_API_KEY),
        "gemini_model": settings.GEMINI_CHAT_MODEL,
        "gemini_key_configured": bool(settings.GEMINI_CHAT_API_KEY or settings.GEMINI_FORGER_API_KEY),
        "gemini_key_masked": get_masked_key(settings.GEMINI_CHAT_API_KEY or settings.GEMINI_FORGER_API_KEY),
        "groq_enabled": settings.GROQ_ENABLED,
        "groq_model": settings.GROQ_MODEL,
        "groq_light_model": settings.GROQ_LIGHT_MODEL,
        "groq_key_configured": bool(settings.GROQ_API_KEY),
        "groq_key_masked": get_masked_key(settings.GROQ_API_KEY),
        "live_ai_enabled": settings.LIVE_AI_ENABLED,
        "free_tier_confirmed": settings.FREE_TIER_CONFIRMED,
        "gemini_chat_free_tier_confirmed": settings.GEMINI_CHAT_FREE_TIER_CONFIRMED,
        "gemini_forger_free_tier_confirmed": settings.GEMINI_FORGER_FREE_TIER_CONFIRMED,
        "allow_paid_fallback": settings.ALLOW_PAID_FALLBACK,
        "document_storage": settings.DOCUMENT_STORAGE_PATH,
        "temp_storage_path": settings.TEMP_STORAGE_PATH,
        "supabase_temp_storage_bucket": settings.SUPABASE_TEMP_STORAGE_BUCKET,
        "supabase_temp_storage_enabled": settings.SUPABASE_TEMP_STORAGE_ENABLED,
        "document_retention_mode": settings.DOCUMENT_RETENTION_MODE,
        "rate_limit_delay_sec": settings.SOURCE_RATE_LIMIT_DELAY_SECONDS,
    }
