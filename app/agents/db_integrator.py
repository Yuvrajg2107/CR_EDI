"""Agent 5.8: Database Integration Agent (deterministic transactional staging & approved graph sync)."""

import json
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.logging_config import logger
from app.graph.manager import graph_manager
from app.models.database import (
    AuditLogModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    utcnow,
)
from app.validation.evidence_validator import evidence_validator


class DatabaseIntegrationAgent:
    """
    Strictly deterministic transactional database integrator.
    Resolves entity identities, prevents duplicates, preserves provenance,
    and NEVER writes unverified candidates into the approved knowledge graph.
    """

    role = "database_integration_agent"

    def stage_validated_extraction(
        self,
        db: Session,
        doc: DocumentRecord,
        validated: Dict[str, Any],
        evidence_category: str,
        extraction_provider: str,
        extraction_model: Optional[str],
        extraction_method: str,
        is_heuristic: bool = False,
    ) -> Dict[str, int]:
        counts = {"entities": 0, "properties": 0, "relationships": 0, "models": 0}
        entity_map: Dict[str, ExtractedEntityModel] = {}
        now = utcnow()

        for item in validated.get("entities", []):
            ent = item["schema"]
            norm_name = ent.name.strip().title()
            layer_val = ent.layer.value if hasattr(ent.layer, "value") else str(ent.layer)

            # Deduplicate by normalized_name + layer
            db_ent = (
                db.query(ExtractedEntityModel)
                .filter(
                    ExtractedEntityModel.normalized_name == norm_name,
                    ExtractedEntityModel.layer == layer_val,
                )
                .first()
            )
            if not db_ent:
                db_ent = ExtractedEntityModel(
                    document_id=doc.id,
                    layer=layer_val,
                    name=ent.name.strip(),
                    normalized_name=norm_name,
                    category=ent.category,
                    description=ent.description,
                    aliases_json=json.dumps(ent.aliases or []),
                    technical_function=ent.technical_function,
                    confidence=round(ent.confidence * item["validation_report"].confidence_score, 4),
                    review_status=item["review_status"],
                    extraction_method=extraction_method,
                    extraction_model=extraction_model,
                )
                db.add(db_ent)
                db.flush()
                counts["entities"] += 1
            entity_map[ent.name] = db_ent

            for prop in ent.properties:
                existing_props = (
                    db.query(ExtractedPropertyModel)
                    .filter(
                        ExtractedPropertyModel.entity_id == db_ent.id,
                        ExtractedPropertyModel.property_name == prop.property_name,
                    )
                    .all()
                )
                contradiction = evidence_validator.detect_property_contradictions(
                    [{"value": ep.value, "unit": ep.unit} for ep in existing_props],
                    {"value": prop.value, "unit": prop.unit},
                )
                prop_status = "NEEDS_REVIEW" if contradiction else "PENDING"

                # Avoid exact duplicate property value from same doc
                dup_prop = any(
                    ep.value == prop.value and ep.unit == prop.unit and ep.document_id == doc.id
                    for ep in existing_props
                )
                if dup_prop:
                    continue

                db_prop = ExtractedPropertyModel(
                    entity_id=db_ent.id,
                    document_id=doc.id,
                    property_name=prop.property_name,
                    value=prop.value,
                    unit=prop.unit,
                    data_type=prop.data_type,
                    operating_conditions_json=json.dumps(prop.operating_conditions or {}),
                    confidence=prop.confidence,
                    review_status=prop_status,
                    extraction_method=extraction_method,
                    extraction_model=extraction_model,
                )
                db.add(db_prop)
                db.flush()
                counts["properties"] += 1

                db.add(
                    EvidenceRecordModel(
                        entity_id=db_ent.id,
                        property_id=db_prop.id,
                        document_id=doc.id,
                        source_title=doc.title,
                        original_url=doc.url,
                        supporting_passage=prop.evidence_passage,
                        evidence_category=evidence_category,
                        validation_status="CONFLICTING_EVIDENCE" if contradiction else item["evidence_validation_status"],
                        validation_notes=contradiction,
                        extraction_provider=extraction_provider,
                        extraction_model=extraction_model,
                        extraction_timestamp=now,
                        human_review_status=prop_status,
                        is_heuristic_generated=is_heuristic,
                    )
                )

        for item in validated.get("relationships", []):
            rel = item["schema"]
            src_ent = entity_map.get(rel.source_entity) or (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.normalized_name == rel.source_entity.strip().title())
                .first()
            )
            tgt_ent = entity_map.get(rel.target_entity) or (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.normalized_name == rel.target_entity.strip().title())
                .first()
            )
            # Do not fabricate random stub layers; skip or require entity resolution
            if not src_ent or not tgt_ent:
                continue

            pred_val = rel.predicate.value if hasattr(rel.predicate, "value") else str(rel.predicate)
            dup_rel = (
                db.query(ExtractedRelationshipModel)
                .filter(
                    ExtractedRelationshipModel.source_entity_id == src_ent.id,
                    ExtractedRelationshipModel.target_entity_id == tgt_ent.id,
                    ExtractedRelationshipModel.predicate == pred_val,
                )
                .first()
            )
            if dup_rel:
                continue

            db_rel = ExtractedRelationshipModel(
                source_entity_id=src_ent.id,
                target_entity_id=tgt_ent.id,
                predicate=pred_val,
                direction=rel.direction,
                explanation=rel.explanation,
                relationship_type=rel.relationship_type,
                confidence=round(rel.confidence * item["validation_report"].confidence_score, 4),
                review_status=item["review_status"],
                document_id=doc.id,
                extraction_method=extraction_method,
                extraction_model=extraction_model,
            )
            db.add(db_rel)
            db.flush()
            counts["relationships"] += 1

            db.add(
                EvidenceRecordModel(
                    relationship_id=db_rel.id,
                    document_id=doc.id,
                    source_title=doc.title,
                    original_url=doc.url,
                    supporting_passage=rel.evidence_passage,
                    evidence_category=evidence_category,
                    validation_status=item["evidence_validation_status"],
                    validation_notes="; ".join(item["validation_report"].issues + item["validation_report"].warnings) or None,
                    extraction_provider=extraction_provider,
                    extraction_model=extraction_model,
                    extraction_timestamp=now,
                    human_review_status=item["review_status"],
                    is_heuristic_generated=is_heuristic,
                )
            )

        for item in validated.get("mathematical_models", []):
            mod = item["schema"]
            dup_mod = (
                db.query(MathematicalModelModel)
                .filter(
                    MathematicalModelModel.model_name == mod.model_name,
                    MathematicalModelModel.equation == mod.equation,
                )
                .first()
            )
            if dup_mod:
                continue
            linked_ent = entity_map.get(mod.entity_name) if mod.entity_name else None
            db_mod = MathematicalModelModel(
                entity_id=linked_ent.id if linked_ent else None,
                document_id=doc.id,
                model_name=mod.model_name,
                equation=mod.equation,
                notation=mod.notation,
                variables_json=json.dumps(mod.variables),
                units_json=json.dumps(mod.units),
                parameters_json=json.dumps(mod.parameters),
                assumptions=mod.assumptions,
                validity_range=mod.validity_range,
                model_type=mod.model_type,
                confidence=round(mod.confidence * item["validation_report"].confidence_score, 4),
                review_status=item["review_status"],
                extraction_method=extraction_method,
                extraction_model=extraction_model,
            )
            db.add(db_mod)
            db.flush()
            counts["models"] += 1

            db.add(
                EvidenceRecordModel(
                    model_id=db_mod.id,
                    document_id=doc.id,
                    source_title=doc.title,
                    original_url=doc.url,
                    supporting_passage=mod.evidence_passage,
                    evidence_category=evidence_category,
                    validation_status=item["evidence_validation_status"],
                    extraction_provider=extraction_provider,
                    extraction_model=extraction_model,
                    extraction_timestamp=now,
                    human_review_status=item["review_status"],
                    is_heuristic_generated=is_heuristic,
                )
            )

        doc.extraction_status = "EXTRACTED"
        doc.extraction_method = extraction_method
        doc.extraction_model = extraction_model
        doc.validation_status = "NEEDS_REVIEW" if settings.REQUIRE_HUMAN_APPROVAL else "VERIFIED"

        db.add(
            AuditLogModel(
                action="STAGED_CANDIDATE_KNOWLEDGE",
                entity_type="DOCUMENT",
                entity_id=doc.id,
                details_json=json.dumps({"counts": counts, "method": extraction_method, "model": extraction_model}),
            )
        )
        db.commit()

        # Respect ALLOW_UNVERIFIED_GRAPH_WRITES=false (default): never add PENDING/unapproved items to approved graph!
        if settings.ALLOW_UNVERIFIED_GRAPH_WRITES and not settings.REQUIRE_HUMAN_APPROVAL:
            self.sync_approved_to_graph(db)

        return counts

    def sync_approved_to_graph(self, db: Session) -> Dict[str, int]:
        """Rebuild or refresh the in-memory/Neo4j knowledge graph strictly from APPROVED DB records."""
        graph_manager.clear()
        approved_entities = (
            db.query(ExtractedEntityModel)
            .filter(ExtractedEntityModel.review_status == "APPROVED")
            .all()
        )
        ent_by_id = {e.id: e for e in approved_entities}
        for e in approved_entities:
            graph_manager.add_entity(
                entity_id=e.id,
                name=e.name,
                layer=e.layer,
                category=e.category,
                description=e.description,
                review_status="APPROVED",
            )

        approved_rels = (
            db.query(ExtractedRelationshipModel)
            .filter(ExtractedRelationshipModel.review_status == "APPROVED")
            .all()
        )
        edges_added = 0
        for r in approved_rels:
            src = ent_by_id.get(r.source_entity_id)
            tgt = ent_by_id.get(r.target_entity_id)
            if src and tgt:
                ev = (
                    db.query(EvidenceRecordModel)
                    .filter(EvidenceRecordModel.relationship_id == r.id)
                    .first()
                )
                graph_manager.add_relationship(
                    rel_id=r.id,
                    source_name=src.name,
                    target_name=tgt.name,
                    predicate=r.predicate,
                    explanation=r.explanation,
                    evidence_passage=ev.supporting_passage if ev else "",
                    review_status="APPROVED",
                )
                edges_added += 1

        logger.info(f"Synchronized approved Knowledge Graph: {len(approved_entities)} nodes, {edges_added} edges.")
        return {"nodes": len(approved_entities), "edges": edges_added}


database_integration_agent = DatabaseIntegrationAgent()

