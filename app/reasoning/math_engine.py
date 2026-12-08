"""Safe Mathematical Reasoning Engine delegating to allowlisted AST, Pint, and Applicability Solver."""

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.reasoning.contracts import QuantityValue
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.model_registry import model_registry
from app.reasoning.solver import evaluate_model_spec


class SafeMathReasoningEngine:
    """Evaluates approved Layer 6 mathematical models safely without arbitrary code execution."""

    def evaluate_model(
        self,
        model_name: str,
        variable_values: Dict[str, Any],
        db: Session,
    ) -> Dict[str, Any]:
        try:
            spec = model_registry.load_from_db(db, model_name, approved_only=True)
        except ReasoningError as exc:
            return {
                "success": False,
                "error": exc.message,
                "status": exc.code.value,
            }

        if not spec:
            return {
                "success": False,
                "error": f"No human-approved mathematical model matching '{model_name}' found.",
                "status": "INSUFFICIENT_APPROVED_MODEL",
            }

        # Convert raw float or {"value": ..., "unit": ...} inputs into QuantityValue
        q_inputs: Dict[str, QuantityValue] = {}
        input_units = {inp.symbol: inp.unit for inp in spec.inputs}
        for k, v in (variable_values or {}).items():
            if isinstance(v, QuantityValue):
                q_inputs[k] = v
            elif isinstance(v, dict) and "value" in v:
                q_inputs[k] = QuantityValue(value=float(v["value"]), unit=str(v.get("unit") or input_units.get(k, "dimensionless")))
            else:
                q_inputs[k] = QuantityValue(value=float(v), unit=input_units.get(k, "dimensionless"))

        # Check missing variables before running solver to preserve existing API shape
        missing = sorted(inp.symbol for inp in spec.inputs if inp.symbol not in q_inputs and inp.parameter_id not in q_inputs)
        if missing:
            return {
                "success": False,
                "status": ReasoningStatusCode.MISSING_INPUT.value,
                "model_name": spec.model_name,
                "equation": spec.expression,
                "required_variables": sorted(inp.symbol for inp in spec.inputs),
                "missing_variables": missing,
                "units": {**{inp.symbol: inp.unit for inp in spec.inputs}, spec.output.symbol: spec.output.unit},
                "error": f"Insufficient variable values provided. Missing: {', '.join(missing)}.",
            }

        trace = evaluate_model_spec(spec, q_inputs, approved_only=True)
        if trace.status_code != ReasoningStatusCode.OK or trace.baseline_output is None:
            return {
                "success": False,
                "status": trace.status_code.value,
                "model_name": spec.model_name,
                "equation": spec.expression,
                "error": trace.error_detail or "Calculation failed applicability checks.",
                "checks": [c.model_dump() for c in trace.checks],
            }

        return {
            "success": True,
            "status": ReasoningStatusCode.OK.value,
            "model_id": spec.model_id,
            "model_name": spec.model_name,
            "equation": spec.expression,
            "inputs": {k: v.value for k, v in trace.normalized_inputs.items()},
            "result": trace.baseline_output.value,
            "output_unit": trace.baseline_output.unit,
            "units": {**{inp.symbol: inp.unit for inp in spec.inputs}, spec.output.symbol: spec.output.unit},
            "variables": {inp.symbol: inp.description for inp in spec.inputs},
            "assumptions": spec.assumptions,
            "checks": [c.model_dump() for c in trace.checks],
            "unit_conversions": trace.unit_conversions,
            "evidence_ids": trace.evidence_ids,
            "provenance_status": "APPROVED_MODEL_CALCULATION",
        }


safe_math_engine = SafeMathReasoningEngine()
