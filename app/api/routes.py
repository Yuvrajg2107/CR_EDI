"""FastAPI REST API Routes for the ChainReaction Innovation Platform."""

import json
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.database import (
    DocumentRecord,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    EvidenceRecordModel,
    ProcessingJobModel,
    ReviewHistoryModel,
    SourceRegistryModel
)
from app.sources.registry import source_registry
from app.sources.universal_discovery import discovery_engine
from app.extraction.gemini_client import gemini_client
from app.validation.evidence_validator import evidence_validator
from app.graph.manager import graph_manager
from app.reasoning.forward_impact import forward_impact_engine
from app.reasoning.backward_constraint import backward_constraint_engine
from app.reasoning.gap_detector import gap_detector
from app.innovation.opportunity_engine import innovation_engine
from app.jobs.queue import job_queue
from app.jobs.workers import run_discovery_and_extraction_job
from app.core.config import settings, get_masked_key

router = APIRouter()


@router.get("/overview")
def get_overview_statistics(db: Session = Depends(get_db)):
    """Summary metrics across the platform."""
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
    pending_reviews = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "PENDING").count()
    approved_entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED").count()

    active_jobs = db.query(ProcessingJobModel).filter(ProcessingJobModel.status.in_(["QUEUED", "RUNNING"])).count()

    g_stats = graph_manager.get_subgraph()

    return {
        "sources": {
            "total_adapters": len(source_registry.list_adapters()),
            "categories": 5
        },
        "documents": {
            "total": doc_count,
            "research_papers": paper_count,
            "patents": patent_count,
            "datasheets": datasheet_count,
            "technical_reports": report_count,
            "scientific_datasets": dataset_count
        },
        "extracted_knowledge": {
            "entities": entity_count,
            "properties": prop_count,
            "relationships": rel_count,
            "mathematical_models": model_count,
            "pending_reviews": pending_reviews,
            "approved_records": approved_entities
        },
        "knowledge_graph": {
            "total_nodes": g_stats["stats"]["total_nodes"],
            "total_edges": g_stats["stats"]["total_edges"]
        },
        "operations": {
            "active_background_jobs": active_jobs,
            "gemini_status": gemini_client.get_status()
        }
    }


@router.post("/discovery/plan")
def plan_discovery_query(query: str = Query(..., description="Engineering query or topic")):
    """Formulate multi-layer targeted search terms and select source categories."""
    plan = discovery_engine.plan_query(query)
    return plan.model_dump()


@router.post("/discovery/search")
def start_discovery_job(
    query: str = Query(..., description="Engineering topic to discover"),
    categories: Optional[List[str]] = Query(None, description="Categories to target"),
    max_results: int = Query(5, description="Maximum results per source"),
    db: Session = Depends(get_db)
):
    """Launch persistent asynchronous discovery and extraction pipeline."""
    job_id = job_queue.submit_job(
        job_type="DISCOVERY_AND_EXTRACTION",
        query=query,
        worker_func=run_discovery_and_extraction_job,
        config={"categories": categories, "max_results": max_results}
    )
    return {"job_id": job_id, "status": "QUEUED", "query": query}


@router.get("/sources")
def list_source_adapters():
    """List all registered adapters across the 5 categories with operational status."""
    adapters = source_registry.list_adapters()
    items = []
    for a in adapters:
        items.append({
            "name": a.name,
            "category": a.category.value,
            "base_url": a.base_url,
            "auth_required": a.auth_required,
            "rate_limit_delay_sec": round(a.rate_limit_delay, 2),
            "free_tier": True,
            "status": "OPERATIONAL"
        })
    return {"total": len(items), "adapters": items}


@router.get("/sources/{name}/health")
def check_source_health(name: str):
    """Test public reachability of a specific source adapter."""
    adapter = source_registry.get_adapter(name)
    if not adapter:
        raise HTTPException(status_code=404, detail="Source adapter not found")
    health = adapter.check_health()
    return {"source": name, "health": health}


@router.get("/documents")
def list_documents(
    category: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """List archived and processed engineering documents."""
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
                "preview": d.extracted_text_preview[:300] if d.extracted_text_preview else "",
                "created_at": d.created_at.isoformat() if d.created_at else None
            }
            for d in docs
        ]
    }


@router.get("/extraction/status")
def get_extraction_status():
    """Check Gemini model configuration and request quota utilization."""
    return gemini_client.get_status()


@router.get("/reviews/pending")
def list_pending_reviews(db: Session = Depends(get_db)):
    """List extracted entities and relationships awaiting human review."""
    entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])).limit(50).all()
    rels = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status.in_(["PENDING", "NEEDS_REVIEW"])).limit(50).all()
    
    return {
        "pending_entities": [
            {
                "id": e.id,
                "name": e.name,
                "layer": e.layer,
                "category": e.category,
                "description": e.description,
                "technical_function": e.technical_function,
                "confidence": round(e.confidence or 0.8, 2),
                "review_status": e.review_status
            }
            for e in entities
        ],
        "pending_relationships": [
            {
                "id": r.id,
                "predicate": r.predicate,
                "explanation": r.explanation,
                "confidence": round(r.confidence or 0.8, 2),
                "review_status": r.review_status
            }
            for r in rels
        ]
    }


@router.post("/reviews/{target_type}/{target_id}/action")
def submit_review_decision(
    target_type: str,  # ENTITY, RELATIONSHIP, MODEL
    target_id: str,
    action: str = Query(..., description="APPROVE, REJECT, or EDIT"),
    notes: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Approve or reject a candidate record, pushing approved records to Knowledge Graph."""
    new_status = "APPROVED" if action.upper() == "APPROVE" else "REJECTED" if action.upper() == "REJECT" else "NEEDS_REVIEW"
    
    if target_type.upper() == "ENTITY":
        item = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Entity not found")
        prev = item.review_status
        item.review_status = new_status
        if new_status == "APPROVED":
            graph_manager.add_entity(
                entity_id=item.id,
                name=item.name,
                layer=item.layer,
                category=item.category,
                description=item.description,
                review_status="APPROVED"
            )
    elif target_type.upper() == "RELATIONSHIP":
        item = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.id == target_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Relationship not found")
        prev = item.review_status
        item.review_status = new_status
    else:
        raise HTTPException(status_code=400, detail="Unsupported target_type")

    history = ReviewHistoryModel(
        target_type=target_type.upper(),
        target_id=target_id,
        previous_status=prev,
        new_status=new_status,
        reviewer_notes=notes
    )
    db.add(history)
    db.commit()
    return {"target_id": target_id, "status": new_status}


@router.get("/graph/subgraph")
def get_graph_visualization(
    center: Optional[str] = None,
    depth: int = Query(2, ge=1, le=5)
):
    """Retrieve nodes and edges for 6-layer graph visualization."""
    return graph_manager.get_subgraph(center_node=center, depth=depth)


@router.post("/reasoning/forward")
def run_forward_impact(
    starting_entity: str = Query(..., description="Material, component, or parameter name"),
    property_change: str = Query("10% increase in thermal conductivity", description="Proposed change description")
):
    """Analyze how a low-level change propagates up to product performance."""
    result = forward_impact_engine.analyze_impact(starting_entity, property_change)
    return result.model_dump()


@router.post("/reasoning/backward")
def run_backward_constraints(
    product_name: str = Query(..., description="Product name (e.g. LED Television)"),
    limitation: str = Query("Thermal dissipation bottleneck", description="Observed bottleneck")
):
    """Trace top-level bottleneck down to components, materials, and governing principles."""
    result = backward_constraint_engine.analyze_bottleneck(product_name, limitation)
    return result.model_dump()


@router.get("/reasoning/gaps")
def scan_knowledge_gaps():
    """Detect structural holes in knowledge graph and generate targeted search queries."""
    gaps = gap_detector.detect_gaps()
    return {"total_gaps": len(gaps), "gaps": [g.model_dump() for g in gaps]}


@router.get("/innovation/opportunities")
def get_innovation_opportunities(domain: Optional[str] = None):
    """Generate evidence-grounded engineering innovation candidate reports."""
    opps = innovation_engine.discover_opportunities(domain)
    return {"total": len(opps), "opportunities": [o.to_dict() for o in opps]}


@router.get("/jobs")
def list_background_jobs(db: Session = Depends(get_db)):
    """List persistent background tasks with status and progress."""
    jobs = db.query(ProcessingJobModel).order_by(ProcessingJobModel.created_at.desc()).limit(20).all()
    return [
        {
            "id": j.id,
            "job_type": j.job_type,
            "query": j.query,
            "status": j.status,
            "progress_pct": j.progress_pct,
            "total_items": j.total_items,
            "processed_items": j.processed_items,
            "error_message": j.error_message,
            "created_at": j.created_at.isoformat() if j.created_at else None
        }
        for j in jobs
    ]


@router.post("/jobs/{job_id}/cancel")
def cancel_background_job(job_id: str):
    """Cancel an active background job."""
    success = job_queue.cancel_job(job_id)
    return {"job_id": job_id, "cancelled": success}


@router.get("/settings")
def get_system_settings():
    """Return non-sensitive system settings."""
    return {
        "project_name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "database_url": settings.DATABASE_URL.split("///")[-1],
        "neo4j_enabled": settings.NEO4J_ENABLED,
        "max_worker_concurrency": settings.MAX_WORKER_CONCURRENCY,
        "gemini_model": settings.GEMINI_MODEL,
        "gemini_key_configured": bool(settings.GEMINI_API_KEY),
        "gemini_key_masked": get_masked_key(settings.GEMINI_API_KEY),
        "document_storage": settings.DOCUMENT_STORAGE_PATH,
        "rate_limit_delay_sec": settings.SOURCE_RATE_LIMIT_DELAY_SECONDS
    }
