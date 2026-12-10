"""FastAPI REST API Routes for the ChainReaction Innovation Platform."""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import networkx as nx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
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
from app.core.access import is_development
from app.core.config import get_masked_key, settings
from app.core.development_status import development_status
from app.database.session import get_db
from app.extraction.gemini_client import gemini_client
from app.graph.manager import graph_manager
from app.innovation.analysis import InnovationAnalysisRequest, analyze_innovation
from app.innovation.opportunity_engine import innovation_engine
from app.jobs.queue import job_queue
from app.jobs.workers import run_discovery_and_extraction_job
from app.reasoning.semantics import get_predicate_semantics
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
from app.reasoning.repository_adapter import count_scientific_coverage, load_db_snapshot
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
from app.validation.evidence_validator import is_reviewable_source_evidence
from app.validation.automatic_knowledge import ACCEPTED_EVIDENCE_STATES, relationship_passage_supports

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
def get_overview_statistics(request: Request, db: Session = Depends(get_db)):
    """Real backend metrics across sources, documents, six-layer KB, agents, and quotas."""
    graph_stats = get_graph_coverage(db)["knowledge_graph"]
    if getattr(request.state, "role", "operator") == "member":
        return {"knowledge_graph": graph_stats}
    entity = ExtractedEntityModel
    def count(model, *criteria):
        return select(func.count()).select_from(model).where(*criteria).scalar_subquery()

    category_counts = dict(db.execute(select(DocumentRecord.source_category, func.count()).group_by(DocumentRecord.source_category)).all())
    entity_count, prop_count, rel_count, model_count, pending_reviews, approved_entities, active_jobs, open_gaps = db.execute(select(
        count(entity), count(ExtractedPropertyModel), count(ExtractedRelationshipModel), count(MathematicalModelModel),
        count(entity, entity.review_status.in_(["PENDING", "NEEDS_REVIEW"])),
        count(entity, entity.review_status == "APPROVED"),
        count(ProcessingJobModel, ProcessingJobModel.status.in_(["PENDING", "QUEUED", "RUNNING"])),
        count(KnowledgeGapModel, KnowledgeGapModel.status.in_(["OPEN", "PLANNED"])),
    )).one()

    return {
        "sources": {
            "total_adapters": len(source_registry.list_adapters()),
            "categories": 5,
        },
        "documents": {
            "total": sum(category_counts.values()),
            "research_papers": category_counts.get("category1_papers", 0),
            "patents": category_counts.get("category2_patents", 0),
            "datasheets": category_counts.get("category3_datasheets", 0),
            "technical_reports": category_counts.get("category4_reports", 0),
            "scientific_datasets": category_counts.get("category5_scientific", 0),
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
        "knowledge_graph": graph_stats,
        "operations": {"active_background_jobs": active_jobs},
    }


@router.get("/graph/coverage")
def get_graph_coverage(db: Session = Depends(get_db), include_inventory: bool = False):
    result = {"knowledge_graph": count_scientific_coverage(db)}
    if include_inventory:
        totals = {}
        owner_approved = 0
        pending = 0
        for name, model in (
            ("entities", ExtractedEntityModel), ("relationships", ExtractedRelationshipModel),
            ("properties", ExtractedPropertyModel), ("models", MathematicalModelModel),
        ):
            states = dict(db.query(model.review_status, func.count()).group_by(model.review_status).all())
            totals[name] = sum(states.values())
            owner_approved += states.get("APPROVED_BY_OWNER", 0)
            pending += states.get("PENDING", 0) + states.get("NEEDS_REVIEW", 0)
        result["inventory"] = totals
        result["review"] = {"automatic": True, "owner_approved": owner_approved, "pending": pending}
    return result


@router.post("/discovery/plan")
def plan_discovery_query(query: str = Query(..., description="Engineering query or topic")):
    return discovery_engine.plan_query(query).model_dump()


@router.post("/discovery/search")
def start_discovery_job(
    request: Request,
    query: str = Query(..., min_length=1, max_length=500, description="Engineering topic to discover"),
    categories: Optional[List[str]] = Query(None, description="Categories to target"),
    max_results: int = Query(5, ge=1, le=20, description="Maximum results per source"),
):
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(status_code=400, detail="Discovery query must not be empty.")
    owner = getattr(request.state, "reviewer", "local_operator")
    scope = json.dumps([owner, " ".join(cleaned_query.casefold().split()), sorted(set(categories or [])), max_results])
    job_id = job_queue.submit_job(
        job_type="DISCOVERY_AND_EXTRACTION",
        query=cleaned_query,
        worker_func=run_discovery_and_extraction_job,
        config={"categories": categories, "max_results": max_results},
        agent_role="user_discovery_worker",
        research_objective=f"User-directed discovery: {cleaned_query}",
        priority=1,
        input_refs={"requested_by": owner},
        dedup_key="user-discovery:" + hashlib.sha256(scope.encode()).hexdigest(),
    )
    return {"job_id": job_id, "status": "PENDING", "priority": 1, "query": cleaned_query}


@router.get("/discovery/stage-summary")
def get_discovery_stage_summary(db: Session = Depends(get_db)):
    def _cnt(model, *criteria):
        return select(func.count()).select_from(model).where(*criteria).scalar_subquery()

    (
        docs_total,
        docs_downloaded,
        docs_temp_stored,
        docs_temp_deleted,
        docs_preprocessed,
        docs_awaiting_ext,
        docs_extracted,
        failed_jobs,
        waiting_quota_jobs,
        ent_total,
        rel_total,
        mod_total,
        ent_wait,
        rel_wait,
        mod_wait,
    ) = db.execute(select(
        _cnt(DocumentRecord),
        _cnt(DocumentRecord, DocumentRecord.download_status == "DOWNLOADED"),
        _cnt(DocumentRecord, DocumentRecord.temp_storage_key.isnot(None), DocumentRecord.temp_deleted_at.is_(None)),
        _cnt(DocumentRecord, DocumentRecord.temp_deleted_at.isnot(None)),
        _cnt(DocumentRecord, DocumentRecord.processing_status == "PROCESSED"),
        _cnt(DocumentRecord, DocumentRecord.extraction_status == "PENDING"),
        _cnt(DocumentRecord, DocumentRecord.extraction_status == "EXTRACTED"),
        _cnt(ProcessingJobModel, ProcessingJobModel.status == "FAILED"),
        _cnt(ProcessingJobModel, ProcessingJobModel.status == "WAITING_FOR_QUOTA"),
        _cnt(ExtractedEntityModel),
        _cnt(ExtractedRelationshipModel),
        _cnt(MathematicalModelModel),
        _cnt(ExtractedEntityModel, ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])),
        _cnt(ExtractedRelationshipModel, ExtractedRelationshipModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])),
        _cnt(MathematicalModelModel, MathematicalModelModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])),
    )).one()

    running_stages = [
        st for (st,) in db.query(ProcessingJobModel.current_stage).filter(ProcessingJobModel.status == "RUNNING").all()
    ]
    extracting_now = sum(1 for st in running_stages if st == "EXTRACTION")
    completed_job_rows = db.query(ProcessingJobModel.checkpoint_json).filter(ProcessingJobModel.status == "COMPLETED").all()
    completed_with_issues_jobs = 0
    for (ck_raw,) in completed_job_rows:
        try:
            ck = json.loads(ck_raw or "{}")
        except Exception:
            ck = {}
        if (
            ck.get("outcome_status") == "COMPLETED_WITH_ISSUES"
            or (ck.get("stage_states") or {}).get("extraction") == "PARTIAL"
            or bool(ck.get("failed_extraction_document_ids"))
        ):
            completed_with_issues_jobs += 1
    completed_jobs = len(completed_job_rows) - completed_with_issues_jobs
    next_retry_job = (
        db.query(ProcessingJobModel.next_eligible_at)
        .filter(ProcessingJobModel.status == "WAITING_FOR_QUOTA", ProcessingJobModel.next_eligible_at.isnot(None))
        .order_by(ProcessingJobModel.next_eligible_at.asc())
        .first()
    )

    return {
        "source_discovery_status": "RUNNING" if any(st == "DISCOVERY" for st in running_stages) else "IDLE",
        "documents_discovered": docs_total,
        "documents_downloaded": docs_downloaded,
        "documents_temp_stored": docs_temp_stored,
        "documents_temp_deleted": docs_temp_deleted,
        "documents_preprocessed": docs_preprocessed,
        "documents_awaiting_extraction": docs_awaiting_ext,
        "documents_currently_extracting": extracting_now,
        "documents_extracted": docs_extracted,
        "extracted_records": ent_total + rel_total + mod_total,
        "candidates_awaiting_review": ent_wait + rel_wait + mod_wait,
        "completed_jobs": completed_jobs,
        "completed_with_issues_jobs": completed_with_issues_jobs,
        "failed_jobs": failed_jobs,
        "waiting_for_quota_jobs": waiting_quota_jobs,
        "next_eligible_retry_at": next_retry_job[0].isoformat() if next_retry_job and next_retry_job[0] else None,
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
                "lifecycle_status": d.lifecycle_status,
                "source_review_released": bool(d.source_review_released and d.source_review_released_by != "evidence_persistence_gate"),
                "temp_deleted_at": d.temp_deleted_at.isoformat() if d.temp_deleted_at else None,
                "has_temporary_source": bool((d.temp_storage_key and not d.temp_deleted_at) or d.file_path or d.full_text_path),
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


@router.get("/ai/activity")
def get_ai_activity():
    groq = quota_manager.get_provider_status("groq")
    local = ai_gateway.get_ollama_health()
    fallback_models = [settings.OLLAMA_PRIMARY_MODEL]
    background = settings.BACKGROUND_AGENT_PROVIDER.strip().lower()
    return {
        **quota_manager.get_inference_activity(),
        "chat_provider": settings.CONVERSATIONAL_AGENT_PROVIDER,
        "research_provider": "groq" if settings.GROQ_RESEARCH_EXTRACTION else background,
        "research_model": (
            settings.GROQ_LIGHT_MODEL if (settings.GROQ_RESEARCH_EXTRACTION or background == "groq")
            else settings.OLLAMA_PRIMARY_MODEL if background == "ollama" else settings.GEMINI_FORGER_MODEL
        ),
        "groq": {
            "configured": groq["live_eligible"] and ai_gateway.is_configured("groq"),
            "blockers": groq["blockers"],
            "usage_estimates": groq["usage_estimates"],
            "provider_reported": groq["provider_reported"],
            "cooldown_until": groq["circuit_breaker"]["cooldown_until"],
        },
        "ollama": {
            "healthy": local["healthy"],
            "fallback_models": [{"name": model, "installed": model in local["models"]} for model in fallback_models],
        },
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
            detail={"message": "Groq is disabled (GROQ_ENABLED=false).", "blockers": ["GROQ_DISABLED"]},
        )
    target_workload = (workload or (AIWorkload.FORGER.value if provider == "groq" else AIWorkload.CHAT.value)).upper()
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
        max_output_tokens=128 if provider == "groq" else 16,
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


def _review_evidence_query(db: Session, column, target_id: str):
    query = db.query(EvidenceRecordModel).filter(column == target_id)
    if column is EvidenceRecordModel.entity_id:
        query = query.filter(EvidenceRecordModel.property_id.is_(None))
    return query


@router.get("/reviews/pending")
def list_pending_reviews(
    extraction_provider: Optional[str] = None,
    extraction_model: Optional[str] = None,
    layer: Optional[str] = None,
    source_category: Optional[str] = None,
    validation_status: Optional[str] = None,
    job_id: Optional[str] = None,
    approvable_only: bool = False,
    db: Session = Depends(get_db),
):
    job_doc_ids: Optional[List[str]] = None
    if job_id:
        job_row = db.get(ProcessingJobModel, job_id)
        if not job_row:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        try:
            ck = json.loads(job_row.checkpoint_json or "{}")
        except Exception:
            ck = {}
        job_doc_ids = list(ck.get("collected_doc_ids") or ([job_row.document_id] if job_row.document_id else []))

    def _approvable_exists(model, column):
        sub = db.query(EvidenceRecordModel.id).filter(
            column == model.id,
            EvidenceRecordModel.validation_status.in_(["VERIFIED_PASSAGE", "VERIFIED"]),
            EvidenceRecordModel.is_heuristic_generated.is_not(True),
        )
        if column is EvidenceRecordModel.entity_id:
            sub = sub.filter(EvidenceRecordModel.property_id.is_(None))
        return sub.exists()

    def _review_queue(model, column):
        new_evidence = db.query(EvidenceRecordModel.id).filter(
            column == model.id,
            EvidenceRecordModel.human_review_status.in_(["PENDING", "NEEDS_REVIEW"]),
            EvidenceRecordModel.validation_status.in_(["VERIFIED_PASSAGE", "VERIFIED"]),
            EvidenceRecordModel.is_heuristic_generated.is_not(True),
        )
        if column is EvidenceRecordModel.entity_id:
            new_evidence = new_evidence.filter(EvidenceRecordModel.property_id.is_(None))
        q = db.query(model).filter(
            model.review_status.in_(["PENDING", "NEEDS_REVIEW", "INSUFFICIENT_EVIDENCE", "WITHHELD"])
            | ((model.review_status == "APPROVED") & new_evidence.exists())
        )
        if approvable_only:
            q = q.filter(_approvable_exists(model, column))
        if job_doc_ids is not None:
            q = q.filter(model.document_id.in_(job_doc_ids)) if job_doc_ids else q.filter(False)
        return q

    ent_q = _review_queue(ExtractedEntityModel, EvidenceRecordModel.entity_id)
    if extraction_model:
        ent_q = ent_q.filter(ExtractedEntityModel.extraction_model == extraction_model)
    if layer:
        ent_q = ent_q.filter(ExtractedEntityModel.layer == layer)
    entities = ent_q.order_by(_approvable_exists(ExtractedEntityModel, EvidenceRecordModel.entity_id).desc(), ExtractedEntityModel.created_at.desc()).limit(60).all()

    rel_q = _review_queue(ExtractedRelationshipModel, EvidenceRecordModel.relationship_id)
    if extraction_model:
        rel_q = rel_q.filter(ExtractedRelationshipModel.extraction_model == extraction_model)
    rels = rel_q.order_by(_approvable_exists(ExtractedRelationshipModel, EvidenceRecordModel.relationship_id).desc(), ExtractedRelationshipModel.created_at.desc()).limit(60).all()

    mod_q = _review_queue(MathematicalModelModel, EvidenceRecordModel.model_id)
    if extraction_model:
        mod_q = mod_q.filter(MathematicalModelModel.extraction_model == extraction_model)
    models = mod_q.order_by(_approvable_exists(MathematicalModelModel, EvidenceRecordModel.model_id).desc(), MathematicalModelModel.created_at.desc()).limit(40).all()

    prop_q = _review_queue(ExtractedPropertyModel, EvidenceRecordModel.property_id)
    if extraction_model:
        prop_q = prop_q.filter(ExtractedPropertyModel.extraction_model == extraction_model)
    properties = prop_q.order_by(_approvable_exists(ExtractedPropertyModel, EvidenceRecordModel.property_id).desc(), ExtractedPropertyModel.created_at.desc()).limit(40).all()

    rel_ids = [r.id for r in rels]
    ent_ids = list({e.id for e in entities} | {r.source_entity_id for r in rels} | {r.target_entity_id for r in rels})
    mod_ids = [m.id for m in models]
    prop_ids = [p.id for p in properties]

    rel_ev_map: Dict[str, List[EvidenceRecordModel]] = {}
    if rel_ids:
        for ev in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.relationship_id.in_(rel_ids))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            rel_ev_map.setdefault(ev.relationship_id, []).append(ev)

    ent_ev_map: Dict[str, List[EvidenceRecordModel]] = {}
    if ent_ids:
        for ev in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.entity_id.in_(ent_ids), EvidenceRecordModel.property_id.is_(None))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            ent_ev_map.setdefault(ev.entity_id, []).append(ev)

    mod_ev_map: Dict[str, List[EvidenceRecordModel]] = {}
    if mod_ids:
        for ev in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.model_id.in_(mod_ids))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            mod_ev_map.setdefault(ev.model_id, []).append(ev)

    prop_ev_map: Dict[str, List[EvidenceRecordModel]] = {}
    if prop_ids:
        for ev in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.property_id.in_(prop_ids))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            prop_ev_map.setdefault(ev.property_id, []).append(ev)

    endpoint_ents = (
        {e.id: e for e in db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id.in_(ent_ids)).all()}
        if ent_ids else {}
    )
    all_ev_doc_ids = list({
        ev.document_id
        for bucket in (rel_ev_map, ent_ev_map, mod_ev_map, prop_ev_map)
        for ev_list in bucket.values()
        for ev in ev_list
        if ev.document_id
    })
    doc_cat_map = (
        {d.id: d.source_category for d in db.query(DocumentRecord.id, DocumentRecord.source_category).filter(DocumentRecord.id.in_(all_ev_doc_ids)).all()}
        if all_ev_doc_ids else {}
    )

    def _ev_from_options(options: List[EvidenceRecordModel]):
        ev = next((item for item in options if item.human_review_status in {"PENDING", "NEEDS_REVIEW"}
                   and is_reviewable_source_evidence(item)), options[0] if options else None)
        if not ev:
            return None
        return {
            "id": ev.id,
            "approvable": is_reviewable_source_evidence(ev),
            "source_title": ev.source_title,
            "original_url": ev.original_url,
            "passage": ev.supporting_passage,
            "validation_status": ev.validation_status,
            "validation_notes": ev.validation_notes,
            "is_heuristic_generated": ev.is_heuristic_generated,
            "extraction_provider": ev.extraction_provider,
            "extraction_model": ev.extraction_model,
            "source_category": doc_cat_map.get(ev.document_id) if ev.document_id else None,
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
        ev_dict = _ev_from_options(rel_ev_map.get(r.id, []))
        if not _matches_ev_filters(ev_dict, r.extraction_method):
            continue
        s = endpoint_ents.get(r.source_entity_id)
        t = endpoint_ents.get(r.target_entity_id)
        src_ev = _ev_from_options(ent_ev_map.get(r.source_entity_id, [])) if s and s.review_status != "APPROVED" else None
        tgt_ev = _ev_from_options(ent_ev_map.get(r.target_entity_id, [])) if t and t.review_status != "APPROVED" else None
        rel_items.append({
            "id": r.id,
            "source_entity_id": r.source_entity_id,
            "source": s.name if s else r.source_entity_id,
            "source_review_status": s.review_status if s else None,
            "source_approvable_evidence_id": src_ev["id"] if (src_ev and src_ev.get("approvable")) else None,
            "predicate": r.predicate,
            "target_entity_id": r.target_entity_id,
            "target": t.name if t else r.target_entity_id,
            "target_review_status": t.review_status if t else None,
            "target_approvable_evidence_id": tgt_ev["id"] if (tgt_ev and tgt_ev.get("approvable")) else None,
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
        ev_dict = _ev_from_options(ent_ev_map.get(e.id, []))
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
        ev_dict = _ev_from_options(mod_ev_map.get(m.id, []))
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
        "pending_properties": [
            {"id": p.id, "property_name": p.property_name, "value": p.value, "unit": p.unit,
             "entity_id": p.entity_id, "review_status": p.review_status, "evidence": ev}
            for p in properties
            if _matches_ev_filters(ev := _ev_from_options(prop_ev_map.get(p.id, [])), p.extraction_method)
        ],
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


@router.post("/reviews/{target_type}/{target_id}/action", include_in_schema=False)
def retired_review_action(target_type: str, target_id: str):
    raise HTTPException(status_code=410, detail="Evidence decisions are automatic. Submit a source-supported research run to reassess a claim.")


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
    request: Request,
    center: Optional[str] = None,
    depth: int = Query(2, ge=1, le=5),
    approved_only: bool = Query(True),
    reviewed_evidence_only: bool = Query(False),
    inventory: bool = False,
    db: Session = Depends(get_db),
):
    role = getattr(request.state, "role", "operator")
    if inventory and role != "operator":
        raise HTTPException(status_code=403, detail="Stored graph records are available to operators.")
    if not inventory and not reviewed_evidence_only and role != "member":
        return graph_manager.get_subgraph(center_node=center, depth=depth, approved_only=approved_only)

    snapshot = load_db_snapshot(db, approved_only=False) if inventory else _reviewed_reasoning_snapshot(db)
    graph = nx.Graph()
    graph.add_nodes_from(snapshot.entities_by_id)
    graph.add_edges_from((edge.source_id, edge.target_id) for edge in snapshot.edges if not edge.has_conflict)
    selected = set(graph)
    if center:
        entity_id = snapshot.resolve_entity_id(entity_id=center, entity_name=center)
        selected = set(nx.single_source_shortest_path_length(graph, entity_id, cutoff=depth)) if entity_id else set()
        if inventory and not entity_id:
            selected = {eid for eid, entity in snapshot.entities_by_id.items() if center.casefold() in entity["name"].casefold()}
            for eid in sorted(selected)[:8]:
                selected.update(graph.neighbors(eid))
    all_edges = [edge for edge in snapshot.edges if (inventory or not edge.has_conflict)
                 and edge.source_id in selected and edge.target_id in selected]
    limit_applied = False
    if inventory and (len(selected) > 150 or len(all_edges) > 80):
        limit_applied = True
        all_edges = sorted(all_edges, key=lambda edge: (edge.review_status != "APPROVED_BY_OWNER", edge.id))[:75]
        incident = {edge.source_id for edge in all_edges} | {edge.target_id for edge in all_edges}
        selected = incident | set(sorted(selected - incident)[:150 - len(incident)])
    nodes = [dict(entity, label=entity["name"], entity_id=eid) for eid, entity in snapshot.entities_by_id.items() if eid in selected]
    edges = [{"id": edge.id, "from": edge.source_id, "to": edge.target_id, "label": edge.predicate,
              "predicate": edge.predicate, "review_status": edge.review_status, "explanation": edge.explanation,
              "evidence": "" if inventory else "\n".join(edge.supporting_passages)} for edge in all_edges]
    return {"nodes": nodes, "edges": edges, "stats": {"total_nodes": len(nodes), "total_edges": len(edges)},
            "mode": "stored" if inventory else "validated", "limited": limit_applied}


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

def _reviewed_reasoning_snapshot(db: Session):
    snapshot = load_db_snapshot(db, scientific_only=True)
    snapshot.edges = [edge for edge in snapshot.edges if edge.evidence_ids and edge.explanation.strip()]
    return snapshot


@router.post("/reasoning/v2/forward")
def run_forward_reasoning_v2(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from app.reasoning.contracts import ReasoningForwardRequest
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningForwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid forward reasoning request: {exc}")
    req.approved_only = True
    res = reasoning_service.run_forward(req, snapshot=_reviewed_reasoning_snapshot(db))
    return reasoning_service.to_evaluation_export(res)


@router.post("/reasoning/v2/backward")
def run_backward_reasoning_v2(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from app.reasoning.contracts import ReasoningBackwardRequest
    from app.reasoning.service import reasoning_service
    try:
        req = ReasoningBackwardRequest(**payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid backward reasoning request: {exc}")
    req.approved_only = True
    res = reasoning_service.run_backward(req, snapshot=_reviewed_reasoning_snapshot(db))
    return reasoning_service.to_evaluation_export(res)


@router.get("/reasoning/models")
def list_approved_reasoning_models(db: Session = Depends(get_db)):
    from app.models.database import MathematicalModelModel, ExtractedPropertyModel, ExtractedRelationshipModel
    from app.reasoning.model_registry import model_registry
    rows = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED").all()
    models_out = []
    for r in rows:
        try:
            spec = model_registry.load_from_db(db, r.id, approved_only=True, require_reviewed_evidence=True)
            models_out.append({
                "model_id": r.id,
                "model_name": r.model_name,
                "equation": r.equation,
                "evaluable": spec is not None,
                "output": spec.output.model_dump() if spec else None,
                "inputs": [i.model_dump() for i in spec.inputs] if spec else [],
                "assumptions": spec.assumptions if spec else [],
                "evidence_ids": spec.evidence_ids if spec else [],
                "error": None if spec else "This model has no reviewed supporting passage eligible for calculation.",
            })
        except Exception as exc:
            models_out.append({"model_id": r.id, "model_name": r.model_name, "equation": r.equation, "evaluable": False, "error": str(exc)})
    approved_props = db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.review_status == "APPROVED").count()
    from app.reasoning.semantics import get_predicate_semantics
    snapshot = _reviewed_reasoning_snapshot(db)
    approved_causal = sum(1 for edge in snapshot.edges
        if get_predicate_semantics(edge.predicate).forward_allowed and not edge.has_conflict)
    return {
        "approved_models": models_out,
        "data_readiness": {
            "approved_models_count": len(models_out),
            "approved_properties_count": approved_props,
            "approved_causal_edges_count": approved_causal,
            "ready_for_production_quantitative": any(
                edge.model_id in snapshot.models for edge in snapshot.edges if edge.model_id and not edge.has_conflict
            ),
        },
    }


@router.get("/reasoning/models/{model_id}")
def get_reasoning_model_requirements(model_id: str, db: Session = Depends(get_db)):
    from app.reasoning.model_registry import model_registry
    try:
        spec = model_registry.load_from_db(db, model_id, approved_only=True, require_reviewed_evidence=True)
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
        spec = model_registry.load_from_db(db, model_id, approved_only=True, require_reviewed_evidence=True)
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


@router.post("/innovation/analyze")
def analyze_innovation_description(payload: InnovationAnalysisRequest, request: Request, db: Session = Depends(get_db)):
    result = analyze_innovation(db, payload)
    if payload.include_research_details and payload.description.strip(' "') and getattr(request.state, "role", "operator") != "member":
        topic = " ".join(payload.description.split()).strip(' "')[:500].casefold()
        owner = getattr(request.state, "reviewer", "local_operator")
        saved_jobs = (db.query(ProcessingJobModel)
            .filter(ProcessingJobModel.status == "COMPLETED", ProcessingJobModel.job_type == "DISCOVERY_AND_EXTRACTION",
                    func.lower(func.trim(ProcessingJobModel.query, ' "')).endswith(topic, autoescape=True))
            .order_by(ProcessingJobModel.completed_at.desc(), ProcessingJobModel.created_at.desc())
            .limit(12).all())
        for job in saved_jobs:
            if json.loads(job.input_refs_json or "{}").get("requested_by") != owner:
                continue
            result["research_details"] = get_job_candidates_trace(job.id, request, db)
            break
    if payload.research_if_missing and payload.scenario is None and result["research_query"]:
        result["research_job"] = start_discovery_job(
            request, query=result["research_query"],
            categories=["category1_papers", "category3_datasheets", "category4_reports", "category5_scientific"], max_results=2,
        )
    return result


@router.get("/development/status", include_in_schema=False)
def get_development_status(db: Session = Depends(get_db)):
    if not is_development():
        raise HTTPException(status_code=404, detail="Development status is unavailable.")
    return development_status(db)


@router.get("/access", include_in_schema=False)
def get_access_role(request: Request):
    return {"role": getattr(request.state, "role", "operator")}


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
    request: Request,
    db: Session = Depends(get_db),
):
    doc = db.query(DocumentRecord).filter(DocumentRecord.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    if not doc.source_review_released or doc.source_review_released_by == "evidence_persistence_gate":
        doc.source_review_released = True
        doc.source_review_released_by = getattr(request.state, "reviewer", "local_operator")
        evaluation = cleanup_manager.evaluate_document_cleanup(db, doc)
        if not evaluation["eligible"]:
            db.rollback()
            raise HTTPException(status_code=409, detail=" ".join(evaluation["reasons"]))
        doc.source_review_released_at = utcnow()
        db.commit()
    evaluation = cleanup_manager.evaluate_document_cleanup(db, doc)
    cleanup_job = cleanup_manager.enqueue_cleanup(db, doc) if evaluation["eligible"] else None
    return {
        "document_id": doc.id,
        "source_review_released": True,
        "released_by": doc.source_review_released_by,
        "cleanup_evaluation": evaluation,
        "cleanup_result": cleanup_manager.execute_cleanup_job(db, cleanup_job) if cleanup_job else None,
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


@router.post("/jobs/archive-stale")
def archive_stale_jobs(request: Request, db: Session = Depends(get_db)):
    if getattr(request.state, "role", "operator") == "member":
        raise HTTPException(status_code=403, detail="Operator access required.")
    import datetime as _dt
    cutoff = utcnow() - _dt.timedelta(hours=1)
    stale = (
        db.query(ProcessingJobModel)
        .filter(
            ProcessingJobModel.status.in_(["FAILED", "WAITING_FOR_CONFIGURATION"]),
            ProcessingJobModel.updated_at < cutoff,
        )
        .all()
    )
    for job_row in stale:
        job_row.status = "CANCELLED"
        job_row.lease_expires_at = None
    db.commit()
    return {"archived_count": len(stale)}


@router.get("/jobs/{job_id}")
def get_background_job(job_id: str, request: Request, db: Session = Depends(get_db)):
    if getattr(request.state, "role", "operator") == "member":
        job = db.get(ProcessingJobModel, job_id)
        if job is None or json.loads(job.input_refs_json or "{}").get("requested_by") != request.state.reviewer:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"id": job.id, "status": job.status, "current_stage": job.current_stage,
                "progress_pct": job.progress_pct, "total_items": job.total_items, "processed_items": job.processed_items}
    job = job_queue.get_job_status(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


@router.get("/jobs/{job_id}/candidates")
def get_job_candidates_trace(job_id: str, request: Request, db: Session = Depends(get_db)):
    if getattr(request.state, "role", "operator") == "member":
        raise HTTPException(status_code=403, detail="Operator access required.")
    job_row = db.get(ProcessingJobModel, job_id)
    if not job_row:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    job_data = job_queue._serialize_job(job_row)
    ck = job_data.get("checkpoint") or {}
    doc_ids = list(ck.get("collected_doc_ids") or ([job_row.document_id] if job_row.document_id else []))
    doc_outcomes = ck.get("document_outcomes") or {}

    docs = db.query(DocumentRecord).filter(DocumentRecord.id.in_(doc_ids)).all() if doc_ids else []
    docs_by_id = {d.id: d for d in docs}
    entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.document_id.in_(doc_ids)).all() if doc_ids else []
    rels = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.document_id.in_(doc_ids)).all() if doc_ids else []
    props = db.query(ExtractedPropertyModel).filter(ExtractedPropertyModel.document_id.in_(doc_ids)).all() if doc_ids else []
    models = db.query(MathematicalModelModel).filter(MathematicalModelModel.document_id.in_(doc_ids)).all() if doc_ids else []

    doc_items = []
    for did in doc_ids:
        d = docs_by_id.get(did)
        out = doc_outcomes.get(did) or {}
        doc_items.append({
            "id": did,
            "title": d.title if d else out.get("title") or did,
            "source_name": d.source_name if d else out.get("source_name"),
            "download_status": d.download_status if d else None,
            "extraction_status": out.get("extraction_status") or (d.extraction_status if d else None),
            "source_scope": out.get("source_scope") or (
                "full_text" if (d and d.download_status == "DOWNLOADED") else "metadata_only"
            ),
            "storage_status": out.get("storage_status") or (
                "already_uploaded" if (d and d.temp_storage_key and not d.temp_deleted_at) else "not_applicable"
            ),
            "outcome": out,
            "entities_count": sum(1 for e in entities if e.document_id == did),
            "relationships_count": sum(1 for r in rels if r.document_id == did),
            "models_count": sum(1 for m in models if m.document_id == did),
        })

    entities_by_id = {e.id: e for e in entities}
    needed_ent_ids = (
        {r.source_entity_id for r in rels if r.source_entity_id}
        | {r.target_entity_id for r in rels if r.target_entity_id}
        | {p.entity_id for p in props if p.entity_id}
        | {m.entity_id for m in models if m.entity_id}
    )
    missing_ent_ids = needed_ent_ids - set(entities_by_id.keys())
    if missing_ent_ids:
        for extra_ent in db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id.in_(missing_ent_ids)).all():
            entities_by_id[extra_ent.id] = extra_ent

    rel_evs_map: dict[str, list[EvidenceRecordModel]] = {}
    if rels:
        for ev_row in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.relationship_id.in_([r.id for r in rels]))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            rel_evs_map.setdefault(ev_row.relationship_id, []).append(ev_row)

    all_ent_ev_ids = {e.id for e in entities} | {r.source_entity_id for r in rels if r.source_entity_id} | {r.target_entity_id for r in rels if r.target_entity_id}
    ent_evs_map: dict[str, list[EvidenceRecordModel]] = {}
    if all_ent_ev_ids:
        for ev_row in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.entity_id.in_(all_ent_ev_ids), EvidenceRecordModel.property_id.is_(None))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            ent_evs_map.setdefault(ev_row.entity_id, []).append(ev_row)

    prop_evs_map: dict[str, list[EvidenceRecordModel]] = {}
    if props:
        for ev_row in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.property_id.in_([p.id for p in props]))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            prop_evs_map.setdefault(ev_row.property_id, []).append(ev_row)

    mod_evs_map: dict[str, list[EvidenceRecordModel]] = {}
    if models:
        for ev_row in (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.model_id.in_([m.id for m in models]))
            .order_by(EvidenceRecordModel.created_at.desc())
            .all()
        ):
            mod_evs_map.setdefault(ev_row.model_id, []).append(ev_row)

    rel_items = []
    for r in rels:
        src = entities_by_id.get(r.source_entity_id)
        tgt = entities_by_id.get(r.target_entity_id)
        doc = docs_by_id.get(r.document_id)
        evs = rel_evs_map.get(r.id, [])
        ev = next((item for item in evs if is_reviewable_source_evidence(item)), evs[0] if evs else None)
        sem = get_predicate_semantics(r.predicate)

        reasons = []
        if r.review_status != "APPROVED":
            reasons.append(f"relationship review_status is {r.review_status}")
        if not src or src.review_status != "APPROVED":
            reasons.append(f"source entity '{src.name if src else r.source_entity_id}' is {src.review_status if src else 'missing'}")
        if not tgt or tgt.review_status != "APPROVED":
            reasons.append(f"target entity '{tgt.name if tgt else r.target_entity_id}' is {tgt.review_status if tgt else 'missing'}")
        if r.predicate == "is_modelled_by" and tgt and tgt.layer != "Layer 6: Mathematical Model":
            reasons.append("The model binding target is outside the mathematical model layer")
        if any(e.validation_status == "CONFLICTING_EVIDENCE" for e in evs):
            reasons.append("Conflicting source evidence")
        accepted = [e for e in evs if e.human_review_status in ACCEPTED_EVIDENCE_STATES
                    and is_reviewable_source_evidence(e)]
        directional = [e for e in accepted if src and tgt and relationship_passage_supports(
            r.predicate, src.name, tgt.name, e.supporting_passage,
        )]
        if not accepted:
            reasons.append("No accepted source passage")
        elif not directional:
            reasons.append("The passage does not establish both endpoints and the stated direction")
        elif not reasons:
            ev = directional[0]

        src_evs = ent_evs_map.get(r.source_entity_id, []) if src and src.review_status != "APPROVED" else []
        tgt_evs = ent_evs_map.get(r.target_entity_id, []) if tgt and tgt.review_status != "APPROVED" else []
        src_ev = next((item for item in src_evs if is_reviewable_source_evidence(item)), src_evs[0] if src_evs else None)
        tgt_ev = next((item for item in tgt_evs if is_reviewable_source_evidence(item)), tgt_evs[0] if tgt_evs else None)

        rel_items.append({
            "id": r.id,
            "document_id": r.document_id,
            "document_title": doc.title if doc else None,
            "source_entity_id": r.source_entity_id,
            "source": src.name if src else r.source_entity_id,
            "source_layer": src.layer if src else None,
            "source_review_status": src.review_status if src else None,
            "source_approvable_evidence_id": src_ev.id if (src_ev and is_reviewable_source_evidence(src_ev)) else None,
            "predicate": r.predicate,
            "target_entity_id": r.target_entity_id,
            "target": tgt.name if tgt else r.target_entity_id,
            "target_layer": tgt.layer if tgt else None,
            "target_review_status": tgt.review_status if tgt else None,
            "target_approvable_evidence_id": tgt_ev.id if (tgt_ev and is_reviewable_source_evidence(tgt_ev)) else None,
            "relationship_type": r.relationship_type,
            "explanation": r.explanation,
            "review_status": r.review_status,
            "predicate_semantics": {
                "category": sem.category,
                "forward_allowed": sem.forward_allowed,
                "backward_allowed": sem.backward_allowed,
            },
            "graph_eligible": len(reasons) == 0,
            "graph_eligibility_reasons": reasons,
            "evidence": {
                "id": ev.id,
                "supporting_passage": ev.supporting_passage,
                "validation_status": ev.validation_status,
                "human_review_status": ev.human_review_status,
                "approvable": is_reviewable_source_evidence(ev),
                "is_heuristic_generated": bool(ev.is_heuristic_generated),
                "source_title": ev.source_title,
                "original_url": ev.original_url,
            } if ev else None,
        })

    ent_items = []
    for e in entities:
        e_evs = ent_evs_map.get(e.id, [])
        e_ev = next((item for item in e_evs if is_reviewable_source_evidence(item)), e_evs[0] if e_evs else None)
        e_doc = docs_by_id.get(e.document_id)
        ent_items.append({
            "id": e.id,
            "document_id": e.document_id,
            "document_title": e_doc.title if e_doc else None,
            "name": e.name,
            "layer": e.layer,
            "description": e.description,
            "review_status": e.review_status,
            "evidence": {
                "id": e_ev.id,
                "supporting_passage": e_ev.supporting_passage,
                "validation_status": e_ev.validation_status,
                "human_review_status": e_ev.human_review_status,
                "approvable": is_reviewable_source_evidence(e_ev),
                "source_title": e_ev.source_title,
                "original_url": e_ev.original_url,
            } if e_ev else None,
        })

    prop_items = []
    for p in props:
        p_ent = entities_by_id.get(p.entity_id) if p.entity_id else None
        p_evs = prop_evs_map.get(p.id, [])
        p_ev = next((item for item in p_evs if is_reviewable_source_evidence(item)), p_evs[0] if p_evs else None)
        p_doc = docs_by_id.get(p.document_id)
        prop_items.append({
            "id": p.id,
            "document_id": p.document_id,
            "document_title": p_doc.title if p_doc else None,
            "entity_id": p.entity_id,
            "entity_name": p_ent.name if p_ent else p.entity_id,
            "property_name": p.property_name,
            "value": p.value,
            "unit": p.unit,
            "review_status": p.review_status,
            "evidence": {
                "id": p_ev.id,
                "supporting_passage": p_ev.supporting_passage,
                "validation_status": p_ev.validation_status,
                "human_review_status": p_ev.human_review_status,
                "approvable": is_reviewable_source_evidence(p_ev),
                "source_title": p_ev.source_title,
                "original_url": p_ev.original_url,
            } if p_ev else None,
        })

    mod_items = []
    for m in models:
        m_ent = entities_by_id.get(m.entity_id) if m.entity_id else None
        m_evs = mod_evs_map.get(m.id, [])
        m_ev = next((item for item in m_evs if is_reviewable_source_evidence(item)), m_evs[0] if m_evs else None)
        m_doc = docs_by_id.get(m.document_id)
        mod_items.append({
            "id": m.id,
            "document_id": m.document_id,
            "document_title": m_doc.title if m_doc else None,
            "entity_id": m.entity_id,
            "entity_name": m_ent.name if m_ent else None,
            "model_name": m.model_name,
            "equation": m.equation,
            "assumptions": m.assumptions,
            "validity_range": m.validity_range,
            "review_status": m.review_status,
            "evidence": {
                "id": m_ev.id,
                "supporting_passage": m_ev.supporting_passage,
                "validation_status": m_ev.validation_status,
                "human_review_status": m_ev.human_review_status,
                "approvable": is_reviewable_source_evidence(m_ev),
                "source_title": m_ev.source_title,
                "original_url": m_ev.original_url,
            } if m_ev else None,
        })

    return {
        "automatic_review": True,
        "job": {
            "id": job_data["id"],
            "query": job_data["query"],
            "status": job_data["status"],
            "outcome_status": job_data["outcome_status"],
            "display_status": job_data["display_status"],
            "stage_states": ck.get("stage_states") or {},
            "outcome_summary": job_data.get("outcome_summary"),
            "temp_upload_summary": ck.get("temp_upload_summary"),
            "failed_extraction_document_ids": ck.get("failed_extraction_document_ids") or [],
        },
        "documents": doc_items,
        "entities": ent_items,
        "relationships": rel_items,
        "properties": prop_items,
        "models": mod_items,
        "entities_count": len(entities),
        "models_count": len(models),
    }


@router.post("/jobs/{job_id}/pause")
def pause_background_job(job_id: str):
    return {"job_id": job_id, "paused": job_queue.pause_job(job_id)}


@router.post("/jobs/{job_id}/resume")
def resume_background_job(job_id: str):
    return {"job_id": job_id, "resumed": job_queue.resume_job(job_id)}


@router.post("/jobs/{job_id}/retry")
def retry_background_job(job_id: str, failed_only: bool = Query(False)):
    return {"job_id": job_id, "failed_only": failed_only, "retried": job_queue.retry_job(job_id, failed_only=failed_only)}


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
