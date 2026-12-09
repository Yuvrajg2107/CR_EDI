"""Quantitative evaluation metrics: unit checking, error, tolerance, intervals, and status (T26-T31)."""

from __future__ import annotations

import math
from typing import Any, Optional, Sequence

from app.reasoning.errors import ReasoningError
from app.reasoning.units import convert_quantity


def _convert_to_unit(
    value: float,
    from_unit: Optional[str],
    to_unit: Optional[str],
    quantity_kind: str = "scalar",
) -> tuple[Optional[float], bool, Optional[str]]:
    """Convert `value` from `from_unit` to `to_unit` using Pint-backed units."""
    if not math.isfinite(value):
        return None, False, "non_finite_value"

    if not from_unit or not to_unit:
        if from_unit and to_unit and from_unit != to_unit:
            return None, False, "missing_unit"
        # If one or both units are omitted, compare raw magnitudes when compatible
        if (from_unit is None) != (to_unit is None):
            # Missing unit on one side when the other specifies a unit
            return None, False, "missing_unit"
        return float(value), True, None

    if str(from_unit).strip() == str(to_unit).strip():
        return float(value), True, None

    try:
        converted, _ = convert_quantity(
            float(value),
            str(from_unit),
            str(to_unit),
            quantity_kind=quantity_kind,
        )
        return converted, True, None
    except ReasoningError as exc:
        return None, False, str(exc)


def _within_tolerance(
    abs_err: float,
    ref_val: float,
    abs_tol: float,
    rel_tol: float,
) -> bool:
    threshold = max(abs_tol, rel_tol * abs(ref_val))
    return abs_err <= threshold


def _evaluate_single_target(
    pred: dict[str, Any],
    ref: dict[str, Any],
    abs_tol: float,
    rel_tol: float,
) -> dict[str, Any]:
    """Evaluate a single predicted quantitative target against a reference target."""
    target_id = (
        ref.get("parameter_id")
        or ref.get("target_id")
        or pred.get("parameter_id")
        or pred.get("target_id")
        or "target"
    )
    quantity_kind = str(ref.get("quantity_kind") or pred.get("quantity_kind") or "scalar")

    pred_val = pred.get("value", pred.get("predicted_value"))
    pred_unit = pred.get("unit", pred.get("predicted_unit"))
    pred_interval = pred.get("interval", pred.get("predicted_interval"))

    ref_val = ref.get("value", ref.get("expected_value"))
    ref_unit = ref.get("unit", ref.get("expected_unit"))
    ref_interval = ref.get("interval", ref.get("expected_interval"))
    ref_roots = ref.get("roots")

    # Case 1: Backward root set check
    if ref_roots is not None:
        if pred_val is None or not isinstance(pred_val, (int, float)):
            return {
                "target_id": target_id,
                "calculated": False,
                "unit_compatible": False,
                "absolute_error": None,
                "relative_error": None,
                "within_tolerance": False,
                "interval_match": None,
                "error_reason": "missing_prediction_value",
            }
        converted_val, unit_ok, unit_err = _convert_to_unit(
            float(pred_val), pred_unit, ref_unit, quantity_kind=quantity_kind
        )
        if not unit_ok or converted_val is None:
            return {
                "target_id": target_id,
                "calculated": False,
                "unit_compatible": False,
                "absolute_error": None,
                "relative_error": None,
                "within_tolerance": False,
                "interval_match": None,
                "error_reason": unit_err or "unit_mismatch",
            }

        best_abs: Optional[float] = None
        best_ref: Optional[float] = None
        for root in ref_roots:
            r_val = float(root["value"] if isinstance(root, dict) else root)
            err = abs(converted_val - r_val)
            if best_abs is None or err < best_abs:
                best_abs = err
                best_ref = r_val

        assert best_abs is not None and best_ref is not None
        rel_err = (best_abs / abs(best_ref)) if best_ref != 0 else None
        tol_ok = _within_tolerance(best_abs, best_ref, abs_tol, rel_tol)
        return {
            "target_id": target_id,
            "calculated": True,
            "unit_compatible": True,
            "predicted_value_converted": converted_val,
            "reference_value": best_ref,
            "unit": ref_unit,
            "absolute_error": best_abs,
            "relative_error": rel_err,
            "within_tolerance": tol_ok,
            "interval_match": None,
            "error_reason": None,
        }

    # Case 2: Backward interval check
    if ref_interval is not None and len(ref_interval) == 2:
        r_low, r_high = float(ref_interval[0]), float(ref_interval[1])
        if r_low > r_high:
            r_low, r_high = r_high, r_low

        if pred_interval is not None and len(pred_interval) == 2:
            p_low_raw, p_high_raw = float(pred_interval[0]), float(pred_interval[1])
            p_low, ok1, err1 = _convert_to_unit(
                p_low_raw, pred_unit, ref_unit, quantity_kind=quantity_kind
            )
            p_high, ok2, err2 = _convert_to_unit(
                p_high_raw, pred_unit, ref_unit, quantity_kind=quantity_kind
            )
            if not ok1 or not ok2 or p_low is None or p_high is None:
                return {
                    "target_id": target_id,
                    "calculated": False,
                    "unit_compatible": False,
                    "absolute_error": None,
                    "relative_error": None,
                    "within_tolerance": False,
                    "interval_match": False,
                    "error_reason": err1 or err2 or "unit_mismatch",
                }
            if p_low > p_high:
                p_low, p_high = p_high, p_low
            tol_low = max(abs_tol, rel_tol * abs(r_low))
            tol_high = max(abs_tol, rel_tol * abs(r_high))
            overlaps = (p_high >= r_low - tol_low) and (p_low <= r_high + tol_high)
            contained = (p_low >= r_low - tol_low) and (p_high <= r_high + tol_high)
            return {
                "target_id": target_id,
                "calculated": True,
                "unit_compatible": True,
                "absolute_error": 0.0 if overlaps else min(abs(p_low - r_high), abs(p_high - r_low)),
                "relative_error": None,
                "within_tolerance": contained or overlaps,
                "interval_match": contained or overlaps,
                "error_reason": None,
            }

        if pred_val is None or not isinstance(pred_val, (int, float)):
            return {
                "target_id": target_id,
                "calculated": False,
                "unit_compatible": False,
                "absolute_error": None,
                "relative_error": None,
                "within_tolerance": False,
                "interval_match": False,
                "error_reason": "missing_prediction_value",
            }
        converted_val, unit_ok, unit_err = _convert_to_unit(
            float(pred_val), pred_unit, ref_unit, quantity_kind=quantity_kind
        )
        if not unit_ok or converted_val is None:
            return {
                "target_id": target_id,
                "calculated": False,
                "unit_compatible": False,
                "absolute_error": None,
                "relative_error": None,
                "within_tolerance": False,
                "interval_match": False,
                "error_reason": unit_err or "unit_mismatch",
            }
        tol_low = max(abs_tol, rel_tol * abs(r_low))
        tol_high = max(abs_tol, rel_tol * abs(r_high))
        in_interval = (r_low - tol_low) <= converted_val <= (r_high + tol_high)
        dist = 0.0 if in_interval else min(abs(converted_val - r_low), abs(converted_val - r_high))
        return {
            "target_id": target_id,
            "calculated": True,
            "unit_compatible": True,
            "predicted_value_converted": converted_val,
            "reference_interval": [r_low, r_high],
            "unit": ref_unit,
            "absolute_error": dist,
            "relative_error": None,
            "within_tolerance": in_interval,
            "interval_match": in_interval,
            "error_reason": None,
        }

    # Case 3: Standard scalar reference value
    if ref_val is None or not isinstance(ref_val, (int, float)) or not math.isfinite(float(ref_val)):
        return {
            "target_id": target_id,
            "calculated": False,
            "unit_compatible": False,
            "absolute_error": None,
            "relative_error": None,
            "within_tolerance": False,
            "interval_match": None,
            "error_reason": "missing_reference_value",
        }

    if pred_val is None or not isinstance(pred_val, (int, float)):
        return {
            "target_id": target_id,
            "calculated": False,
            "unit_compatible": False,
            "absolute_error": None,
            "relative_error": None,
            "within_tolerance": False,
            "interval_match": None,
            "error_reason": "missing_prediction_value",
        }

    converted_val, unit_ok, unit_err = _convert_to_unit(
        float(pred_val), pred_unit, ref_unit, quantity_kind=quantity_kind
    )
    if not unit_ok or converted_val is None:
        return {
            "target_id": target_id,
            "calculated": False,
            "unit_compatible": False,
            "absolute_error": None,
            "relative_error": None,
            "within_tolerance": False,
            "interval_match": None,
            "error_reason": unit_err or "unit_mismatch",
        }

    ref_float = float(ref_val)
    abs_err = abs(converted_val - ref_float)
    # T31: relative_error is None when reference == 0
    rel_err: Optional[float] = (abs_err / abs(ref_float)) if ref_float != 0.0 else None
    tol_ok = _within_tolerance(abs_err, ref_float, abs_tol, rel_tol)

    return {
        "target_id": target_id,
        "calculated": True,
        "unit_compatible": True,
        "predicted_value_converted": converted_val,
        "reference_value": ref_float,
        "unit": ref_unit,
        "absolute_error": abs_err,
        "relative_error": rel_err,
        "within_tolerance": tol_ok,
        "interval_match": None,
        "error_reason": None,
    }


def _normalize_target_pairs(
    predictions: dict[str, Any] | Sequence[dict[str, Any]],
    reference_values: dict[str, Any] | Sequence[dict[str, Any]],
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], Optional[str], Optional[str]]:
    """Pair prediction items with reference items and extract status fields."""
    pred_status: Optional[str] = None
    expected_status: Optional[str] = None

    if isinstance(predictions, dict) and isinstance(reference_values, dict):
        pred_status = predictions.get("status")
        expected_status = reference_values.get("expected_status") or reference_values.get("status")

        # Check if dict is a single target or a mapping of parameter_id -> target_dict
        single_keys = {"value", "predicted_value", "interval", "predicted_interval"}
        ref_single_keys = {"value", "expected_value", "interval", "expected_interval", "roots"}
        if any(k in reference_values for k in ref_single_keys) or any(
            k in predictions for k in single_keys
        ):
            return [(predictions, reference_values)], pred_status, expected_status

        pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for key, ref_item in reference_values.items():
            if key in {"status", "expected_status"}:
                continue
            ref_dict = dict(ref_item) if isinstance(ref_item, dict) else {"value": ref_item}
            ref_dict.setdefault("parameter_id", key)
            pred_raw = predictions.get(key, {})
            pred_dict = dict(pred_raw) if isinstance(pred_raw, dict) else {"value": pred_raw}
            pred_dict.setdefault("parameter_id", key)
            pairs.append((pred_dict, ref_dict))
        return pairs, pred_status, expected_status

    pred_list = list(predictions) if not isinstance(predictions, dict) else [predictions]
    ref_list = list(reference_values) if not isinstance(reference_values, dict) else [reference_values]

    pred_by_id: dict[str, dict[str, Any]] = {}
    for idx, p in enumerate(pred_list):
        if isinstance(p, dict):
            key = str(p.get("parameter_id") or p.get("target_id") or f"idx_{idx}")
            pred_by_id[key] = p

    pairs = []
    for idx, r in enumerate(ref_list):
        r_dict = dict(r) if isinstance(r, dict) else {"value": r}
        key = str(r_dict.get("parameter_id") or r_dict.get("target_id") or f"idx_{idx}")
        p_dict = pred_by_id.get(key, pred_list[idx] if idx < len(pred_list) and isinstance(pred_list[idx], dict) else {})
        pairs.append((p_dict, r_dict))

    return pairs, pred_status, expected_status


def evaluate_numeric(
    predictions: dict[str, Any] | Sequence[dict[str, Any]],
    reference_values: dict[str, Any] | Sequence[dict[str, Any]],
    protocol: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Evaluate quantitative predictions against reference values (T26-T31).

    Computes unit compatibility, absolute_error, relative_error (None if ref==0),
    tolerance satisfaction, backward interval/root checks, status_correct, and
    calculation_coverage.
    """
    proto = protocol or {}
    abs_tol = float(proto.get("abs_tol", 1e-6))
    rel_tol = float(proto.get("rel_tol", 0.05))

    pairs, pred_status, expected_status = _normalize_target_pairs(
        predictions, reference_values
    )

    target_results = [
        _evaluate_single_target(p, r, abs_tol=abs_tol, rel_tol=rel_tol)
        for p, r in pairs
    ]

    total_targets = len(target_results)
    calculated_count = sum(1 for t in target_results if t["calculated"])
    within_tol_count = sum(1 for t in target_results if t["within_tolerance"])

    abs_errors = [
        t["absolute_error"] for t in target_results if t["absolute_error"] is not None
    ]
    rel_errors = [
        t["relative_error"] for t in target_results if t["relative_error"] is not None
    ]

    mean_abs_err: Optional[float] = (
        sum(abs_errors) / len(abs_errors) if abs_errors else None
    )
    mean_rel_err: Optional[float] = (
        sum(rel_errors) / len(rel_errors) if rel_errors else None
    )
    calculation_coverage: Optional[float] = (
        calculated_count / total_targets if total_targets > 0 else None
    )
    within_tolerance_rate: Optional[float] = (
        within_tol_count / total_targets if total_targets > 0 else None
    )

    status_correct: Optional[bool] = None
    if expected_status is not None and pred_status is not None:
        status_correct = (
            str(pred_status).strip().lower() == str(expected_status).strip().lower()
        )

    return {
        "total_targets": total_targets,
        "calculated_count": calculated_count,
        "within_tolerance_count": within_tol_count,
        "unit_compatible": (
            all(t["unit_compatible"] for t in target_results)
            if total_targets > 0
            else None
        ),
        "calculation_coverage": calculation_coverage,
        "within_tolerance_rate": within_tolerance_rate,
        "within_tolerance": (
            within_tol_count == total_targets if total_targets > 0 else None
        ),
        "absolute_error": mean_abs_err,
        "relative_error": mean_rel_err,
        "status_correct": status_correct,
        "predicted_status": pred_status,
        "expected_status": expected_status,
        "abs_tol": abs_tol,
        "rel_tol": rel_tol,
        "target_results": target_results,
    }
