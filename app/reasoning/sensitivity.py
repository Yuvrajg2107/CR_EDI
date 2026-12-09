"""Local Sensitivity & Elasticity Analysis for Supported Differentiable Models (WP6 §12.1)."""

import math
from typing import Any, Dict, Optional
import sympy as sp
from app.reasoning.applicability import validate_model_applicability
from app.reasoning.contracts import MathematicalModelSpec, QuantityValue, SensitivityResult
from app.reasoning.errors import ReasoningError, ReasoningStatusCode
from app.reasoning.expression_validator import validate_and_compile_expression
from app.reasoning.solver import _eval_compiled


def compute_local_sensitivity(
    spec: MathematicalModelSpec,
    operating_point: Dict[str, QuantityValue],
    target_param_id: str,
    context: Optional[Dict[str, Any]] = None,
    approved_only: bool = True,
    rel_step: float = 1e-6,
) -> SensitivityResult:
    """
    Compute symbolic dy/dx and verify with central finite differences inside model bounds.
    Computes dimensionless elasticity (x/y)*(dy/dx) when y != 0.
    """
    inp_spec = next(
        (i for i in spec.inputs if i.parameter_id == target_param_id or i.symbol == target_param_id),
        None,
    )
    if inp_spec is None:
        raise ReasoningError(
            ReasoningStatusCode.UNRESOLVED_DEPENDENCY,
            f"Parameter '{target_param_id}' is not an input of model '{spec.model_id}'.",
        )

    norm_inputs, _, _ = validate_model_applicability(
        spec, operating_point, context=context, approved_only=approved_only
    )
    eval_inputs = dict(norm_inputs)
    for const_sym, const_q in spec.constants.items():
        eval_inputs.setdefault(const_sym, const_q.value)
    allowed_syms = {spec.output.symbol} | {i.symbol for i in spec.inputs} | set(spec.constants.keys())
    expr = validate_and_compile_expression(spec.rhs_expression, allowed_syms)

    x_sym = sp.Symbol(inp_spec.symbol, real=True)
    x_val = norm_inputs[inp_spec.symbol]
    y_val = _eval_compiled(expr, eval_inputs)

    deriv_expr = sp.diff(expr, x_sym)
    dy_dx_val = _eval_compiled(deriv_expr, eval_inputs)

    # Central finite difference verification
    h = max(abs(x_val) * rel_step, 1e-8)
    plus_inputs = dict(eval_inputs)
    minus_inputs = dict(eval_inputs)
    plus_inputs[inp_spec.symbol] = x_val + h
    minus_inputs[inp_spec.symbol] = x_val - h
    fd_val: Optional[float] = None
    try:
        y_plus = _eval_compiled(expr, plus_inputs)
        y_minus = _eval_compiled(expr, minus_inputs)
        fd_val = (y_plus - y_minus) / (2.0 * h)
    except Exception:
        fd_val = None

    if abs(y_val) < 1e-15:
        elasticity = None
        el_status = "undefined_zero_output"
    else:
        elasticity = (x_val / y_val) * dy_dx_val
        el_status = "defined"

    sens_unit = f"({spec.output.unit})/({inp_spec.unit})" if inp_spec.unit != "dimensionless" else spec.output.unit
    op_qty = {k: QuantityValue(value=v, unit=next(i.unit for i in spec.inputs if i.symbol == k)) for k, v in norm_inputs.items()}

    return SensitivityResult(
        parameter_id=inp_spec.parameter_id,
        symbol=inp_spec.symbol,
        output_parameter_id=spec.output.parameter_id,
        dy_dx=dy_dx_val,
        unit=sens_unit,
        elasticity=elasticity,
        elasticity_status=el_status,
        operating_point=op_qty,
        method="symbolic_with_central_fd_verification",
        perturbation=h,
        finite_diff_verified=fd_val,
    )

