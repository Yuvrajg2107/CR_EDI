"""Pint-based Unit & Dimensional Consistency Engine (WP3)."""

import math
from typing import Dict, Tuple
import pint
from app.reasoning.errors import ReasoningError, ReasoningStatusCode

ureg = pint.UnitRegistry()

# Normalize common engineering unit notations to Pint-compatible expressions
_UNIT_ALIASES: Dict[str, str] = {
    "": "dimensionless",
    "unitless": "dimensionless",
    "C": "degC",
    "°C": "degC",
    "deg C": "degC",
    "Ohm": "ohm",
    "kOhm": "kiloohm",
    "MOhm": "megaohm",
    "uF": "microfarad",
    "uA": "microampere",
    "uH": "microhenry",
    "um": "micrometer",
    "W/mK": "W/(m*K)",
    "W/m*K": "W/(m*K)",
    "g/cm^3": "g/cm**3",
    "kg/m^3": "kg/m**3",
    "m^2": "m**2",
    "cm^2": "cm**2",
    "mm^2": "mm**2",
    "mol^-1": "1/mol",
}


def normalize_unit_string(unit_str: str) -> str:
    raw = (unit_str or "dimensionless").strip()
    if raw in _UNIT_ALIASES:
        return _UNIT_ALIASES[raw]
    # Replace caret exponent with Python ** for Pint parsing
    return raw.replace("^", "**").replace("°C", "degC").replace("Ohm", "ohm")


def parse_unit(unit_str: str) -> pint.Unit:
    norm = normalize_unit_string(unit_str)
    try:
        return ureg.Unit(norm)
    except Exception as exc:
        raise ReasoningError(
            ReasoningStatusCode.UNIT_MISMATCH,
            f"Invalid or unrecognized physical unit '{unit_str}': {exc}",
        ) from exc


def is_temperature_unit(unit: pint.Unit) -> bool:
    return unit.dimensionality == ureg.kelvin.dimensionality


def convert_quantity(
    value: float,
    from_unit: str,
    to_unit: str,
    quantity_kind: str = "scalar",
) -> Tuple[float, str]:
    """
    Convert `value` from `from_unit` to `to_unit`.
    Handles temperature differences (`quantity_kind == 'temperature_difference'`)
    distinctly from absolute temperatures (offset units).
    """
    if not math.isfinite(value):
        raise ReasoningError(
            ReasoningStatusCode.INVALID_DOMAIN,
            f"Non-finite numeric value: {value}",
        )

    u_from_str = normalize_unit_string(from_unit)
    u_to_str = normalize_unit_string(to_unit)

    u_from = parse_unit(u_from_str)
    u_to = parse_unit(u_to_str)

    if u_from.dimensionality != u_to.dimensionality:
        raise ReasoningError(
            ReasoningStatusCode.UNIT_MISMATCH,
            f"Incompatible unit dimensions: '{from_unit}' ({u_from.dimensionality}) vs '{to_unit}' ({u_to.dimensionality}).",
        )

    # Temperature difference: 20 degC difference == 20 K difference (no +273.15 offset!)
    if quantity_kind == "temperature_difference" and is_temperature_unit(u_from):
        diff_from = ureg.Unit("delta_degC") if u_from_str in ("degC", "celsius") else u_from
        diff_to = ureg.Unit("delta_degC") if u_to_str in ("degC", "celsius") else u_to
        q = ureg.Quantity(value, diff_from).to(diff_to)
        mag = float(q.magnitude)
        trace = f"{value} {from_unit} (delta) -> {mag:.6g} {to_unit} (delta)"
        return mag, trace

    try:
        q = ureg.Quantity(value, u_from).to(u_to)
        mag = float(q.magnitude)
    except Exception as exc:
        raise ReasoningError(
            ReasoningStatusCode.UNIT_MISMATCH,
            f"Unit conversion failed from '{from_unit}' to '{to_unit}': {exc}",
        ) from exc

    trace = f"{value} {from_unit} -> {mag:.6g} {to_unit}"
    return mag, trace


def check_dimensional_consistency(unit_a: str, unit_b: str) -> bool:
    u_a = parse_unit(unit_a)
    u_b = parse_unit(unit_b)
    if u_a.dimensionality != u_b.dimensionality:
        raise ReasoningError(
            ReasoningStatusCode.UNIT_MISMATCH,
            f"Dimensional mismatch: '{unit_a}' ({u_a.dimensionality}) != '{unit_b}' ({u_b.dimensionality}).",
        )
    return True

