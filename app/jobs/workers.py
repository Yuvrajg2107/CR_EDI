"""Background worker implementations for discovery, extraction, and validation."""

import json
from typing import Callable, Dict, Any
from sqlalchemy.orm import Session
from app.sources.universal_discovery import discovery_engine
from app.document_processing.pipeline import document_pipeline
from app.extraction.gemini_client import gemini_client
from app.validation.evidence_validator import evidence_validator
from app.graph.manager import graph_manager
from app.models.database import (
    DocumentRecord,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    EvidenceRecordModel,
    ProcessingJobModel
)
from app.core.logging_config import logger


def run_discovery_and_extraction_job(
    job_id: str,
    db: Session,
    progress: Callable[[int, str], None]
):
    """
    Complete end-to-end autonomous collection and extraction pipeline:
    1. Query Planning & Category Selection
    2. Multi-source Search
    3. Document Ingestion
    4. Gemini Knowledge Extraction
    5. Evidence Validation
    6. Candidate Staging
    """
    job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
    if not job:
        return
    query = job.query
    config = json.loads(job.config_json or "{}")
    max_results = config.get("max_results", 5)

    progress(10, f"Generating multi-layer query plan for: '{query}'...")
    
    # 1. Universal Discovery
    search_results = discovery_engine.execute_discovery(
        query=query,
        categories=config.get("categories"),
        max_results_per_source=max_results,
        progress_callback=lambda pct, msg: progress(int(10 + pct * 0.3), msg)
    )
    
    job.total_items = len(search_results)
    db.commit()
    logger.info(f"Discovered {len(search_results)} records for job {job_id}")

    progress(45, f"Acquiring and processing {len(search_results)} discovered technical documents...")
    
    # 2. Document Acquisition & Extraction Loop
    processed_count = 0
    for idx, item in enumerate(search_results):
        progress(int(45 + (idx / max(len(search_results), 1)) * 40), f"Processing: {item.title[:40]}...")
        
        # Download document if URL exists, or ingest metadata directly
        doc_record = None
        if item.download_url:
            doc_record = document_pipeline.download_and_store(
                url=item.download_url,
                title=item.title,
                source_name=item.source_name,
                source_category=item.source_category.value,
                db=db
            )
            
        if not doc_record:
            # Create document record from available abstract/metadata
            doc_record = DocumentRecord(
                title=item.title[:500],
                authors=item.authors,
                year=item.year,
                doi=item.identifier if (item.identifier and "10." in item.identifier) else None,
                source_category=item.source_category.value,
                source_name=item.source_name,
                url=item.url or item.download_url,
                open_access_status="OPEN_ACCESS" if item.open_access else "METADATA_ONLY",
                license=item.license,
                download_status="METADATA_ONLY" if not item.download_url else "DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="PENDING",
                extracted_text_preview=item.abstract[:1500] if item.abstract else item.title
            )
            db.add(doc_record)
            db.commit()
            db.refresh(doc_record)

        content_for_extraction = doc_record.extracted_text_preview or item.abstract or item.title
        
        # 3. Gemini Engineering Knowledge Extraction
        extract_result = gemini_client.extract_knowledge(
            title=doc_record.title,
            content=content_for_extraction,
            category=doc_record.source_category
        )
        
        if extract_result:
            # 4. Evidence Validation & Staging
            entity_map = {}
            for ent in extract_result.entities:
                val_rep = evidence_validator.validate_entity(ent, content_for_extraction)
                
                db_ent = ExtractedEntityModel(
                    document_id=doc_record.id,
                    layer=ent.layer.value if hasattr(ent.layer, "value") else str(ent.layer),
                    name=ent.name,
                    normalized_name=ent.name.strip().title(),
                    category=ent.category,
                    description=ent.description,
                    technical_function=ent.technical_function,
                    confidence=val_rep.confidence_score * ent.confidence,
                    review_status=val_rep.status.value
                )
                db.add(db_ent)
                db.flush()
                entity_map[ent.name] = db_ent.id

                # Save properties
                for prop in ent.properties:
                    db_prop = ExtractedPropertyModel(
                        entity_id=db_ent.id,
                        document_id=doc_record.id,
                        property_name=prop.property_name,
                        value=prop.value,
                        unit=prop.unit,
                        data_type=prop.data_type,
                        confidence=prop.confidence,
                        review_status="PENDING"
                    )
                    db.add(db_prop)
                    db.flush()

                    # Save Property Evidence
                    db_ev = EvidenceRecordModel(
                        entity_id=db_ent.id,
                        property_id=db_prop.id,
                        document_id=doc_record.id,
                        source_title=doc_record.title,
                        original_url=doc_record.url,
                        supporting_passage=prop.evidence_passage,
                        evidence_category=extract_result.evidence_category.value,
                        validation_status=val_rep.status.value
                    )
                    db.add(db_ev)

            # Save relationships
            for rel in extract_result.relationships:
                src_id = entity_map.get(rel.source_entity)
                tgt_id = entity_map.get(rel.target_entity)
                
                # If entities weren't in this chunk, create stub nodes
                if not src_id:
                    src_ent = ExtractedEntityModel(name=rel.source_entity, normalized_name=rel.source_entity.title(), layer="Layer 3: Component", review_status="PENDING")
                    db.add(src_ent)
                    db.flush()
                    src_id = src_ent.id
                if not tgt_id:
                    tgt_ent = ExtractedEntityModel(name=rel.target_entity, normalized_name=rel.target_entity.title(), layer="Layer 4: Material", review_status="PENDING")
                    db.add(tgt_ent)
                    db.flush()
                    tgt_id = tgt_ent.id

                val_rel = evidence_validator.validate_relationship(rel)
                
                db_rel = ExtractedRelationshipModel(
                    source_entity_id=src_id,
                    target_entity_id=tgt_id,
                    predicate=rel.predicate.value if hasattr(rel.predicate, "value") else str(rel.predicate),
                    direction=rel.direction,
                    explanation=rel.explanation,
                    relationship_type=rel.relationship_type,
                    confidence=rel.confidence * val_rel.confidence_score,
                    review_status=val_rel.status.value,
                    document_id=doc_record.id
                )
                db.add(db_rel)
                db.flush()

                # Relationship Evidence
                db_ev_rel = EvidenceRecordModel(
                    relationship_id=db_rel.id,
                    document_id=doc_record.id,
                    source_title=doc_record.title,
                    original_url=doc_record.url,
                    supporting_passage=rel.evidence_passage,
                    evidence_category=extract_result.evidence_category.value,
                    validation_status=val_rel.status.value
                )
                db.add(db_ev_rel)

            # Save mathematical models
            for m in extract_result.mathematical_models:
                val_mod = evidence_validator.validate_mathematical_model(m)
                
                db_mod = MathematicalModelModel(
                    document_id=doc_record.id,
                    model_name=m.model_name,
                    equation=m.equation,
                    notation=m.notation,
                    variables_json=json.dumps(m.variables),
                    units_json=json.dumps(m.units),
                    assumptions=m.assumptions,
                    model_type=m.model_type,
                    confidence=m.confidence * val_mod.confidence_score,
                    review_status=val_mod.status.value
                )
                db.add(db_mod)
                db.flush()

                # Model Evidence
                db_ev_mod = EvidenceRecordModel(
                    model_id=db_mod.id,
                    document_id=doc_record.id,
                    source_title=doc_record.title,
                    original_url=doc_record.url,
                    supporting_passage=m.evidence_passage,
                    evidence_category=extract_result.evidence_category.value,
                    validation_status=val_mod.status.value
                )
                db.add(db_ev_mod)

            doc_record.extraction_status = "EXTRACTED"
            db.commit()
            
            # Immediately populate approved/verified items into the Knowledge Graph
            for ent in extract_result.entities:
                graph_manager.add_entity(
                    entity_id=entity_map.get(ent.name, ""),
                    name=ent.name,
                    layer=ent.layer.value if hasattr(ent.layer, "value") else str(ent.layer),
                    category=ent.category,
                    description=ent.description,
                    review_status="PENDING"
                )
            for rel in extract_result.relationships:
                graph_manager.add_relationship(
                    rel_id="",
                    source_name=rel.source_entity,
                    target_name=rel.target_entity,
                    predicate=rel.predicate.value if hasattr(rel.predicate, "value") else str(rel.predicate),
                    explanation=rel.explanation,
                    evidence_passage=rel.evidence_passage,
                    review_status="PENDING"
                )

        processed_count += 1
        job.processed_items = processed_count
        db.commit()

    progress(100, f"Job finished. Successfully processed {processed_count} documents.")
