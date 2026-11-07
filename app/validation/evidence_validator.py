"""Evidence Validation Engine: Verifies ground-truth passage quotes, units, contradictions, and reversed relationships."""

import re
from typing import List, Dict, Any, Optional
from app.models.schemas import (
    ExtractedEntitySchema,
    ExtractedRelationshipSchema,
    ExtractedPropertySchema,
    ExtractedMathematicalModelSchema,
    ControlledPredicate,
    VerificationStatus,
    EvidenceCategory
)
from app.core.logging_config import logger


class EvidenceValidationReport:
    def __init__(self):
        self.status = VerificationStatus.VERIFIED
        self.issues: List[str] = []
        self.contradictions: List[str] = []
        self.warnings: List[str] = []
        self.confidence_score: float = 1.0


class EvidenceValidationEngine:
    """Independent validator checking factual grounding, units, completeness, and contradictions."""
    
    # Standard engineering units whitelist
    VALID_UNITS = {
        "m", "cm", "mm", "um", "nm", "kg", "g", "mg", "s", "ms", "us", "ns",
        "A", "mA", "uA", "V", "mV", "kV", "W", "mW", "kW", "J", "kJ", "eV",
        "K", "C", "degC", "Pa", "kPa", "MPa", "GPa", "bar", "Hz", "kHz", "MHz", "GHz",
        "W/m*K", "W/(m*K)", "g/cm^3", "lm", "lm/W", "cd", "F", "uF", "nF", "pF",
        "H", "mH", "uH", "Ohm", "kOhm", "MOhm", "%"
    }

    # Expected layer hierarchy for directional validation
    LAYER_HIERARCHY = {
        "Layer 1: Product": 1,
        "Layer 2: Subsystem": 2,
        "Layer 3: Component": 3,
        "Layer 4: Material": 4,
        "Layer 5: Physical/Chemical Principle": 5,
        "Layer 6: Mathematical Model": 6
    }

    def validate_entity(self, entity: ExtractedEntitySchema, source_text: str) -> EvidenceValidationReport:
        report = EvidenceValidationReport()
        
        # 1. Exact passage grounding
        if not entity.description:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Entity missing technical description.")
            report.confidence_score -= 0.2

        # 2. Check if name appears in source text (case-insensitive)
        if source_text and entity.name.lower() not in source_text.lower():
            # Check aliases
            alias_found = any(a.lower() in source_text.lower() for a in entity.aliases)
            if not alias_found:
                report.status = VerificationStatus.NEEDS_REVIEW
                report.warnings.append(f"Entity '{entity.name}' not directly mentioned in document text.")
                report.confidence_score -= 0.15

        # 3. Validate properties
        for prop in entity.properties:
            prop_report = self.validate_property(prop, source_text)
            if prop_report.status == VerificationStatus.NEEDS_REVIEW:
                report.status = VerificationStatus.NEEDS_REVIEW
                report.issues.extend(prop_report.issues)

        return report

    def validate_property(self, prop: ExtractedPropertySchema, source_text: str) -> EvidenceValidationReport:
        report = EvidenceValidationReport()
        
        # Unit check
        if prop.unit and prop.unit not in self.VALID_UNITS:
            report.warnings.append(f"Property '{prop.property_name}' has non-standard unit '{prop.unit}'.")
            
        # Grounding passage verification
        if not prop.evidence_passage:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Property '{prop.property_name}' lacks verbatim evidence passage.")
            report.confidence_score -= 0.3
        elif source_text and prop.evidence_passage.lower() not in source_text.lower():
            report.warnings.append(f"Property evidence passage for '{prop.property_name}' not an exact substring.")
            
        return report

    def validate_relationship(
        self,
        rel: ExtractedRelationshipSchema,
        source_layer: Optional[str] = None,
        target_layer: Optional[str] = None
    ) -> EvidenceValidationReport:
        report = EvidenceValidationReport()
        
        # Check reversed relationships
        # e.g., A Material cannot 'contain' a Product
        if source_layer and target_layer:
            s_level = self.LAYER_HIERARCHY.get(source_layer, 0)
            t_level = self.LAYER_HIERARCHY.get(target_layer, 0)
            
            if rel.predicate in [ControlledPredicate.CONTAINS, ControlledPredicate.CONSISTS_OF]:
                if s_level > t_level:
                    report.status = VerificationStatus.NEEDS_REVIEW
                    report.issues.append(
                        f"Reversed relationship detected: Higher layer entity ({target_layer}) cannot be contained in lower layer ({source_layer})."
                    )
                    report.confidence_score -= 0.4
                    
            if rel.predicate == ControlledPredicate.MADE_OF:
                # Target should be Material (Layer 4)
                if target_layer != "Layer 4: Material":
                    report.warnings.append(f"Target of 'made_of' predicate should ideally be Layer 4: Material, got {target_layer}.")

        if not rel.evidence_passage:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Relationship has no supporting evidence passage.")
            report.confidence_score -= 0.3

        return report

    def validate_mathematical_model(self, model: ExtractedMathematicalModelSchema) -> EvidenceValidationReport:
        report = EvidenceValidationReport()
        
        # Equation completeness
        if not model.equation or "=" not in model.equation:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Mathematical model '{model.model_name}' has incomplete equation (no equality).")
            report.confidence_score -= 0.3

        # Check for variable definitions
        if not model.variables:
            report.warnings.append(f"Model '{model.model_name}' has no variable definitions.")
            report.confidence_score -= 0.1

        # Check evidence
        if not model.evidence_passage:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Mathematical model missing evidence passage.")
            report.confidence_score -= 0.25

        return report

    def detect_property_contradictions(
        self,
        existing_values: List[Dict[str, Any]],
        new_value: Dict[str, Any]
    ) -> Optional[str]:
        """
        Detect numerical or categorical contradictions across multiple documents for the same property.
        Never silently overwrite; flag for human expert review.
        """
        new_val_str = str(new_value.get("value", "")).strip()
        new_unit = new_value.get("unit")
        
        for item in existing_values:
            old_val_str = str(item.get("value", "")).strip()
            old_unit = item.get("unit")
            
            # If units match and both are floats, check if difference is substantial (> 20%)
            try:
                n_val = float(re.findall(r"[-+]?(?:\d*\.\d+|\d+)", new_val_str)[0])
                o_val = float(re.findall(r"[-+]?(?:\d*\.\d+|\d+)", old_val_str)[0])
                if new_unit == old_unit and abs(n_val - o_val) / max(abs(o_val), 1e-6) > 0.20:
                    return f"Contradiction: Existing source reported {o_val} {old_unit}, but new source reports {n_val} {new_unit} (difference > 20%)."
            except (IndexError, ValueError):
                if new_val_str.lower() != old_val_str.lower() and new_unit == old_unit:
                    return f"Categorical discrepancy: Existing source reported '{old_val_str}', but new source reports '{new_val_str}'."

        return None


evidence_validator = EvidenceValidationEngine()
