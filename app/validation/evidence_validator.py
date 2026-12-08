"""Evidence Validation Engine: Verifies passage grounding, units, equations, layer order, and contradictions."""

import re
from typing import Any, Dict, List, Optional
from app.models.schemas import (
    ControlledPredicate,
    ExtractedEntitySchema,
    ExtractedMathematicalModelSchema,
    ExtractedPropertySchema,
    ExtractedRelationshipSchema,
    VerificationStatus,
)


class EvidenceValidationReport:
    def __init__(self):
        self.status = VerificationStatus.VERIFIED
        self.issues: List[str] = []
        self.contradictions: List[str] = []
        self.warnings: List[str] = []
        self.confidence_score: float = 1.0


class EvidenceValidationEngine:
    """Independent validator checking factual grounding, units, equation structure, and contradictions."""

    VALID_UNITS = {
        "m", "cm", "mm", "um", "nm", "kg", "g", "mg", "s", "ms", "us", "ns",
        "A", "mA", "uA", "V", "mV", "kV", "W", "mW", "kW", "MW", "J", "kJ", "eV",
        "K", "C", "degC", "Pa", "kPa", "MPa", "GPa", "bar", "Hz", "kHz", "MHz", "GHz",
        "W/m*K", "W/(m*K)", "W/mK", "K/W", "g/cm^3", "kg/m^3", "lm", "lm/W", "cd",
        "F", "uF", "nF", "pF", "H", "mH", "uH", "Ohm", "kOhm", "MOhm", "Ohm*cm",
        "S/m", "MV/cm", "V/um", "J/(kg*K)", "J/K", "mol^-1", "%", "dimensionless",
    }

    LAYER_HIERARCHY = {
        "Layer 1: Product": 1,
        "Layer 2: Subsystem": 2,
        "Layer 3: Component": 3,
        "Layer 4: Material": 4,
        "Layer 5: Physical/Chemical Principle": 5,
        "Layer 6: Mathematical Model": 6,
    }

    CONTROLLED_PREDICATES = {p.value for p in ControlledPredicate}

    PLACEHOLDER_STRINGS = {
        "n/a", "na", "none", "unknown", "not specified", "not specified in the text",
        "not mentioned", "tbd", "placeholder", "null", ""
    }

    @staticmethod
    def _normalize_ws(text: str) -> str:
        return " ".join((text or "").lower().split())

    def is_meaningful_passage(self, passage: str) -> bool:
        """Ensure extracted evidence is a meaningful verbatim passage, not a placeholder."""
        p_norm = self._normalize_ws(passage)
        if not p_norm or p_norm in self.PLACEHOLDER_STRINGS:
            return False
        if len(p_norm) < 20 or len(p_norm.split()) < 4:
            return False
        return True

    def passage_matches_source(self, passage: str, source_text: str) -> bool:
        """Check whether quoted passage matches source text (exact or whitespace-normalized)."""
        if not self.is_meaningful_passage(passage) or not source_text:
            return False
        p_norm = self._normalize_ws(passage)
        s_norm = self._normalize_ws(source_text)
        return p_norm in s_norm

    def validate_entity(self, entity: ExtractedEntitySchema, source_text: str) -> EvidenceValidationReport:
        report = EvidenceValidationReport()

        if not entity.description:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Entity missing technical description.")
            report.confidence_score -= 0.2

        if source_text and entity.name.lower() not in source_text.lower():
            alias_found = any(a.lower() in source_text.lower() for a in entity.aliases)
            if not alias_found:
                report.status = VerificationStatus.NEEDS_REVIEW
                report.warnings.append(f"Entity '{entity.name}' not directly mentioned in document text.")
                report.confidence_score -= 0.15

        for prop in entity.properties:
            prop_report = self.validate_property(prop, source_text)
            if prop_report.status == VerificationStatus.NEEDS_REVIEW:
                report.status = VerificationStatus.NEEDS_REVIEW
                report.issues.extend(prop_report.issues)
            report.warnings.extend(prop_report.warnings)

        report.confidence_score = max(0.05, round(report.confidence_score, 3))
        return report

    def validate_property(self, prop: ExtractedPropertySchema, source_text: str) -> EvidenceValidationReport:
        report = EvidenceValidationReport()

        if prop.unit and prop.unit not in self.VALID_UNITS:
            report.warnings.append(f"Property '{prop.property_name}' has non-standard unit '{prop.unit}'.")

        if not prop.evidence_passage:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Property '{prop.property_name}' lacks verbatim evidence passage.")
            report.confidence_score -= 0.3
        elif source_text and not self.passage_matches_source(prop.evidence_passage, source_text):
            report.status = VerificationStatus.NEEDS_REVIEW
            report.warnings.append(f"Property evidence passage for '{prop.property_name}' not matched verbatim in source text.")
            report.confidence_score -= 0.15

        report.confidence_score = max(0.05, round(report.confidence_score, 3))
        return report

    def validate_relationship(
        self,
        rel: ExtractedRelationshipSchema,
        source_layer: Optional[str] = None,
        target_layer: Optional[str] = None,
    ) -> EvidenceValidationReport:
        report = EvidenceValidationReport()

        pred_str = rel.predicate.value if hasattr(rel.predicate, "value") else str(rel.predicate)
        if pred_str not in self.CONTROLLED_PREDICATES:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Predicate '{pred_str}' is outside the controlled engineering vocabulary.")
            report.confidence_score -= 0.3

        if source_layer and target_layer:
            s_level = self.LAYER_HIERARCHY.get(source_layer, 0)
            t_level = self.LAYER_HIERARCHY.get(target_layer, 0)

            if rel.predicate in [ControlledPredicate.CONTAINS, ControlledPredicate.CONSISTS_OF]:
                if s_level > t_level and t_level > 0:
                    report.status = VerificationStatus.NEEDS_REVIEW
                    report.issues.append(
                        f"Reversed relationship detected: Higher layer entity ({target_layer}) cannot be contained in lower layer ({source_layer})."
                    )
                    report.confidence_score -= 0.4

            if rel.predicate == ControlledPredicate.PART_OF:
                if s_level < t_level and s_level > 0:
                    report.status = VerificationStatus.NEEDS_REVIEW
                    report.issues.append(
                        f"Reversed 'part_of' relationship: Higher layer ({source_layer}) cannot be part_of lower layer ({target_layer})."
                    )
                    report.confidence_score -= 0.4

            if rel.predicate == ControlledPredicate.MADE_OF:
                if target_layer != "Layer 4: Material":
                    report.warnings.append(
                        f"Target of 'made_of' predicate should ideally be Layer 4: Material, got {target_layer}."
                    )

        if not rel.evidence_passage:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Relationship has no supporting evidence passage.")
            report.confidence_score -= 0.3

        report.confidence_score = max(0.05, round(report.confidence_score, 3))
        return report

    def validate_mathematical_model(self, model: ExtractedMathematicalModelSchema, source_text: str = "") -> EvidenceValidationReport:
        report = EvidenceValidationReport()
        eq = (model.equation or "").strip()
        eq_lower = eq.lower()

        if not eq or eq_lower in self.PLACEHOLDER_STRINGS or "not specified" in eq_lower or "=" not in eq:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Mathematical model '{model.model_name}' has incomplete or placeholder equation.")
            report.confidence_score -= 0.4
        else:
            # Check balanced parentheses/braces and truncated LaTeX
            if eq.count("(") != eq.count(")") or eq.count("{") != eq.count("}") or eq.endswith("\\bet") or eq.endswith("of"):
                report.status = VerificationStatus.NEEDS_REVIEW
                report.issues.append(f"Mathematical model '{model.model_name}' has unbalanced or truncated equation syntax.")
                report.confidence_score -= 0.3

        if not model.variables:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append(f"Model '{model.model_name}' has no variable definitions.")
            report.confidence_score -= 0.2

        if not self.is_meaningful_passage(model.evidence_passage or ""):
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Mathematical model missing meaningful verbatim evidence passage.")
            report.confidence_score -= 0.25
        elif source_text and not self.passage_matches_source(model.evidence_passage, source_text):
            report.status = VerificationStatus.NEEDS_REVIEW
            report.warnings.append("Mathematical model evidence passage not matched verbatim in source text.")
            report.confidence_score -= 0.15

        report.confidence_score = max(0.05, round(report.confidence_score, 3))
        return report

    def detect_property_contradictions(
        self,
        existing_values: List[Dict[str, Any]],
        new_value: Dict[str, Any],
    ) -> Optional[str]:
        """
        Detect numerical (>20% divergence) or categorical contradictions across sources.
        Never silently overwrite; flag for human expert review.
        """
        new_val_str = str(new_value.get("value", "")).strip()
        new_unit = new_value.get("unit")

        for item in existing_values:
            old_val_str = str(item.get("value", "")).strip()
            old_unit = item.get("unit")

            try:
                n_val = float(re.findall(r"[-+]?(?:\d*\.\d+|\d+)", new_val_str)[0])
                o_val = float(re.findall(r"[-+]?(?:\d*\.\d+|\d+)", old_val_str)[0])
                if new_unit == old_unit and abs(n_val - o_val) / max(abs(o_val), 1e-6) > 0.20:
                    return (
                        f"Contradiction: Existing source reported {o_val} {old_unit}, "
                        f"but new source reports {n_val} {new_unit} (difference > 20%)."
                    )
            except (IndexError, ValueError):
                if new_val_str.lower() != old_val_str.lower() and new_unit == old_unit:
                    return (
                        f"Categorical discrepancy: Existing source reported '{old_val_str}', "
                        f"but new source reports '{new_val_str}'."
                    )

        return None


evidence_validator = EvidenceValidationEngine()
