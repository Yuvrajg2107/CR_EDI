"""Tests for evidence validation, contradiction detection, and reversed relationship detection."""

import pytest
from app.validation.evidence_validator import evidence_validator
from app.models.schemas import (
    ExtractedEntitySchema,
    ExtractedPropertySchema,
    ExtractedRelationshipSchema,
    ControlledPredicate,
    EngineeringLayer,
    VerificationStatus
)


def test_validate_entity_grounding():
    doc_text = "The Gallium Nitride semiconductor material exhibits high breakdown voltage."
    
    # Grounded entity
    valid_ent = ExtractedEntitySchema(
        name="Gallium Nitride",
        layer=EngineeringLayer.LAYER_4_MATERIAL,
        description="Wide bandgap semiconductor material",
        evidence_passage="Gallium Nitride semiconductor material exhibits high breakdown voltage."
    )
    report = evidence_validator.validate_entity(valid_ent, doc_text)
    assert report.status == VerificationStatus.VERIFIED

    # Ungrounded entity missing from text
    ungrounded_ent = ExtractedEntitySchema(
        name="Graphene Supercapacitor",
        layer=EngineeringLayer.LAYER_3_COMPONENT,
        description="Ultra-high capacitance energy storage",
        evidence_passage=""
    )
    report_un = evidence_validator.validate_entity(ungrounded_ent, doc_text)
    assert report_un.status == VerificationStatus.NEEDS_REVIEW


def test_reversed_relationship_detection():
    # Lower layer containing higher layer (e.g. Material containing Product) is reversed!
    reversed_rel = ExtractedRelationshipSchema(
        source_entity="Gallium Nitride",
        predicate=ControlledPredicate.CONTAINS,
        target_entity="LED Television",
        explanation="Material allegedly contains product",
        evidence_passage="Sample passage"
    )
    report = evidence_validator.validate_relationship(
        reversed_rel,
        source_layer="Layer 4: Material",
        target_layer="Layer 1: Product"
    )
    assert report.status == VerificationStatus.NEEDS_REVIEW
    assert any("Reversed relationship detected" in issue for issue in report.issues)


def test_property_contradiction_detection():
    existing = [{"value": "3.4", "unit": "eV"}]
    # Substantial discrepancy (>20%)
    contradicting = {"value": "1.1", "unit": "eV"}
    
    contradiction = evidence_validator.detect_property_contradictions(existing, contradicting)
    assert contradiction is not None
    assert "Contradiction" in contradiction

