"""Centralized WP3 Applicability, Unit, Assumption, Domain, and Validity Validator."""

import ast
import math
from typing import Any, Dict, List, Optional, Tuple
from app.reasoning.contracts import (
    ApplicabilityCheck,
    MathematicalModelSpec,
    ModelVariableSpec,
    QuantityValue,
)
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.expression_validator import validate_and_compile_expression
from app.reasoning.units import convert_quantity, parse_unit, ureg


def _check_bound(
    val: float,
    low: Optional[float],
    low_inc: bool,
    high: Optional[float],
    high_inc: bool,
) -> bool:
    if low is not None:
        if low_inc and val < low:
            return False
        if not low_inc and val <= low:
            return False
    if high is not None:
        if high_inc and val > high:
            return False
        if not high_inc and val >= high:
            return False
    return True


def _eval_pint_dimensionality(expr_str: str, symbol_units: Dict[str, str]) -> Optional[Any]:
    """
    Evaluate dimensional consistency of an allowlisted AST expression using Pint quantities.
    Raises ReasoningError(UNIT_MISMATCH) if addition/subtraction/functions mismatch dimensions.
    """
    normalized = (expr_str or "").strip().replace("^", "**")
    tree = ast.parse(normalized, mode="eval")

    def _walk(node: ast.AST):
        if isinstance(node, ast.Expression):
            return _walk(node.body)
        if isinstance(node, ast.Constant):
            return ureg.Quantity(float(node.value), "dimensionless")
        if isinstance(node, ast.Name):
            if node.id in ("e", "E", "pi"):
                return ureg.Quantity(1.0, "dimensionless")
            u = symbol_units.get(node.id, "dimensionless")
            return ureg.Quantity(1.0, parse_unit(u))
        if isinstance(node, ast.UnaryOp):
            return _walk(node.operand)
        if isinstance(node, ast.BinOp):
            l = _walk(node.left)
            r = _walk(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                if l.dimensionality != r.dimensionality:
                    raise ReasoningError(
                        ReasoningStatusCode.UNIT_MISMATCH,
                        f"Dimensional mismatch in addition/subtraction: {l.dimensionality} vs {r.dimensionality}.",
                    )
                return l
            if isinstance(node.op, ast.Mult):
                return l * r
            if isinstance(node.op, ast.Div):
                return l / r
            if isinstance(node.op, ast.Pow):
                if r.dimensionality != ureg.dimensionless:
                    raise ReasoningError(
                        ReasoningStatusCode.UNIT_MISMATCH,
                        f"Exponent must be dimensionless, got {r.dimensionality}.",
                    )
                if isinstance(node.right, ast.Constant):
                    return l ** float(node.right.value)
                if not any(isinstance(part, ast.Name) and part.id not in {"pi", "e", "E"}
                           for part in ast.walk(node.right)):
                    exponent = validate_and_compile_expression(ast.unparse(node.right), set())
                    return l ** float(exponent)
                if l.dimensionality != ureg.dimensionless:
                    raise ReasoningError(
                        ReasoningStatusCode.UNIT_MISMATCH,
                        "A dimensional base requires a constant exponent.",
                    )
                return ureg.Quantity(1.0, "dimensionless")
        if isinstance(node, ast.Call):
            arg = _walk(node.args[0])
            fn = node.func.id
            if fn in ("exp", "log", "ln", "sin", "cos"):
                if arg.dimensionality != ureg.dimensionless:
                    raise ReasoningError(
                        ReasoningStatusCode.UNIT_MISMATCH,
                        f"Argument to '{fn}()' must be dimensionless, got {arg.dimensionality}.",
                    )
                return ureg.Quantity(1.0, "dimensionless")
            if fn == "sqrt":
                return arg ** 0.5
            if fn == "abs":
                return arg
        return ureg.Quantity(1.0, "dimensionless")

    return _walk(tree)


def validate_model_applicability(
    spec: MathematicalModelSpec,
    raw_inputs: Dict[str, QuantityValue],
    context: Optional[Dict[str, Any]] = None,
    approved_only: bool = True,
    require_evidence: bool = True,
    skip_symbols: Optional[set] = None,
) -> Tuple[Dict[str, float], List[str], List[ApplicabilityCheck]]:
    """
    Execute all WP3 pre-calculation checks:
    1. Approval policy
    2. Evidence presence (unless fixture_only)
    3. Required inputs (missing vs 0.0)
    4. Finite numeric values
    5. Unit conversion to canonical model units + dimensional consistency
    6. Required assumptions / operating context
    7. Physical domain restrictions (INVALID_DOMAIN)
    8. Evidence-supported validity intervals (OUT_OF_RANGE)
    """
    checks: List[ApplicabilityCheck] = []
    ctx = context or {}
    skip = skip_symbols or set()

    # 1. Approval gate
    if approved_only and spec.review_status != "APPROVED":
        raise ReasoningError(
            ReasoningStatusCode.UNAPPROVED_MODEL,
            f"Model '{spec.model_id}' is '{spec.review_status}', not APPROVED.",
        )
    checks.append(ApplicabilityCheck(name="approval_policy", status="passed", code=ReasoningStatusCode.OK, detail="Model approved."))

    # 2. Evidence check
    if require_evidence and not spec.fixture_only and not spec.evidence_ids:
        checks.append(
            ApplicabilityCheck(
                name="scientific_evidence",
                status="unknown",
                code=ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
                detail="Production model has no linked verified evidence_ids.",
            )
        )
    else:
        checks.append(ApplicabilityCheck(name="scientific_evidence", status="passed", code=ReasoningStatusCode.OK, detail="Evidence trace checked."))

    # 3. Context / required assumptions check
    for req_key, req_val in spec.required_context.items():
        if req_key not in ctx:
            raise ReasoningError(
                ReasoningStatusCode.UNKNOWN_ASSUMPTION,
                f"Required operating assumption '{req_key}' (expected {req_val}) is missing from scenario context.",
            )
        if ctx[req_key] != req_val:
            raise ReasoningError(
                ReasoningStatusCode.UNKNOWN_ASSUMPTION,
                f"Operating assumption '{req_key}' is {ctx[req_key]!r}, expected {req_val!r}.",
            )
    if spec.required_context:
        checks.append(ApplicabilityCheck(name="assumptions_and_context", status="passed", code=ReasoningStatusCode.OK, detail="All required assumptions confirmed."))

    # 4 & 5. Inputs, finite values, unit conversion
    normalized_values: Dict[str, float] = {}
    conversion_traces: List[str] = []
    symbol_units: Dict[str, str] = {spec.output.symbol: spec.output.unit}
    for const_sym, const_q in spec.constants.items():
        symbol_units[const_sym] = const_q.unit
    for inp in spec.inputs:
        symbol_units[inp.symbol] = inp.unit
        if inp.symbol in skip:
            continue
        # Match by parameter_id first, then symbol fallback
        qval = raw_inputs.get(inp.parameter_id) or raw_inputs.get(inp.symbol)
        if qval is None:
            raise ReasoningError(
                ReasoningStatusCode.MISSING_INPUT,
                f"Missing required input '{inp.symbol}' ({inp.parameter_id}).",
            )
        if not math.isfinite(qval.value):
            raise ReasoningError(
                ReasoningStatusCode.INVALID_DOMAIN,
                f"Non-finite value for '{inp.symbol}': {qval.value}.",
            )
        norm_val, trace = convert_quantity(
            qval.value,
            qval.unit,
            inp.unit,
            quantity_kind=inp.quantity_kind,
        )
        conversion_traces.append(f"{inp.symbol}: {trace}")

        # 7. Physical domain restrictions
        if not _check_bound(norm_val, inp.domain_min, inp.domain_min_inclusive, inp.domain_max, inp.domain_max_inclusive):
            raise ReasoningError(
                ReasoningStatusCode.INVALID_DOMAIN,
                f"Input '{inp.symbol}' = {norm_val} {inp.unit} violates physical domain [{inp.domain_min}, {inp.domain_max}].",
            )

        # 8. Experimental/model validity range
        if not _check_bound(norm_val, inp.validity_min, inp.validity_min_inclusive, inp.validity_max, inp.validity_max_inclusive):
            raise ReasoningError(
                ReasoningStatusCode.OUT_OF_RANGE,
                f"Input '{inp.symbol}' = {norm_val} {inp.unit} is outside model validity range [{inp.validity_min}, {inp.validity_max}].",
            )

        normalized_values[inp.symbol] = norm_val

    checks.append(ApplicabilityCheck(name="inputs_units_and_bounds", status="passed", code=ReasoningStatusCode.OK, detail="Inputs finite, units compatible, domain & validity bounds satisfied."))

    # 6. Dimensional consistency across equation RHS vs LHS output unit
    rhs_dim_qty = _eval_pint_dimensionality(spec.rhs_expression, symbol_units)
    out_unit_dim = parse_unit(spec.output.unit).dimensionality
    if rhs_dim_qty.dimensionality != out_unit_dim:
        raise ReasoningError(
            ReasoningStatusCode.UNIT_MISMATCH,
            f"Equation dimensional mismatch: RHS has {rhs_dim_qty.dimensionality}, output '{spec.output.symbol}' expects {out_unit_dim} ({spec.output.unit}).",
        )
    checks.append(ApplicabilityCheck(name="dimensional_consistency", status="passed", code=ReasoningStatusCode.OK, detail="LHS and RHS dimensions match."))

    return normalized_values, conversion_traces, checks

