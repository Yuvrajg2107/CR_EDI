"""Deterministic Algebraic Mathematical Solver (WP2 & WP5)."""

import math
from typing import Any, Dict, List, Optional, Tuple
import sympy as sp
from app.reasoning.applicability import _check_bound, validate_model_applicability
from app.reasoning.contracts import (
    ApplicabilityCheck,
    CalculationTrace,
    MathematicalModelSpec,
    ParameterBound,
    QuantityValue,
)
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.expression_validator import validate_and_compile_expression
from app.reasoning.units import convert_quantity


def _eval_compiled(expr: sp.Expr, subs_dict: Dict[str, float]) -> float:
    sym_subs = {sp.Symbol(k, real=True): float(v) for k, v in subs_dict.items()}
    # Check denominator singularities before numeric eval
    _, denom = sp.fraction(sp.together(expr))
    if denom != 1:
        denom_val = denom.evalf(subs=sym_subs)
        if denom_val.is_Number and abs(float(denom_val)) < 1e-15:
            raise ReasoningError(
                ReasoningStatusCode.INVALID_DOMAIN,
                "Division by zero / singularity encountered in equation denominator.",
            )
    val = expr.evalf(subs=sym_subs)
    if not val.is_real:
        raise ReasoningError(
            ReasoningStatusCode.INVALID_DOMAIN,
            f"Equation evaluation produced non-real result: {val}",
        )
    fval = float(val)
    if not math.isfinite(fval):
        raise ReasoningError(
            ReasoningStatusCode.INVALID_DOMAIN,
            f"Equation evaluation produced non-finite result: {fval}",
        )
    return fval


def evaluate_model_spec(
    spec: MathematicalModelSpec,
    baseline_inputs: Dict[str, QuantityValue],
    changed_inputs: Optional[Dict[str, QuantityValue]] = None,
    context: Optional[Dict[str, Any]] = None,
    approved_only: bool = True,
) -> CalculationTrace:
    """
    Deterministically evaluate baseline (and optionally changed) scenarios on an approved model.
    """
    try:
        allowed_syms = {spec.output.symbol} | {i.symbol for i in spec.inputs} | set(spec.constants.keys())
        expr = validate_and_compile_expression(spec.rhs_expression, allowed_syms)

        norm_base, conv_base, checks = validate_model_applicability(
            spec, baseline_inputs, context=context, approved_only=approved_only
        )
        const_vals = {k: q.value for k, q in spec.constants.items()}
        base_out = _eval_compiled(expr, {**const_vals, **norm_base})
        base_qty = QuantityValue(value=base_out, unit=spec.output.unit)
        norm_qty_map = {
            inp.symbol: QuantityValue(value=norm_base[inp.symbol], unit=inp.unit)
            for inp in spec.inputs
        }

        changed_qty = None
        delta_qty = None
        rel_change = None
        rel_status = "not_applicable"
        all_convs = list(conv_base)

        if changed_inputs is not None:
            norm_chg, conv_chg, checks_chg = validate_model_applicability(
                spec, changed_inputs, context=context, approved_only=approved_only
            )
            chg_out = _eval_compiled(expr, {**const_vals, **norm_chg})
            changed_qty = QuantityValue(value=chg_out, unit=spec.output.unit)
            delta_val = chg_out - base_out
            delta_qty = QuantityValue(value=delta_val, unit=spec.output.unit)
            if abs(base_out) < 1e-15:
                rel_change = None
                rel_status = "undefined_zero_baseline"
            else:
                rel_change = delta_val / base_out
                rel_status = "defined"
            all_convs.extend(conv_chg)
            checks.extend(checks_chg)

        return CalculationTrace(
            model_id=spec.model_id,
            model_version=spec.version,
            equation=spec.expression,
            status_code=ReasoningStatusCode.OK,
            original_inputs=baseline_inputs,
            normalized_inputs=norm_qty_map,
            unit_conversions=all_convs,
            baseline_output=base_qty,
            changed_output=changed_qty,
            absolute_delta=delta_qty,
            relative_change=rel_change,
            relative_change_status=rel_status,
            assumptions=spec.assumptions,
            checks=checks,
            evidence_ids=spec.evidence_ids,
            solver_method="allowlisted_ast_sympy_eval",
            residual=0.0,
        )
    except ReasoningError as exc:
        return CalculationTrace(
            model_id=spec.model_id,
            model_version=spec.version,
            equation=spec.expression,
            status_code=exc.code,
            original_inputs=baseline_inputs,
            assumptions=spec.assumptions,
            checks=[ApplicabilityCheck(name="solver_gate", status="failed", code=exc.code, detail=exc.message)],
            evidence_ids=spec.evidence_ids,
            solver_method="allowlisted_ast_sympy_eval",
            error_detail=exc.message,
        )


def solve_for_unknown(
    spec: MathematicalModelSpec,
    target_operator: str,
    target_value: QuantityValue,
    known_inputs: Dict[str, QuantityValue],
    unknown_param_id: str,
    unknown_bounds: Optional[ParameterBound] = None,
    context: Optional[Dict[str, Any]] = None,
    approved_only: bool = True,
) -> Dict[str, Any]:
    """
    Solve an approved algebraic model for one designated unknown symbol,
    handle inequality direction (including negative coefficients / non-monotonicity),
    filter by domain and engineering bounds, and verify via forward substitution.
    """
    unknown_spec = next(
        (i for i in spec.inputs if i.parameter_id == unknown_param_id or i.symbol == unknown_param_id),
        None,
    )
    if unknown_spec is None:
        return {
            "status_code": ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
            "detail": f"Parameter '{unknown_param_id}' is not an input of model '{spec.model_id}'.",
        }

    try:
        # 1. Normalize target quantity to model output unit
        target_norm, _ = convert_quantity(
            target_value.value,
            target_value.unit,
            spec.output.unit,
            quantity_kind=spec.output.quantity_kind,
        )
        # 2. Validate known inputs (skipping unknown symbol)
        norm_known, convs, checks = validate_model_applicability(
            spec,
            known_inputs,
            context=context,
            approved_only=approved_only,
            skip_symbols={unknown_spec.symbol},
        )
    except ReasoningError as exc:
        return {
            "status_code": exc.code,
            "detail": exc.message,
            "checks": [ApplicabilityCheck(name="backward_applicability", status="failed", code=exc.code, detail=exc.message)],
        }

    # 3. Compile expression and substitute knowns
    allowed_syms = {spec.output.symbol} | {i.symbol for i in spec.inputs} | set(spec.constants.keys())
    rhs_expr = validate_and_compile_expression(spec.rhs_expression, allowed_syms)
    sym_subs = {sp.Symbol(k, real=True): float(q.value) for k, q in spec.constants.items()}
    sym_subs.update({sp.Symbol(k, real=True): float(v) for k, v in norm_known.items()})
    rhs_1d = rhs_expr.subs(sym_subs)
    x_sym = sp.Symbol(unknown_spec.symbol, real=True)

    # Solve rhs_1d - target_norm = 0
    try:
        solutions = sp.solve(sp.Eq(rhs_1d, sp.Float(target_norm)), x_sym)
    except Exception as exc:
        return {
            "status_code": ReasoningStatusCode.UNSUPPORTED_MODEL,
            "detail": f"Symbolic solver could not invert model '{spec.model_id}' for '{unknown_spec.symbol}': {exc}",
        }

    real_roots: List[float] = []
    for s in solutions:
        s_eval = s.evalf()
        if s_eval.is_real:
            fval = float(s_eval)
            if math.isfinite(fval):
                real_roots.append(fval)

    if not real_roots:
        return {
            "status_code": ReasoningStatusCode.NO_FEASIBLE_SOLUTION,
            "detail": f"No real solution exists for '{unknown_spec.symbol}' at target {target_operator} {target_norm} {spec.output.unit}.",
        }

    # Normalize user bounds if provided
    b_min = unknown_spec.domain_min
    b_min_inc = unknown_spec.domain_min_inclusive
    b_max = unknown_spec.domain_max
    b_max_inc = unknown_spec.domain_max_inclusive
    if unknown_bounds is not None:
        if unknown_bounds.min is not None:
            ub_min, _ = convert_quantity(unknown_bounds.min, unknown_bounds.unit, unknown_spec.unit, unknown_spec.quantity_kind)
            if b_min is None or ub_min > b_min:
                b_min, b_min_inc = ub_min, unknown_bounds.min_inclusive
        if unknown_bounds.max is not None:
            ub_max, _ = convert_quantity(unknown_bounds.max, unknown_bounds.unit, unknown_spec.unit, unknown_spec.quantity_kind)
            if b_max is None or ub_max < b_max:
                b_max, b_max_inc = ub_max, unknown_bounds.max_inclusive

    # Filter roots by domain & bounds
    feasible_roots = [r for r in real_roots if _check_bound(r, b_min, b_min_inc, b_max, b_max_inc)]

    # Check monotonicity / derivative sign at boundary for inequalities
    deriv_expr = sp.diff(rhs_1d, x_sym)

    if len(real_roots) > 1 and target_operator == "=":
        if len(feasible_roots) > 1:
            return {
                "status_code": ReasoningStatusCode.AMBIGUOUS_SOLUTION,
                "roots": sorted(feasible_roots),
                "detail": f"Multiple feasible real roots found for '{unknown_spec.symbol}': {sorted(feasible_roots)}.",
            }
        if not feasible_roots:
            return {
                "status_code": ReasoningStatusCode.NO_FEASIBLE_SOLUTION,
                "roots": sorted(real_roots),
                "detail": f"Roots {sorted(real_roots)} fall outside permitted bounds [{b_min}, {b_max}] {unknown_spec.unit}.",
            }

    if len(real_roots) > 1 and target_operator in (">=", "<="):
        # Non-monotonic multi-root inequality check
        return {
            "status_code": ReasoningStatusCode.AMBIGUOUS_SOLUTION,
            "roots": sorted(real_roots),
            "detail": f"Multiple boundary roots {sorted(real_roots)} indicate non-monotonic behavior; return all roots rather than guessing a single interval.",
        }

    root = real_roots[0]
    deriv_at_root = float(deriv_expr.evalf(subs={x_sym: root}))
    if abs(deriv_at_root) < 1e-15:
        return {
            "status_code": ReasoningStatusCode.UNSUPPORTED_MODEL,
            "detail": "Zero derivative at boundary root; inequality direction cannot be determined locally.",
        }

    # Determine required inequality direction
    if target_operator == "=":
        req_op = "="
    elif target_operator == ">=":
        req_op = ">=" if deriv_at_root > 0 else "<="
    else:  # "<="
        req_op = "<=" if deriv_at_root > 0 else ">="

    # Check feasibility against bounds [b_min, b_max]
    if req_op == ">=" and b_max is not None and (root > b_max or (not b_max_inc and root >= b_max)):
        return {
            "status_code": ReasoningStatusCode.NO_FEASIBLE_SOLUTION,
            "roots": [root],
            "detail": f"Required {unknown_spec.symbol} >= {root:.6g} {unknown_spec.unit} exceeds upper bound {b_max} {unknown_spec.unit}.",
        }
    if req_op == "<=" and b_min is not None and (root < b_min or (not b_min_inc and root <= b_min)):
        return {
            "status_code": ReasoningStatusCode.NO_FEASIBLE_SOLUTION,
            "roots": [root],
            "detail": f"Required {unknown_spec.symbol} <= {root:.6g} {unknown_spec.unit} violates lower bound {b_min} {unknown_spec.unit}.",
        }
    if req_op == "=" and not feasible_roots:
        return {
            "status_code": ReasoningStatusCode.NO_FEASIBLE_SOLUTION,
            "roots": [root],
            "detail": f"Required {unknown_spec.symbol} = {root:.6g} {unknown_spec.unit} is outside bounds [{b_min}, {b_max}].",
        }

    # Forward substitution verification at boundary root
    verify_inputs = dict(known_inputs)
    verify_inputs[unknown_spec.symbol] = QuantityValue(value=root, unit=unknown_spec.unit)
    fwd_trace = evaluate_model_spec(spec, verify_inputs, context=context, approved_only=approved_only)
    if fwd_trace.status_code != ReasoningStatusCode.OK or fwd_trace.baseline_output is None:
        return {
            "status_code": fwd_trace.status_code,
            "detail": f"Forward verification failed at boundary {root}: {fwd_trace.error_detail}",
        }

    residual = abs(fwd_trace.baseline_output.value - target_norm)
    interval_str = f"{unknown_spec.symbol} {req_op} {root:.6g} {unknown_spec.unit}"
    if req_op == ">=" and b_max is not None:
        interval_str = f"[{root:.6g}, {b_max:.6g}] {unknown_spec.unit}"
    elif req_op == "<=" and b_min is not None:
        interval_str = f"[{b_min:.6g}, {root:.6g}] {unknown_spec.unit}"

    return {
        "status_code": ReasoningStatusCode.OK,
        "unknown_symbol": unknown_spec.symbol,
        "unknown_parameter_id": unknown_spec.parameter_id,
        "required_operator": req_op,
        "required_value": QuantityValue(value=root, unit=unknown_spec.unit),
        "feasible_interval": interval_str,
        "roots": [root],
        "forward_verified": True,
        "forward_verification_output": fwd_trace.baseline_output,
        "residual": residual,
        "checks": checks,
        "convs": convs,
    }

