"""Evidence Validation Engine: Verifies passage grounding, units, equations, layer order, and contradictions."""

import re
import unicodedata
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
        "m", "cm", "mm", "um", "nm", "km", "kg", "g", "mg", "ug", "s", "ms", "us", "ns",
        "min", "h", "hr", "hours", "d", "day", "days", "yr", "year", "years",
        "A", "mA", "uA", "V", "mV", "kV", "W", "mW", "kW", "MW", "J", "kJ", "MJ", "eV",
        "Wh", "kWh", "MWh", "Ah", "mAh", "N", "kN", "m/s", "m/h", "m/d", "m/day", "cm/day", "mm/day",
        "m^2", "m2", "cm^2", "cm2", "m^3", "m3", "m^3/s", "m3/s", "m^3/d", "m3/day",
        "L", "mL", "L/s", "L/min", "L/h", "L/day", "L/m2day", "L/m^2/day", "L/m2/day", "L/(m^2*day)", "mL/min",
        "K", "C", "degC", "degF", "F", "Pa", "kPa", "MPa", "GPa", "bar", "atm", "psi",
        "Hz", "kHz", "MHz", "GHz", "rpm", "deg", "degrees", "rad",
        "W/m*K", "W/(m*K)", "W/mK", "K/W", "W/m^2", "W/m2", "J/m^2", "cP", "Pa*s",
        "g/cm^3", "at/cm^3", "atoms/cm^3", "kg/m^3", "kg/m^2", "kg/m2", "kg/m^2/yr", "g/m^2", "g/m2", "g/m^2/day", "g/m2/day", "g/m^2/d",
        "mg/L", "ug/L", "g/L", "ppm", "ppb", "acres", "ha", "USD", "$/acre", "per acre", "USD/acre",
        "lm", "lm/W", "cd", "uF", "nF", "pF", "H", "mH", "uH", "Ohm", "mOhm", "kOhm", "MOhm", "Ohm*cm", "mOhm*cm^2", "mOhm*cm2", "Ω", "mΩ", "Ω·cm", "mΩ·cm²",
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
        cleaned = unicodedata.normalize("NFKC", text or "")
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = re.sub(r"[\u00ad\u200b-\u200d\ufeff]", "", cleaned)
        cleaned = re.sub(r"[\u2010-\u2015\u2212\ufffd]", "-", cleaned)
        cleaned = cleaned.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
        return " ".join(cleaned.lower().split())

    @classmethod
    def _compact_alnum(cls, text: str) -> str:
        norm = cls._normalize_ws(text)
        norm = re.sub(r"\[\s*\d+(?:\s*[-,]\s*\d+)*\s*\]", "", norm)
        return re.sub(r"[^a-z0-9]+", "", norm)

    def is_meaningful_passage(self, passage: str) -> bool:
        """Ensure extracted evidence is a meaningful verbatim passage, not a placeholder."""
        p_norm = self._normalize_ws(passage)
        if not p_norm or p_norm in self.PLACEHOLDER_STRINGS:
            return False
        if len(p_norm) < 20 or len(p_norm.split()) < 4:
            return False
        return True

    def passage_matches_source(self, passage: str, source_text: str) -> bool:
        """Check whether quoted passage matches source text (exact, NFKC/punctuation-normalized, or localized ellipsis)."""
        if not self.is_meaningful_passage(passage) or not source_text:
            return False
        p_norm = self._normalize_ws(passage)
        s_norm = self._normalize_ws(source_text)
        if p_norm in s_norm:
            return True
        # Strip inline bracketed reference numbers like [44] and compare word tokens
        p_no_cite = re.sub(r"\s*\[\s*\d+(?:\s*[-,]\s*\d+)*\s*\]", "", p_norm)
        s_no_cite = re.sub(r"\s*\[\s*\d+(?:\s*[-,]\s*\d+)*\s*\]", "", s_norm)
        p_words = " ".join(re.findall(r"[a-z0-9]+", p_no_cite))
        s_words = " ".join(re.findall(r"[a-z0-9]+", s_no_cite))
        if len(p_words.split()) >= 5 and p_words in s_words:
            return True
        # Handle PDF spacing glitches around chemical formulas / ligatures (e.g. 'NO 3 -N' vs 'NO3-N')
        p_compact = self._compact_alnum(passage)
        s_compact = self._compact_alnum(source_text)
        if len(p_compact) >= 24 and p_compact in s_compact:
            return True
        # Handle quotes trimmed with '...' or '…' inside a single localized window
        if "..." in p_norm or "…" in p_norm:
            parts = [self._compact_alnum(part) for part in re.split(r"\.{3,}|…", p_norm)]
            parts = [part for part in parts if len(part) >= 12]
            if len(parts) >= 2:
                pos = 0
                span_start = None
                for part in parts:
                    idx = s_compact.find(part, pos)
                    if idx == -1:
                        return False
                    if span_start is None:
                        span_start = idx
                    pos = idx + len(part)
                if span_start is not None and (pos - span_start) <= len(p_compact) + 400:
                    return True
        return False

    def validate_entity(self, entity: ExtractedEntitySchema, source_text: str) -> EvidenceValidationReport:
        report = EvidenceValidationReport()

        if not entity.description:
            report.status = VerificationStatus.NEEDS_REVIEW
            report.issues.append("Entity missing technical description.")
            report.confidence_score -= 0.2

        if source_text:
            s_norm = self._normalize_ws(source_text)
            candidates = [entity.name, *(entity.aliases or [])]
            stripped = re.sub(r"\s*\([^)]{2,24}\)\s*$", "", entity.name or "").strip()
            if stripped and stripped != entity.name:
                candidates.append(stripped)
            abbr = re.search(r"\(([A-Z][A-Z0-9]{1,8})\)$", entity.name or "")
            if abbr:
                candidates.append(abbr[1])
            found = any(
                self._normalize_ws(c) in s_norm
                or re.sub(r"[^a-z0-9]+", " ", self._normalize_ws(c)).strip() in re.sub(r"[^a-z0-9]+", " ", s_norm)
                for c in candidates if c and c.strip()
            )
            if not found:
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


def is_reviewable_source_evidence(record) -> bool:
    """Whether this record has a grounded passage that a reviewer may accept."""
    passage = getattr(record, "supporting_passage", "") or ""
    if re.search(
        r"verifying you are not a bot|verify (?:that )?you are human|attention required.{0,30}cloudflare|enable javascript and cookies to continue",
        passage[:1000],
        re.I,
    ):
        return False
    return bool(
        not record.is_heuristic_generated
        and record.validation_status in {"VERIFIED_PASSAGE", "VERIFIED"}
        and record.human_review_status != "REJECTED"
        and (record.document_id or record.original_url)
        and evidence_validator.is_meaningful_passage(passage)
    )
