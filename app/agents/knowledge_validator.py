"""Deterministically check extracted knowledge against its source."""

import re
from typing import Any, Dict, List, Optional
from app.models.schemas import DocumentExtractionResult, VerificationStatus
from app.validation.evidence_validator import evidence_validator


def _publisher_equation_passage(equation: str, source_text: str) -> str | None:
    source = " ".join(source_text.split())
    pattern = rf"\[Source equation\] (?P<passage>{re.escape(equation.strip())} (?:where|with) [^\[\]]{{8,600}}?)(?=\.\s|\.$)"
    matches = list(re.finditer(pattern, source, re.IGNORECASE))
    return matches[0]["passage"] if len(matches) == 1 else None


class KnowledgeValidationAgent:
    """
    Validates extracted candidate entities, properties, relationships, and equations.
    Keeps AI confidence strictly separate from scientific validation status.
    Leaves final evidence decisions to the automatic persistence step.
    """

    role = "knowledge_validation_agent"

    def validate_extraction(
        self,
        extraction: DocumentExtractionResult,
        source_text: str,
    ) -> Dict[str, Any]:
        entity_layers: Dict[str, str] = {}
        for ent in extraction.entities:
            layer_str = ent.layer.value if hasattr(ent.layer, "value") else str(ent.layer)
            entity_layers[ent.name] = layer_str

        validated_entities: List[Dict[str, Any]] = []
        validated_relationships: List[Dict[str, Any]] = []
        validated_models: List[Dict[str, Any]] = []
        rejected_count = 0

        for ent in extraction.entities:
            rep = evidence_validator.validate_entity(ent, source_text)
            passage_matched = evidence_validator.passage_matches_source(ent.evidence_passage or "", source_text)
            if not passage_matched:
                rep.warnings.append("Entity evidence passage not matched verbatim in source text.")
            # Never auto-approve via validator; mark PENDING if grounded, NEEDS_REVIEW if issues
            status = VerificationStatus.NEEDS_REVIEW.value if (rep.issues or rep.warnings) else VerificationStatus.PENDING.value
            validated_entities.append({
                "schema": ent,
                "validation_report": rep,
                "review_status": status,
                "evidence_validation_status": rep.status.value,
                "passage_matched": passage_matched,
                "verified_property_passages": {
                    prop.evidence_passage for prop in ent.properties
                    if evidence_validator.passage_matches_source(prop.evidence_passage, source_text)
                },
            })

        for rel in extraction.relationships:
            s_layer = entity_layers.get(rel.source_entity)
            t_layer = entity_layers.get(rel.target_entity)
            rep = evidence_validator.validate_relationship(rel, source_layer=s_layer, target_layer=t_layer)

            # Exact passage check against source text
            passage_matched = bool(
                rel.evidence_passage
                and source_text
                and evidence_validator.passage_matches_source(rel.evidence_passage, source_text)
            )
            if not passage_matched:
                rep.warnings.append("Relationship evidence passage not matched verbatim in source text.")
                rep.status = VerificationStatus.NEEDS_REVIEW

            if rep.issues:
                status = VerificationStatus.NEEDS_REVIEW.value
            elif not passage_matched:
                status = VerificationStatus.NEEDS_REVIEW.value
            else:
                status = VerificationStatus.PENDING.value

            validated_relationships.append({
                "schema": rel,
                "validation_report": rep,
                "review_status": status,
                "evidence_validation_status": "VERIFIED_PASSAGE" if passage_matched and not rep.issues else "NEEDS_REVIEW",
                "passage_matched": passage_matched,
            })

        for mod in extraction.mathematical_models:
            if source_text and mod.evidence_passage.strip() == mod.equation.strip():
                passage = _publisher_equation_passage(mod.equation, source_text)
                if passage:
                    mod = mod.model_copy(update={"evidence_passage": passage})
            rep = evidence_validator.validate_mathematical_model(mod)
            passage_matched = bool(
                mod.evidence_passage
                and source_text
                and evidence_validator.passage_matches_source(mod.evidence_passage, source_text)
            )
            if not passage_matched:
                rep.warnings.append("Model evidence passage not matched verbatim in source text.")
            status = VerificationStatus.NEEDS_REVIEW.value if (rep.issues or not passage_matched) else VerificationStatus.PENDING.value
            validated_models.append({
                "schema": mod,
                "validation_report": rep,
                "review_status": status,
                "evidence_validation_status": "VERIFIED_PASSAGE" if passage_matched and not rep.issues else "NEEDS_REVIEW",
                "passage_matched": passage_matched,
            })

        return {
            "source_text": source_text,
            "entities": validated_entities,
            "relationships": validated_relationships,
            "mathematical_models": validated_models,
            "rejected_count": rejected_count,
        }


knowledge_validation_agent = KnowledgeValidationAgent()

