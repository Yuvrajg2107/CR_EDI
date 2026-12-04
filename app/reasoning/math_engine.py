"""Safe Mathematical Reasoning Engine using SymPy on verified equations only."""

import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sympy import Symbol, SympifyError, sympify
from app.models.database import MathematicalModelModel


FORBIDDEN_TOKENS = ("__", "import", "eval", "exec", "open", "os.", "sys.", "lambda")


class SafeMathReasoningEngine:
    """Evaluates approved Layer 6 mathematical models safely without arbitrary code execution."""

    @staticmethod
    def _parse_rhs(equation: str) -> str:
        eq = (equation or "").strip()
        if "=" in eq:
            _, rhs = eq.split("=", 1)
            return rhs.strip()
        return eq

    @staticmethod
    def _sanitize_latex_to_sympy(expr: str) -> str:
        s = expr.replace("\\cdot", "*").replace("\\times", "*")
        s = s.replace("\\nabla", "grad_")
        s = re.sub(r"\\frac\{([^}]+)\}\{([^}]+)\}", r"((\1)/(\2))", s)
        s = s.replace("{", "(").replace("}", ")")
        s = s.replace("^", "**")
        return s

    def evaluate_model(
        self,
        model_name: str,
        variable_values: Dict[str, float],
        db: Session,
    ) -> Dict[str, Any]:
        model = (
            db.query(MathematicalModelModel)
            .filter(
                MathematicalModelModel.model_name.ilike(f"%{model_name}%"),
                MathematicalModelModel.review_status == "APPROVED",
            )
            .first()
        )
        if not model:
            return {
                "success": False,
                "error": f"No human-approved mathematical model matching '{model_name}' found.",
                "status": "INSUFFICIENT_APPROVED_MODEL",
            }

        variables = json.loads(model.variables_json or "{}")
        units = json.loads(model.units_json or "{}")
        rhs_raw = self._parse_rhs(model.equation)
        if any(tok in rhs_raw.lower() for tok in FORBIDDEN_TOKENS):
            return {"success": False, "error": "Equation rejected by safety filter."}

        rhs_clean = self._sanitize_latex_to_sympy(rhs_raw)
        sym_locals = {k: Symbol(k) for k in set(variables.keys()) | set(variable_values.keys()) | {"I", "E", "N", "S", "Q", "O"}}
        try:
            expr = sympify(rhs_clean, locals=sym_locals)
        except (SympifyError, Exception) as exc:
            return {
                "success": False,
                "model_name": model.model_name,
                "equation": model.equation,
                "error": f"Equation notation requires symbolic manual evaluation ({exc}).",
                "assumptions": model.assumptions,
            }

        free_syms = {str(s) for s in expr.free_symbols}
        missing = sorted(s for s in free_syms if s not in variable_values)
        if missing:
            return {
                "success": False,
                "model_name": model.model_name,
                "equation": model.equation,
                "required_variables": sorted(free_syms),
                "missing_variables": missing,
                "units": units,
                "error": f"Insufficient variable values provided. Missing: {', '.join(missing)}.",
            }

        subs = {s: float(variable_values[s]) for s in free_syms}
        try:
            val = float(expr.evalf(subs=subs))
        except Exception as exc:
            return {"success": False, "error": f"Numeric evaluation failed: {exc}"}

        return {
            "success": True,
            "model_name": model.model_name,
            "equation": model.equation,
            "inputs": subs,
            "result": val,
            "units": units,
            "variables": variables,
            "assumptions": model.assumptions,
            "validity_range": model.validity_range,
            "provenance_status": "APPROVED_MODEL_CALCULATION",
        }


safe_math_engine = SafeMathReasoningEngine()
