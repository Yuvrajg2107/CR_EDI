"""Read-only Approved Knowledge Snapshot Adapter (WP1 §7.3)."""

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.database import (
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
)
from app.reasoning.contracts import MathematicalModelSpec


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


def load_db_snapshot(db: Session, approved_only: bool = True) -> KnowledgeSnapshot:
    """Load an immutable read-only snapshot of approved graph records from SQLite."""
    ent_q = db.query(ExtractedEntityModel)
    rel_q = db.query(ExtractedRelationshipModel)
    prop_q = db.query(ExtractedPropertyModel)
    mod_q = db.query(MathematicalModelModel)
    if approved_only:
        ent_q = ent_q.filter(ExtractedEntityModel.review_status == "APPROVED")
        rel_q = rel_q.filter(ExtractedRelationshipModel.review_status == "APPROVED")
        prop_q = prop_q.filter(ExtractedPropertyModel.review_status == "APPROVED")
        mod_q = mod_q.filter(MathematicalModelModel.review_status == "APPROVED")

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

    ev_rows = db.query(EvidenceRecordModel).all()
    ev_by_rel: Dict[str, List[EvidenceRecordModel]] = {}
    all_ev_ids: List[str] = []
    for ev in ev_rows:
        if ev.relationship_id:
            ev_by_rel.setdefault(ev.relationship_id, []).append(ev)
        all_ev_ids.append(ev.id)

    edges: List[SnapshotEdge] = []
    for r in rel_q.all():
        if r.source_entity_id not in entities_by_id or r.target_entity_id not in entities_by_id:
            continue
        rel_evs = ev_by_rel.get(r.id, [])
        has_conflict = any((ev.validation_status or "").upper() == "CONFLICTING_EVIDENCE" for ev in rel_evs)
        edges.append(
            SnapshotEdge(
                id=r.id,
                source_id=r.source_entity_id,
                source_name=entities_by_id[r.source_entity_id]["name"],
                target_id=r.target_entity_id,
                target_name=entities_by_id[r.target_entity_id]["name"],
                predicate=r.predicate,
                explanation=r.explanation or "",
                relationship_type=r.relationship_type or "EMPIRICAL",
                review_status=r.review_status,
                evidence_ids=[ev.id for ev in rel_evs],
                source_references=list(dict.fromkeys(ev.source_title for ev in rel_evs if ev.source_title)),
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
        approved_only=approved_only,
        fixture_only=False,
        entities_by_id=entities_by_id,
        entity_id_by_name=entity_id_by_name,
        edges=edges,
        properties_by_entity=props_by_ent,
    )

