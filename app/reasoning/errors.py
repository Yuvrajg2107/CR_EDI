"""Standardized reasoning status codes and typed exceptions (WP3 / WP7)."""

from enum import Enum


class ReasoningStatusCode(str, Enum):
    OK = "OK"
    MISSING_INPUT = "MISSING_INPUT"
    UNKNOWN_ASSUMPTION = "UNKNOWN_ASSUMPTION"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    INVALID_DOMAIN = "INVALID_DOMAIN"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    UNAPPROVED_MODEL = "UNAPPROVED_MODEL"
    UNSUPPORTED_MODEL = "UNSUPPORTED_MODEL"
    AMBIGUOUS_SOLUTION = "AMBIGUOUS_SOLUTION"
    NO_FEASIBLE_SOLUTION = "NO_FEASIBLE_SOLUTION"
    TIMEOUT = "TIMEOUT"
    UNRESOLVED_DEPENDENCY = "UNRESOLVED_DEPENDENCY"


class EpistemicStatus(str, Enum):
    SUPPORTED_CONDITIONAL = "supported_conditional"
    QUALITATIVE_SUPPORTED = "qualitative_supported"
    PARTIALLY_UNRESOLVED = "partially_unresolved"
    UNRESOLVED = "unresolved"
    INFEASIBLE = "infeasible"


class ReasoningError(Exception):
    """Typed domain exception carrying a standardized ReasoningStatusCode."""

    def __init__(self, code: ReasoningStatusCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

