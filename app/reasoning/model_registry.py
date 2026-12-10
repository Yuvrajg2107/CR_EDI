"""Reviewed Mathematical Model Registry & Safe DB Model Adapter (WP2)."""

import json
import re
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.database import EvidenceRecordModel, MathematicalModelModel
from app.reasoning.contracts import MathematicalModelSpec, ModelVariableSpec, QuantityValue
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.expression_validator import validate_and_compile_expression
from app.validation.evidence_validator import is_reviewable_source_evidence
from app.validation.automatic_knowledge import ACCEPTED_EVIDENCE_STATES


class ModelRegistry:
    """
    Stores reviewed MathematicalModelSpec definitions and adapts APPROVED
    database MathematicalModelModel records without mutating DB state.
    """

    def __init__(self):
        self._models: Dict[str, MathematicalModelSpec] = {}

    def register(self, spec: MathematicalModelSpec) -> MathematicalModelSpec:
        allowed_syms = {spec.output.symbol} | {inp.symbol for inp in spec.inputs} | set(spec.constants.keys())
        # Validate expression at registration time (WP2 §8.2)
        validate_and_compile_expression(spec.rhs_expression, allowed_syms)
        self._models[spec.model_id] = spec
        return spec

    def get(self, model_id: str) -> Optional[MathematicalModelSpec]:
        return self._models.get(model_id)

    def list_models(self, include_fixtures: bool = False) -> List[MathematicalModelSpec]:
        return [
            m for m in self._models.values()
            if include_fixtures or not m.fixture_only
        ]

    @staticmethod
    def _adapt_db_equation(model: MathematicalModelModel) -> Dict[str, str]:
        """
        Safely adapt stored DB equation representations into structured LHS/RHS
        without mutating the stored DB row. Preserves original physical meaning:
        - Fourier heat flux q = -k * \\nabla T -> q = -k * dT_dx (W/m^2, K/m)
        - Shockley diode I = I_s * (e^{\\frac{q V}{n k_B T}} - 1) -> I = I_s * (exp((q*V)/(n*k_B*T)) - 1)
        """
        eq = (model.equation or "").strip()
        if "=" in eq:
            lhs, rhs = eq.split("=", 1)
        else:
            lhs, rhs = "y", eq
        lhs = lhs.strip()
        rhs = rhs.strip()

        # Specific safe normalization for the two audited APPROVED DB forms
        if "\\nabla T" in rhs or "\\nabla" in rhs:
            rhs = rhs.replace("\\nabla T", "dT_dx").replace("\\nabla", "grad_")
        rhs = rhs.replace("\\cdot", "*").replace("\\times", "*")
        rhs = re.sub(r"e\^\\?\{?\\frac\{([^}]+)\}\{([^}]+)\}\}?", r"exp((\1)/(\2))", rhs)
        rhs = re.sub(r"\\frac\{([^}]+)\}\{([^}]+)\}", r"((\1)/(\2))", rhs)
        rhs = rhs.replace("{", "(").replace("}", ")").replace("^", "**")
        # Insert explicit multiplication inside Shockley numerator if space-separated (q V -> q*V)
        rhs = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\b", r"\1*\2", rhs)
        rhs = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)\b", r"\1*\2", rhs)
        return {"lhs": lhs, "rhs": rhs}

    def load_from_db(
        self, db: Session, model_id_or_name: str, approved_only: bool = True, *, require_reviewed_evidence: bool = False,
    ) -> Optional[MathematicalModelSpec]:
        q = db.query(MathematicalModelModel).filter(
            (MathematicalModelModel.id == model_id_or_name)
            | (MathematicalModelModel.model_name.ilike(f"%{model_id_or_name}%"))
        )
        if approved_only:
            q = q.filter(MathematicalModelModel.review_status == "APPROVED")
        row = q.first()
        if not row:
            return None

        if row.review_status != "APPROVED":
            raise ReasoningError(
                ReasoningStatusCode.UNAPPROVED_MODEL,
                f"Model '{row.model_name}' has review_status='{row.review_status}' and cannot be used in production calculations.",
            )

        vars_dict = json.loads(row.variables_json or "{}")
        units_dict = json.loads(row.units_json or "{}")
        adapted = self._adapt_db_equation(row)
        lhs_sym = adapted["lhs"]
        rhs_expr = adapted["rhs"]

        # Map Fourier's T -> dT_dx when \nabla T was adapted
        if "dT_dx" in rhs_expr and "dT_dx" not in vars_dict:
            vars_dict["dT_dx"] = "Temperature gradient"
            units_dict["dT_dx"] = "K/m"
            vars_dict.pop("T", None)
            units_dict.pop("T", None)
        if "n" in rhs_expr and "n" not in vars_dict and "Shockley" in row.model_name:
            vars_dict["n"] = "Ideality factor"
            units_dict["n"] = "dimensionless"
        if "q" in rhs_expr and "q" not in vars_dict and "Shockley" in row.model_name:
            vars_dict["q"] = "Elementary charge"
            units_dict["q"] = "C"
        if "I_s" in rhs_expr and "I_s" not in units_dict:
            units_dict["I_s"] = "A"

        ev_rows = (
            db.query(EvidenceRecordModel)
            .filter(EvidenceRecordModel.model_id == row.id)
            .all()
        )
        if require_reviewed_evidence:
            if row.extraction_method == "BASELINE_SEED" or row.approved_by == "baseline_seed":
                return None
            ev_rows = [ev for ev in ev_rows if ev.human_review_status in ACCEPTED_EVIDENCE_STATES and is_reviewable_source_evidence(ev)]
            if not ev_rows:
                return None
        ev_ids = [ev.id for ev in ev_rows]

        out_unit = units_dict.get(lhs_sym, "dimensionless")
        output_spec = ModelVariableSpec(
            symbol=lhs_sym,
            parameter_id=f"db.{row.id}.{lhs_sym}",
            unit=out_unit,
            quantity_kind="temperature" if out_unit in ("K", "degC") else "scalar",
            description=vars_dict.get(lhs_sym, lhs_sym),
        )
        inputs = []
        for sym, desc in vars_dict.items():
            if sym == lhs_sym:
                continue
            u = units_dict.get(sym, "dimensionless")
            qkind = "temperature" if u in ("K", "degC") else "scalar"
            inputs.append(
                ModelVariableSpec(
                    symbol=sym,
                    parameter_id=f"db.{row.id}.{sym}",
                    unit=u,
                    quantity_kind=qkind,
                    description=desc,
                )
            )

        assumptions = [a.strip() for a in (row.assumptions or "").split(";") if a.strip()]
        # If validity_range/boundary_conditions are missing in DB, do NOT invent them; record empty so applicability flags unknown if needed
        spec = MathematicalModelSpec(
            model_id=row.id,
            version="db-1.0",
            model_name=row.model_name,
            expression=row.equation,
            lhs_symbol=lhs_sym,
            rhs_expression=rhs_expr,
            output=output_spec,
            inputs=inputs,
            assumptions=assumptions,
            boundary_conditions=[row.boundary_conditions] if row.boundary_conditions else [],
            evidence_ids=ev_ids,
            review_status=row.review_status,
            fixture_only=False,
        )
        validate_and_compile_expression(spec.rhs_expression, {lhs_sym} | {i.symbol for i in inputs})
        return spec


model_registry = ModelRegistry()

