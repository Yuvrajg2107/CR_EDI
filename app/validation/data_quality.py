"""Phase 10: Data Quality Audit and Reversible Quarantine of Legacy Heuristic Records."""

import json
import os
from typing import Any, Dict, List
from sqlalchemy.orm import Session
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

HEURISTIC_PASSAGE_PREFIXES = (
    "Architectural subsystem reference in",
    "Component integration described in source",
    "Material composition referenced in text",
    "Governing equation for thermal dissipation",
    "Ideal diode formulation governing",
    "Document mentions technical operations involving",
    "Source details functional operations of",
    "Material ",
    "Physical mechanism ",
)

BASELINE_SEED_NAMES = {
    "LED Television",
    "Power Management Subsystem",
    "Display & Backlight Subsystem",
    "Thermal Dissipation Subsystem",
    "Power MOSFET Switch",
    "High-Power InGaN LED Chip",
    "Extruded Aluminium Heat Sink",
    "Gallium Nitride",
    "Silicon",
    "Aluminium Alloy 6063",
    "Electroluminescence",
    "Joule Heating",
    "Fourier Heat Conduction",
}


def is_generic_heuristic_passage(passage: str) -> bool:
    p = (passage or "").strip()
    if not p:
        return True
    return any(p.startswith(pref) for pref in HEURISTIC_PASSAGE_PREFIXES)


def generate_data_quality_report(db: Session) -> Dict[str, Any]:
    """Inspect existing database records for missing provenance, heuristic templates, and verification gaps."""
    total_docs = db.query(DocumentRecord).count()
    total_entities = db.query(ExtractedEntityModel).count()
    total_rels = db.query(ExtractedRelationshipModel).count()
    total_models = db.query(MathematicalModelModel).count()
    total_evidence = db.query(EvidenceRecordModel).count()

    entities_missing_doc = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.document_id.is_(None)).count()
    unapproved_verified_entities = (
        db.query(ExtractedEntityModel)
        .filter(ExtractedEntityModel.review_status == "VERIFIED", ExtractedEntityModel.approved_by.is_(None))
        .count()
    )
    unapproved_verified_rels = (
        db.query(ExtractedRelationshipModel)
        .filter(ExtractedRelationshipModel.review_status == "VERIFIED", ExtractedRelationshipModel.approved_by.is_(None))
        .count()
    )
    unapproved_verified_models = (
        db.query(MathematicalModelModel)
        .filter(MathematicalModelModel.review_status == "VERIFIED", MathematicalModelModel.approved_by.is_(None))
        .count()
    )

    all_ev = db.query(EvidenceRecordModel).all()
    heuristic_ev_count = sum(1 for ev in all_ev if ev.is_heuristic_generated or is_generic_heuristic_passage(ev.supporting_passage))

    approved_entities = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED").count()
    approved_rels = db.query(ExtractedRelationshipModel).filter(ExtractedRelationshipModel.review_status == "APPROVED").count()
    approved_models = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED").count()

    # Document integrity breakdown (non-destructive verification)
    all_docs = db.query(DocumentRecord).all()
    downloaded_with_file = 0
    downloaded_missing_file = 0
    metadata_only_docs = 0
    missing_file_doc_ids = set()
    for d in all_docs:
        st = (d.download_status or "").upper()
        if st == "METADATA_ONLY":
            metadata_only_docs += 1
        elif st == "DOWNLOADED":
            if d.file_path and os.path.exists(d.file_path):
                downloaded_with_file += 1
            else:
                downloaded_missing_file += 1
                missing_file_doc_ids.add(d.id)

    approved_entities_depending_on_missing_files = 0
    if missing_file_doc_ids:
        approved_entities_depending_on_missing_files = (
            db.query(ExtractedEntityModel)
            .filter(
                ExtractedEntityModel.review_status == "APPROVED",
                ExtractedEntityModel.document_id.in_(missing_file_doc_ids),
            )
            .count()
        )

    return {
        "generated_at": utcnow().isoformat(),
        "totals": {
            "documents": total_docs,
            "entities": total_entities,
            "relationships": total_rels,
            "mathematical_models": total_models,
            "evidence_records": total_evidence,
        },
        "approved_counts": {
            "entities": approved_entities,
            "relationships": approved_rels,
            "mathematical_models": approved_models,
        },
        "document_integrity": {
            "downloaded_with_valid_file": downloaded_with_file,
            "downloaded_missing_file": downloaded_missing_file,
            "metadata_only": metadata_only_docs,
            "approved_entities_depending_on_missing_files": approved_entities_depending_on_missing_files,
        },
        "quality_findings": {
            "entities_missing_document_id": entities_missing_doc,
            "heuristic_or_generic_evidence_records": heuristic_ev_count,
            "legacy_verified_entities_without_human_approval": unapproved_verified_entities,
            "legacy_verified_relationships_without_human_approval": unapproved_verified_rels,
            "legacy_verified_models_without_human_approval": unapproved_verified_models,
        },
        "recommendation": (
            "Isolate legacy VERIFIED heuristic records into NEEDS_REVIEW without deleting rows "
            "so only human-approved or baseline-seeded records enter the approved knowledge graph."
        ),
    }


def quarantine_unverified_legacy_records(db: Session) -> Dict[str, int]:
    """
    Reversible, non-destructive data-quality remediation:
    - Preserves all existing rows (0 deletions).
    - Labels baseline seed records as BASELINE_SEED.
    - Flags generic heuristic evidence records as is_heuristic_generated=True, validation_status='UNVERIFIED_HEURISTIC'.
    - Moves non-human-approved VERIFIED entities/relationships/models to NEEDS_REVIEW and records an AuditLog snapshot.
    """
    stats = {
        "baseline_tagged": 0,
        "evidence_flagged_heuristic": 0,
        "entities_isolated": 0,
        "relationships_isolated": 0,
        "models_isolated": 0,
    }

    # 1. Tag baseline seed records
    for e in db.query(ExtractedEntityModel).filter(ExtractedEntityModel.document_id.is_(None)).all():
        if e.name in BASELINE_SEED_NAMES and e.review_status == "APPROVED":
            if e.extraction_method != "BASELINE_SEED":
                e.extraction_method = "BASELINE_SEED"
                e.approved_by = e.approved_by or "baseline_seed"
                stats["baseline_tagged"] += 1

    # 2. Flag generic heuristic evidence
    for ev in db.query(EvidenceRecordModel).all():
        if is_generic_heuristic_passage(ev.supporting_passage):
            if not ev.is_heuristic_generated or ev.validation_status == "VERIFIED":
                ev.is_heuristic_generated = True
                ev.validation_status = "UNVERIFIED_HEURISTIC"
                ev.validation_notes = "Flagged by Phase 10 audit: generic heuristic passage lacking verbatim source match."
                ev.extraction_provider = ev.extraction_provider or "legacy_heuristic"
                stats["evidence_flagged_heuristic"] += 1

    # 3. Isolate unapproved 'VERIFIED' entities/relationships/models into NEEDS_REVIEW
    for e in (
        db.query(ExtractedEntityModel)
        .filter(ExtractedEntityModel.review_status == "VERIFIED", ExtractedEntityModel.approved_by.is_(None))
        .all()
    ):
        e.review_status = "NEEDS_REVIEW"
        e.extraction_method = "LEGACY_HEURISTIC_CANDIDATE"
        stats["entities_isolated"] += 1

    for r in (
        db.query(ExtractedRelationshipModel)
        .filter(ExtractedRelationshipModel.review_status == "VERIFIED", ExtractedRelationshipModel.approved_by.is_(None))
        .all()
    ):
        r.review_status = "NEEDS_REVIEW"
        r.extraction_method = "LEGACY_HEURISTIC_CANDIDATE"
        stats["relationships_isolated"] += 1

    for m in (
        db.query(MathematicalModelModel)
        .filter(MathematicalModelModel.review_status == "VERIFIED", MathematicalModelModel.approved_by.is_(None))
        .all()
    ):
        m.review_status = "NEEDS_REVIEW"
        m.extraction_method = "LEGACY_HEURISTIC_CANDIDATE"
        stats["models_isolated"] += 1

    if sum(stats.values()) > 0:
        db.add(
            AuditLogModel(
                action="PHASE10_REVERSIBLE_DATA_QUALITY_QUARANTINE",
                entity_type="DATABASE",
                details_json=json.dumps(stats),
            )
        )
        db.commit()

    return stats

