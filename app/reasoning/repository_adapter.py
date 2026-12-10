"""Read-only Approved Knowledge Snapshot Adapter (WP1 §7.3)."""

from dataclasses import dataclass, field
import hashlib
import json
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models.database import (
    EvidenceRecordModel,
    DocumentRecord,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
)
from app.reasoning.contracts import MathematicalModelSpec
from app.models.schemas import EngineeringLayer
from app.validation.evidence_validator import is_reviewable_source_evidence
from app.validation.automatic_knowledge import ACCEPTED_EVIDENCE_STATES, relationship_passage_supports


def scientific_entity_criteria():
    entity = ExtractedEntityModel
    challenge = func.lower(func.coalesce(DocumentRecord.extracted_text_preview, ""))
    return (
        entity.review_status == "APPROVED",
        entity.extraction_method.is_distinct_from("BASELINE_SEED"),
        entity.approved_by.is_distinct_from("baseline_seed"),
        entity.layer.in_(tuple(layer.value for layer in EngineeringLayer)),
        ~func.lower(func.trim(entity.name)).in_(("bot detection service", "access denied", "just a moment")),
        ~entity.document.has(challenge.contains("verifying you are not a bot") | challenge.contains("verify that you are human")),
    )


@dataclass
class SnapshotEdge:
    id: str
    source_id: str
    source_name: str
    target_id: str
    target_name: str
    predicate: str
    explanation: str = ""
    relationship_type: str = "EMPIRICAL"
    review_status: str = "APPROVED"
    effect_sign: str = "unknown"
    model_id: Optional[str] = None
    input_parameter_id: Optional[str] = None
    output_parameter_id: Optional[str] = None
    evidence_ids: List[str] = field(default_factory=list)
    source_references: List[str] = field(default_factory=list)
    supporting_passages: List[str] = field(default_factory=list)
    has_conflict: bool = False


@dataclass
class KnowledgeSnapshot:
    snapshot_id: str
    approved_only: bool
    fixture_only: bool = False
    entities_by_id: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    entity_id_by_name: Dict[str, str] = field(default_factory=dict)
    edges: List[SnapshotEdge] = field(default_factory=list)
    models: Dict[str, MathematicalModelSpec] = field(default_factory=dict)
    properties_by_entity: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)

    def resolve_entity_id(self, entity_id: Optional[str] = None, entity_name: Optional[str] = None) -> Optional[str]:
        if entity_id and entity_id in self.entities_by_id:
            return entity_id
        if entity_name:
            if entity_name in self.entity_id_by_name:
                return self.entity_id_by_name[entity_name]
            low = entity_name.strip().lower()
            for k, eid in self.entity_id_by_name.items():
                if k.lower() == low:
                    return eid
        return None


def compute_snapshot_id(
    entity_ids: List[str],
    edge_ids: List[str],
    model_ids: List[str],
    evidence_ids: List[str],
) -> str:
    payload = {
        "v": "1",
        "entities": sorted(entity_ids),
        "edges": sorted(edge_ids),
        "models": sorted(model_ids),
        "evidence": sorted(evidence_ids),
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return "snap-" + hashlib.sha256(raw).hexdigest()[:16]


def load_db_snapshot(db: Session, approved_only: bool = True, *, scientific_only: bool = False) -> KnowledgeSnapshot:
    """Load a read-only graph snapshot from the configured database."""
    ent_q = db.query(ExtractedEntityModel)
    rel_q = db.query(ExtractedRelationshipModel)
    prop_q = db.query(ExtractedPropertyModel)
    mod_q = db.query(MathematicalModelModel)
    if approved_only or scientific_only:
        ent_q = ent_q.filter(ExtractedEntityModel.review_status == "APPROVED")
        rel_q = rel_q.filter(ExtractedRelationshipModel.review_status == "APPROVED")
        prop_q = prop_q.filter(ExtractedPropertyModel.review_status == "APPROVED")
        mod_q = mod_q.filter(MathematicalModelModel.review_status == "APPROVED")
    if scientific_only:
        ent_q = ent_q.filter(*scientific_entity_criteria())
        rel_q = rel_q.filter(
            ExtractedRelationshipModel.extraction_method.is_distinct_from("BASELINE_SEED"),
            ExtractedRelationshipModel.approved_by.is_distinct_from("baseline_seed"),
        )

    entities_by_id: Dict[str, Dict[str, Any]] = {}
    entity_id_by_name: Dict[str, str] = {}
    for e in ent_q.all():
        entities_by_id[e.id] = {
            "id": e.id,
            "name": e.name,
            "layer": e.layer,
            "category": e.category,
            "description": e.description or "",
            "review_status": e.review_status,
        }
        entity_id_by_name[e.name] = e.id

    ev_q = db.query(EvidenceRecordModel)
    if scientific_only:
        ev_q = ev_q.filter(EvidenceRecordModel.relationship_id.in_(rel_q.with_entities(ExtractedRelationshipModel.id)))
    ev_by_rel: Dict[str, List[EvidenceRecordModel]] = {}
    all_ev_ids: List[str] = []
    for ev in ev_q:
        if ev.relationship_id:
            ev_by_rel.setdefault(ev.relationship_id, []).append(ev)
        all_ev_ids.append(ev.id)

    edges: List[SnapshotEdge] = []
    for r in rel_q.all():
        if r.source_entity_id not in entities_by_id or r.target_entity_id not in entities_by_id:
            continue
        if scientific_only and r.predicate == "is_modelled_by" and entities_by_id[r.target_entity_id]["layer"] != "Layer 6: Mathematical Model":
            continue
        rel_evs = ev_by_rel.get(r.id, [])
        has_conflict = any((ev.validation_status or "").upper() == "CONFLICTING_EVIDENCE" for ev in rel_evs)
        if scientific_only:
            rel_evs = [ev for ev in rel_evs if (
                ev.human_review_status in ACCEPTED_EVIDENCE_STATES
                and is_reviewable_source_evidence(ev)
                and relationship_passage_supports(
                    r.predicate, entities_by_id[r.source_entity_id]["name"],
                    entities_by_id[r.target_entity_id]["name"], ev.supporting_passage,
                )
            )]
        edges.append(
            SnapshotEdge(
                id=r.id,
                source_id=r.source_entity_id,
                source_name=entities_by_id[r.source_entity_id]["name"],
                target_id=r.target_entity_id,
                target_name=entities_by_id[r.target_entity_id]["name"],
                predicate=r.predicate,
                explanation=(rel_evs[0].supporting_passage if scientific_only and rel_evs else r.explanation or ""),
                relationship_type=r.relationship_type or "EMPIRICAL",
                review_status=r.review_status,
                evidence_ids=[ev.id for ev in rel_evs],
                source_references=list(dict.fromkeys(
                    (ev.original_url or ev.source_title) if scientific_only else ev.source_title
                    for ev in rel_evs if ev.source_title or (scientific_only and ev.original_url)
                )),
                supporting_passages=[ev.supporting_passage for ev in rel_evs if ev.supporting_passage],
                has_conflict=has_conflict,
            )
        )

    props_by_ent: Dict[str, List[Dict[str, Any]]] = {}
    for p in prop_q.all():
        props_by_ent.setdefault(p.entity_id, []).append(
            {
                "id": p.id,
                "property_name": p.property_name,
                "value": p.value,
                "unit": p.unit or "dimensionless",
                "review_status": p.review_status,
            }
        )

    model_ids = [m.id for m in mod_q.all()]
    snap_id = compute_snapshot_id(
        list(entities_by_id.keys()),
        [e.id for e in edges],
        model_ids,
        all_ev_ids,
    )
    return KnowledgeSnapshot(
        snapshot_id=snap_id,
        approved_only=approved_only or scientific_only,
        fixture_only=False,
        entities_by_id=entities_by_id,
        entity_id_by_name=entity_id_by_name,
        edges=edges,
        properties_by_entity=props_by_ent,
    )


def count_scientific_coverage(db: Session) -> Dict[str, int]:
    """Fast, column-only equivalent of _reviewed_reasoning_snapshot counts."""
    ent_rows = (
        db.query(ExtractedEntityModel.id, ExtractedEntityModel.layer, ExtractedEntityModel.name)
        .filter(*scientific_entity_criteria())
        .all()
    )
    ent_layers = {eid: layer for eid, layer, _ in ent_rows}
    ent_names = {eid: name for eid, _, name in ent_rows}
    if not ent_layers:
        return {"total_nodes": 0, "total_edges": 0}

    rel_rows = (
        db.query(
            ExtractedRelationshipModel.id,
            ExtractedRelationshipModel.source_entity_id,
            ExtractedRelationshipModel.target_entity_id,
            ExtractedRelationshipModel.predicate,
            ExtractedRelationshipModel.explanation,
        )
        .filter(
            ExtractedRelationshipModel.review_status == "APPROVED",
            ExtractedRelationshipModel.extraction_method.is_distinct_from("BASELINE_SEED"),
            ExtractedRelationshipModel.approved_by.is_distinct_from("baseline_seed"),
        )
        .all()
    )
    candidate_relationships = {}
    for rid, src_id, tgt_id, predicate, explanation in rel_rows:
        if src_id not in ent_layers or tgt_id not in ent_layers:
            continue
        if predicate == "is_modelled_by" and ent_layers[tgt_id] != "Layer 6: Mathematical Model":
            continue
        if not (explanation or "").strip():
            continue
        candidate_relationships[rid] = (predicate, ent_names[src_id], ent_names[tgt_id])

    if not candidate_relationships:
        return {"total_nodes": len(ent_layers), "total_edges": 0}

    ev_rows = (
        db.query(
            EvidenceRecordModel.relationship_id,
            EvidenceRecordModel.document_id,
            EvidenceRecordModel.human_review_status,
            EvidenceRecordModel.validation_status,
            EvidenceRecordModel.is_heuristic_generated,
            EvidenceRecordModel.supporting_passage,
            EvidenceRecordModel.original_url,
            EvidenceRecordModel.source_title,
        )
        .filter(EvidenceRecordModel.relationship_id.in_(candidate_relationships))
        .all()
    )
    has_conflict_by_rel: set[str] = set()
    accepted_by_rel: set[str] = set()
    for rel_id, doc_id, human_st, val_st, is_heur, passage, orig_url, src_title in ev_rows:
        if (val_st or "").upper() == "CONFLICTING_EVIDENCE":
            has_conflict_by_rel.add(rel_id)
        if human_st in ACCEPTED_EVIDENCE_STATES and relationship_passage_supports(
            *candidate_relationships[rel_id], passage,
        ) and is_reviewable_source_evidence(
            SimpleNamespace(
                document_id=doc_id,
                human_review_status=human_st,
                is_heuristic_generated=is_heur,
                validation_status=val_st,
                supporting_passage=passage,
                original_url=orig_url,
                source_title=src_title,
            )
        ):
            accepted_by_rel.add(rel_id)

    total_edges = sum(
        1 for rid in candidate_relationships if rid in accepted_by_rel and rid not in has_conflict_by_rel
    )
    return {"total_nodes": len(ent_layers), "total_edges": total_edges}

