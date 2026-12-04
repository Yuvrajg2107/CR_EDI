"""Agent 5.2: Knowledge Gap Discovery Agent (DB-first structural & evidence gap analysis)."""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.database import (
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    KnowledgeGapModel,
    MathematicalModelModel,
)
from app.models.schemas import SourceCategory
from app.core.logging_config import logger


class KnowledgeGapDiscoveryAgent:
    """
    Inspects APPROVED engineering knowledge records in SQLite first (deterministic DB/graph analysis)
    to formulate prioritized, evidence-backed research gap hypotheses.
    """

    role = "knowledge_gap_discovery_agent"

    def discover_and_persist(self, db: Session, max_new_gaps: int = 15) -> List[Dict[str, Any]]:
        approved_entities = (
            db.query(ExtractedEntityModel)
            .filter(ExtractedEntityModel.review_status == "APPROVED")
            .all()
        )
        approved_rels = (
            db.query(ExtractedRelationshipModel)
            .filter(ExtractedRelationshipModel.review_status == "APPROVED")
            .all()
        )
        approved_props = (
            db.query(ExtractedPropertyModel)
            .filter(ExtractedPropertyModel.review_status == "APPROVED")
            .all()
        )
        approved_models = (
            db.query(MathematicalModelModel)
            .filter(MathematicalModelModel.review_status == "APPROVED")
            .all()
        )

        # Build adjacency maps for approved entities
        neighbors: Dict[str, List[ExtractedEntityModel]] = {e.id: [] for e in approved_entities}
        ent_by_id = {e.id: e for e in approved_entities}
        for r in approved_rels:
            if r.source_entity_id in ent_by_id and r.target_entity_id in ent_by_id:
                neighbors[r.source_entity_id].append(ent_by_id[r.target_entity_id])
                neighbors[r.target_entity_id].append(ent_by_id[r.source_entity_id])

        props_by_ent: Dict[str, List[ExtractedPropertyModel]] = {}
        for p in approved_props:
            props_by_ent.setdefault(p.entity_id, []).append(p)

        models_by_ent: Dict[str, List[MathematicalModelModel]] = {}
        for m in approved_models:
            if m.entity_id:
                models_by_ent.setdefault(m.entity_id, []).append(m)

        candidates: List[Dict[str, Any]] = []

        for ent in approved_entities:
            nbrs = neighbors.get(ent.id, [])
            nbr_layers = [n.layer for n in nbrs]

            if "Product" in ent.layer and not any("Subsystem" in l for l in nbr_layers):
                candidates.append({
                    "gap_type": "MISSING_SUBSYSTEM_STRUCTURE",
                    "associated_entity": ent.name,
                    "layer": ent.layer,
                    "description": f"Approved product '{ent.name}' lacks approved Layer 2 subsystems.",
                    "supporting_db_evidence": {"entity_id": ent.id, "approved_neighbor_count": len(nbrs)},
                    "research_objective": f"Identify verified engineering subsystems and architecture of {ent.name}.",
                    "priority": 2,
                    "expected_information": "Subsystem decomposition, functional interfaces, and power/thermal budgets.",
                    "recommended_categories": [
                        SourceCategory.CATEGORY_1_PAPERS.value,
                        SourceCategory.CATEGORY_4_REPORTS.value,
                        SourceCategory.CATEGORY_2_PATENTS.value,
                    ],
                })

            if "Component" in ent.layer and not any("Material" in l for l in nbr_layers):
                candidates.append({
                    "gap_type": "MISSING_MATERIAL_COMPOSITION",
                    "associated_entity": ent.name,
                    "layer": ent.layer,
                    "description": f"Approved component '{ent.name}' has no approved constituent Layer 4 materials.",
                    "supporting_db_evidence": {"entity_id": ent.id, "approved_neighbor_count": len(nbrs)},
                    "research_objective": f"Determine verified fabrication materials and substrates for {ent.name}.",
                    "priority": 2,
                    "expected_information": "Substrate materials, die/package materials, and thermal interface ratings.",
                    "recommended_categories": [
                        SourceCategory.CATEGORY_3_DATASHEETS.value,
                        SourceCategory.CATEGORY_5_SCIENTIFIC.value,
                    ],
                })

            if "Material" in ent.layer:
                if not props_by_ent.get(ent.id):
                    candidates.append({
                        "gap_type": "MISSING_MATERIAL_PROPERTIES",
                        "associated_entity": ent.name,
                        "layer": ent.layer,
                        "description": f"Approved material '{ent.name}' has 0 approved quantitative properties in DB.",
                        "supporting_db_evidence": {"entity_id": ent.id, "approved_property_count": 0},
                        "research_objective": f"Collect verified thermophysical and electronic properties for {ent.name}.",
                        "priority": 3,
                        "expected_information": "Thermal conductivity, bandgap, breakdown field, density with units and operating conditions.",
                        "recommended_categories": [
                            SourceCategory.CATEGORY_5_SCIENTIFIC.value,
                            SourceCategory.CATEGORY_1_PAPERS.value,
                        ],
                    })
                if not any("Principle" in l for l in nbr_layers) and not models_by_ent.get(ent.id):
                    candidates.append({
                        "gap_type": "MISSING_GOVERNING_PRINCIPLES",
                        "associated_entity": ent.name,
                        "layer": ent.layer,
                        "description": f"Approved material '{ent.name}' lacks linked Layer 5 principles or Layer 6 equations.",
                        "supporting_db_evidence": {"entity_id": ent.id, "linked_models": 0},
                        "research_objective": f"Establish governing physical principles and mathematical models for {ent.name}.",
                        "priority": 4,
                        "expected_information": "Governing transport/breakdown equations and experimental validity bounds.",
                        "recommended_categories": [
                            SourceCategory.CATEGORY_1_PAPERS.value,
                            SourceCategory.CATEGORY_5_SCIENTIFIC.value,
                        ],
                    })

        # Check approved relationships missing verified evidence records
        for rel in approved_rels:
            ev_count = (
                db.query(EvidenceRecordModel)
                .filter(
                    EvidenceRecordModel.relationship_id == rel.id,
                    EvidenceRecordModel.is_heuristic_generated == False,
                )
                .count()
            )
            if ev_count == 0:
                src = ent_by_id.get(rel.source_entity_id)
                tgt = ent_by_id.get(rel.target_entity_id)
                if src and tgt:
                    candidates.append({
                        "gap_type": "MISSING_SUPPORTING_EVIDENCE",
                        "associated_entity": f"{src.name} -> {tgt.name}",
                        "layer": "Relationship",
                        "description": f"Approved relationship '{src.name} {rel.predicate} {tgt.name}' lacks non-heuristic source passage.",
                        "supporting_db_evidence": {"relationship_id": rel.id, "predicate": rel.predicate},
                        "research_objective": f"Verify experimental or specification evidence for {src.name} {rel.predicate} {tgt.name}.",
                        "priority": 3,
                        "expected_information": "Verbatim source citation confirming relationship and operating conditions.",
                        "recommended_categories": [
                            SourceCategory.CATEGORY_1_PAPERS.value,
                            SourceCategory.CATEGORY_3_DATASHEETS.value,
                        ],
                    })

        # Persist non-duplicate OPEN gaps
        created: List[Dict[str, Any]] = []
        for cand in candidates[:max_new_gaps]:
            existing = (
                db.query(KnowledgeGapModel)
                .filter(
                    KnowledgeGapModel.gap_type == cand["gap_type"],
                    KnowledgeGapModel.associated_entity == cand["associated_entity"],
                    KnowledgeGapModel.status.in_(["OPEN", "PLANNED", "IN_PROGRESS"]),
                )
                .first()
            )
            if existing:
                continue
            gap_row = KnowledgeGapModel(
                gap_type=cand["gap_type"],
                associated_entity=cand["associated_entity"],
                layer=cand["layer"],
                description=cand["description"],
                supporting_db_evidence_json=json.dumps(cand["supporting_db_evidence"]),
                research_objective=cand["research_objective"],
                priority=cand["priority"],
                expected_information=cand["expected_information"],
                recommended_categories_json=json.dumps(cand["recommended_categories"]),
                estimated_cost_tokens=2000,
                status="OPEN",
            )
            db.add(gap_row)
            db.flush()
            created.append(self.serialize_gap(gap_row))
        db.commit()
        logger.info(f"KnowledgeGapDiscoveryAgent identified {len(created)} new gap hypothesis(es).")
        return created

    def select_next_eligible_gap(self, db: Session) -> Optional[KnowledgeGapModel]:
        """Select highest-priority OPEN/PLANNED gap not currently in cooldown."""
        now = datetime.now(timezone.utc)
        gaps = (
            db.query(KnowledgeGapModel)
            .filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED"]))
            .order_by(KnowledgeGapModel.priority.asc(), KnowledgeGapModel.id.asc())
            .all()
        )
        for g in gaps:
            cd = g.cooldown_until
            if cd is not None:
                if cd.tzinfo is None:
                    cd = cd.replace(tzinfo=timezone.utc)
                if cd > now:
                    continue
            return g
        return None

    def mark_gap_cooldown(self, db: Session, gap_id: int, minutes: int = 120) -> None:
        """Place a gap into cooldown so failed or stalled gaps are not retried immediately."""
        gap = db.query(KnowledgeGapModel).filter(KnowledgeGapModel.id == gap_id).first()
        if gap:
            gap.cooldown_until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
            db.commit()

    @staticmethod
    def serialize_gap(g: KnowledgeGapModel) -> Dict[str, Any]:
        return {
            "id": g.id,
            "gap_type": g.gap_type,
            "associated_entity": g.associated_entity,
            "layer": g.layer,
            "description": g.description,
            "supporting_db_evidence": json.loads(g.supporting_db_evidence_json or "{}"),
            "research_objective": g.research_objective,
            "priority": g.priority,
            "expected_information": g.expected_information,
            "recommended_categories": json.loads(g.recommended_categories_json or "[]"),
            "estimated_cost_tokens": g.estimated_cost_tokens,
            "status": g.status,
            "plan": json.loads(g.plan_json) if g.plan_json else None,
            "resolution_notes": g.resolution_notes,
            "created_at": g.created_at.isoformat() if g.created_at else None,
        }


gap_discovery_agent = KnowledgeGapDiscoveryAgent()

