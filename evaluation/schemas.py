"""Pydantic v2 schemas and deterministic validators for the evaluation framework."""

from __future__ import annotations

import copy
import logging
from collections import defaultdict
from typing import Any, Iterable, Literal, Optional, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger(__name__)

# Valid knowledge-graph / pipeline layers (T04)
ALLOWED_LAYERS: frozenset[str] = frozenset(
    {
        "raw",
        "extracted",
        "canonical",
        "reviewed",
        "approved",
        "deprecated",
        "synthetic",
        "layer0",
        "layer1",
        "layer2",
        "layer3",
    }
)

# Valid review states for claims/edges/evidence (T04)
ALLOWED_REVIEW_STATES: frozenset[str] = frozenset(
    {
        "unreviewed",
        "pending_review",
        "passage_verified",
        "claim_supported",
        "approved",
        "expert_approved",
        "rejected",
        "needs_revision",
        "conflicting",
        "deprecated",
    }
)

# Reference fields that must NEVER leak into method inputs (T37)
REFERENCE_FIELDS: frozenset[str] = frozenset(
    {
        "relevant_ids",
        "nonrelevant_ids",
        "unjudged_ids",
        "reference_paths",
        "step_judgments",
        "expected_quantitative",
        "expected_status",
        "exhaustive_negative",
    }
)

_APPROVED_STATES: frozenset[str] = frozenset({"approved", "expert_approved"})
_PASSAGE_ONLY_STATUSES: frozenset[str] = frozenset(
    {"unreviewed", "passage_verified", "passage_only"}
)


class EvaluationSchemaError(ValueError):
    """Raised when an evaluation schema or integrity constraint fails."""


class DuplicateIDError(EvaluationSchemaError):
    """Raised when duplicate identifiers are detected in a collection."""


# ---------------------------------------------------------------------------
# Core Pydantic v2 Models
# ---------------------------------------------------------------------------


class SourceRecord(BaseModel):
    """Bibliographic / provenance record for an external knowledge source."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    source_id: str = Field(..., min_length=1)
    source_type: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    authors: list[str] = Field(default_factory=list)
    publication_date: Optional[str] = None
    doi: Optional[str] = None
    patent_family_id: Optional[str] = None
    url: Optional[str] = None
    accessed_at: Optional[str] = None
    access_level: str = "public"
    license_or_usage_note: Optional[str] = None
    content_sha256: Optional[str] = None
    local_document_ref: Optional[str] = None
    status: str = "active"


class EvidenceRecord(BaseModel):
    """Evidence snippet linking a claim or edge to a SourceRecord."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    evidence_id: str = Field(..., min_length=1)
    source_id: str = Field(..., min_length=1)
    locator: Optional[str] = None
    excerpt: Optional[str] = None
    paraphrase: Optional[str] = None
    rationale: Optional[str] = None
    units: Optional[str] = None
    conditions: dict[str, Any] = Field(default_factory=dict)
    validation_status: str = "unreviewed"


class ReviewRecord(BaseModel):
    """Human or structured review decision for a claim or causal edge."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    review_id: str = Field(..., min_length=1)
    claim_id: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    review_dimensions: dict[str, Any] = Field(default_factory=dict)
    decision: str = Field(..., min_length=1)
    reason: Optional[str] = None
    reviewer_id: str = Field(..., min_length=1)
    reviewed_at: Optional[str] = None
    fixture_only: bool = False


class ScenarioRecord(BaseModel):
    """Evaluation scenario specification for forward or backward reasoning."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    scenario_id: str = Field(..., min_length=1)
    scenario_version: str = "1.0"
    direction: Literal["forward", "backward"]
    task_family: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    start_entity_id: str = Field(..., min_length=1)
    start_entity_name: Optional[str] = None
    start_parameter_id: Optional[str] = None
    change: Optional[dict[str, Any] | float | int | str] = None
    baseline: Optional[dict[str, Any] | float | int | str] = None
    target: Optional[dict[str, Any] | float | int | str] = None
    adjustable_parameters: list[str] = Field(default_factory=list)
    fixed_values: dict[str, Any] = Field(default_factory=dict)
    bounds: dict[str, Any] = Field(default_factory=dict)
    context: dict[str, Any] = Field(default_factory=dict)
    max_hops: int = Field(default=4, ge=1)
    max_paths: int = Field(default=10, ge=1)
    query_text: Optional[str] = None
    fixture_only: bool = False


class ReferenceJudgment(BaseModel):
    """Ground-truth reference judgments for a single scenario."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    scenario_id: str = Field(..., min_length=1)
    ranking_unit: str = "entity"
    relevant_ids: list[str] = Field(default_factory=list)
    nonrelevant_ids: list[str] = Field(default_factory=list)
    unjudged_ids: list[str] = Field(default_factory=list)
    reference_paths: list[Any] = Field(default_factory=list)
    step_judgments: dict[str, Any] | list[dict[str, Any]] = Field(default_factory=dict)
    expected_quantitative: Optional[dict[str, Any] | list[dict[str, Any]]] = None
    expected_status: Optional[str] = None
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: Optional[str] = None
    exhaustive_negative: bool = False
    fixture_only: bool = False


class NormalizedCandidate(BaseModel):
    """Normalized ranked candidate returned by an evaluated method."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    candidate_id: str = Field(..., min_length=1)
    rank: Optional[int] = Field(default=None, ge=1)
    score: Optional[float] = None
    label: Optional[str] = None
    entity_type: Optional[str] = None
    predicted_value: Optional[float] = None
    predicted_unit: Optional[str] = None
    predicted_interval: Optional[tuple[float, float] | list[float]] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("predicted_interval")
    @classmethod
    def _validate_interval(
        cls, value: Optional[tuple[float, float] | list[float]]
    ) -> Optional[tuple[float, float] | list[float]]:
        if value is not None and len(value) != 2:
            raise ValueError("predicted_interval must contain exactly 2 numbers [low, high]")
        return value


class NormalizedPath(BaseModel):
    """Normalized causal or reasoning path returned by an evaluated method."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    path_id: Optional[str] = None
    steps: list[dict[str, Any]] = Field(default_factory=list)
    node_ids: list[str] = Field(default_factory=list)
    edge_ids: list[str] = Field(default_factory=list)
    score: Optional[float] = None
    context_compatible: Optional[bool] = None
    coherent: Optional[bool] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class NormalizedResult(BaseModel):
    """Normalized method output for a single scenario run."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    schema_version: str = "1.0"
    run_id: str = Field(..., min_length=1)
    method_id: str = Field(..., min_length=1)
    scenario_id: str = Field(..., min_length=1)
    graph_snapshot_id: Optional[str] = None
    direction: Literal["forward", "backward"]
    ranking_unit: str = "entity"
    status: str = Field(..., min_length=1)
    ranked_candidates: list[NormalizedCandidate] = Field(default_factory=list)
    paths: list[NormalizedPath] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    search_truncated: bool = False
    runtime_ms: Optional[float] = Field(default=None, ge=0.0)
    raw_duplicate_count: int = Field(default=0, ge=0)
    fixture_only: bool = False


class RunManifest(BaseModel):
    """Metadata manifest describing an evaluation run."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    run_id: str = Field(..., min_length=1)
    schema_version: str = "1.0"
    created_at: str = Field(..., min_length=1)
    method_ids: list[str] = Field(default_factory=list)
    scenario_ids: list[str] = Field(default_factory=list)
    graph_snapshot_id: Optional[str] = None
    protocol_version: str = "1.0"
    git_commit: Optional[str] = None
    config: dict[str, Any] = Field(default_factory=dict)
    fixture_only: bool = False
    notes: Optional[str] = None


class ExpertReviewRecord(BaseModel):
    """Expert domain review record for scenarios, claims, or outputs."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    expert_review_id: str = Field(..., min_length=1)
    scenario_id: Optional[str] = None
    claim_id: Optional[str] = None
    target_id: str = Field(..., min_length=1)
    target_type: str = "claim"
    reviewer_id: str = Field(..., min_length=1)
    reviewed_at: Optional[str] = None
    decision: str = Field(..., min_length=1)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    comments: Optional[str] = None
    evidence_ids: list[str] = Field(default_factory=list)
    fixture_only: bool = False


class FailureRecord(BaseModel):
    """Structured failure record captured during an evaluation run."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    failure_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    method_id: str = Field(..., min_length=1)
    scenario_id: str = Field(..., min_length=1)
    error_type: str = Field(..., min_length=1)
    error_message: str = Field(..., min_length=1)
    stage: Optional[str] = None
    recoverable: bool = False
    traceback_excerpt: Optional[str] = None
    occurred_at: Optional[str] = None
    fixture_only: bool = False


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def _get_attr(item: Any, field: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(field, default)
    return getattr(item, field, default)


# ---------------------------------------------------------------------------
# Deterministic Validators (T01-T10, T17, T37, T38, T43)
# ---------------------------------------------------------------------------


def validate_unique_ids(
    items: Iterable[Any],
    id_field: str,
    *,
    raise_on_error: bool = True,
) -> list[str]:
    """Validate that `id_field` values across `items` are non-empty and unique (T02).

    Args:
        items: Iterable of dicts or Pydantic models.
        id_field: Attribute/key name containing the identifier.
        raise_on_error: If True, raises DuplicateIDError/EvaluationSchemaError on failure.

    Returns:
        List of explicit error strings (empty if valid).
    """
    seen: dict[str, int] = {}
    errors: list[str] = []

    for idx, item in enumerate(items):
        val = _get_attr(item, id_field)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"Item at index {idx} is missing required identifier '{id_field}'.")
            continue
        key = str(val)
        if key in seen:
            errors.append(
                f"Duplicate {id_field} '{key}' at index {idx} (first seen at index {seen[key]})."
            )
        else:
            seen[key] = idx

    if errors and raise_on_error:
        raise DuplicateIDError("; ".join(errors))
    return errors


def validate_layer(layer: str) -> str:
    """Validate that a KG/evaluation layer name is recognized (T04)."""
    if not isinstance(layer, str) or not layer.strip():
        raise EvaluationSchemaError("Layer must be a non-empty string.")
    normalized = layer.strip().lower()
    if normalized not in ALLOWED_LAYERS:
        raise EvaluationSchemaError(
            f"Invalid layer '{layer}'. Allowed layers: {sorted(ALLOWED_LAYERS)}."
        )
    return normalized


def validate_review_state(state: str) -> str:
    """Validate that a review state is a recognized lifecycle value (T04)."""
    if not isinstance(state, str) or not state.strip():
        raise EvaluationSchemaError("Review state must be a non-empty string.")
    normalized = state.strip().lower()
    if normalized not in ALLOWED_REVIEW_STATES:
        raise EvaluationSchemaError(
            f"Invalid review_state '{state}'. Allowed states: {sorted(ALLOWED_REVIEW_STATES)}."
        )
    return normalized


def validate_source_dedup(
    sources: Sequence[SourceRecord | dict[str, Any]],
) -> dict[str, Any]:
    """Detect duplicate content_sha256 hashes (T05) and group patent_family_id (T06).

    Returns:
        Dictionary with:
        - duplicate_sha256: mapping of sha256 -> list of duplicate source_ids
        - patent_family_groups: mapping of patent_family_id -> list of source_ids
        - multi_member_patent_families: subset of patent_family_groups with >1 source
        - errors: list of explicit error messages for duplicate content_sha256
    """
    sha_to_ids: dict[str, list[str]] = defaultdict(list)
    family_to_ids: dict[str, list[str]] = defaultdict(list)

    for src in sources:
        source_id = str(_get_attr(src, "source_id", ""))
        sha = _get_attr(src, "content_sha256")
        if sha:
            sha_to_ids[str(sha).strip().lower()].append(source_id)
        family_id = _get_attr(src, "patent_family_id")
        if family_id:
            family_to_ids[str(family_id).strip()].append(source_id)

    duplicate_sha256 = {
        sha: ids for sha, ids in sha_to_ids.items() if len(ids) > 1
    }
    multi_member_families = {
        fam: ids for fam, ids in family_to_ids.items() if len(ids) > 1
    }
    errors = [
        f"Duplicate content_sha256 '{sha}' shared by sources {ids}."
        for sha, ids in sorted(duplicate_sha256.items())
    ]

    return {
        "duplicate_sha256": duplicate_sha256,
        "patent_family_groups": dict(family_to_ids),
        "multi_member_patent_families": multi_member_families,
        "errors": errors,
    }


def validate_evidence_links(
    claims: Sequence[dict[str, Any] | Any],
    evidence_map: dict[str, EvidenceRecord | dict[str, Any]],
    sources_map: dict[str, SourceRecord | dict[str, Any]],
    *,
    reviews: Optional[Sequence[ReviewRecord | ExpertReviewRecord | dict[str, Any]]] = None,
    approved_export: bool = False,
    raise_on_error: bool = False,
) -> dict[str, Any]:
    """Validate referential integrity and approval governance for claims/edges (T03, T07-T10).

    Checks:
    - T03: Missing evidence_id in evidence_map or missing source_id in sources_map.
    - T07: Blocks approving a causal edge solely on passage_verified / unreviewed evidence.
    - T08: Marks conflicting evidence without an explicit resolution.
    - T09: Rejects 'expert_approved' claims/edges lacking an actual approving review record.
    - T10: Rejects unapproved edges when `approved_export=True`.
    """
    errors: list[str] = []
    warnings: list[str] = []
    unresolved_conflicts: list[str] = []

    # Index reviews by claim_id / target_id
    reviews_by_claim: dict[str, list[Any]] = defaultdict(list)
    if reviews:
        for rev in reviews:
            cid = _get_attr(rev, "claim_id") or _get_attr(rev, "target_id")
            if cid:
                reviews_by_claim[str(cid)].append(rev)

    # Validate evidence -> source links (T03)
    for ev_id, ev in evidence_map.items():
        src_id = _get_attr(ev, "source_id")
        if not src_id or str(src_id) not in sources_map:
            errors.append(
                f"Evidence '{ev_id}' references missing source_id '{src_id}'."
            )

    for idx, claim in enumerate(claims):
        claim_id = str(
            _get_attr(claim, "claim_id")
            or _get_attr(claim, "edge_id")
            or _get_attr(claim, "id")
            or f"claim_{idx}"
        )
        review_state = str(
            _get_attr(claim, "review_state")
            or _get_attr(claim, "status")
            or _get_attr(claim, "decision")
            or "unreviewed"
        ).strip().lower()
        is_causal = bool(
            _get_attr(claim, "is_causal", False)
            or _get_attr(claim, "edge_type") in {"causal", "causal_edge", "influences", "causes"}
            or _get_attr(claim, "relation_type") in {"causal", "causal_edge", "influences", "causes"}
            or "edge_id" in (claim if isinstance(claim, dict) else {})
        )

        ev_ids: list[str] = list(_get_attr(claim, "evidence_ids") or [])
        single_ev = _get_attr(claim, "evidence_id")
        if single_ev and single_ev not in ev_ids:
            ev_ids.append(str(single_ev))

        if not ev_ids:
            errors.append(f"Claim '{claim_id}' has no linked evidence_ids.")

        linked_statuses: list[str] = []
        for ev_id in ev_ids:
            ev = evidence_map.get(str(ev_id))
            if ev is None:
                errors.append(
                    f"Claim '{claim_id}' references missing evidence_id '{ev_id}'."
                )
                continue
            src_id = _get_attr(ev, "source_id")
            if not src_id or str(src_id) not in sources_map:
                errors.append(
                    f"Claim '{claim_id}' -> evidence '{ev_id}' references missing source_id '{src_id}'."
                )
            ev_status = str(_get_attr(ev, "validation_status", "unreviewed")).strip().lower()
            linked_statuses.append(ev_status)

        # T07: Block approving causal edge solely on passage status
        if is_causal and review_state in _APPROVED_STATES:
            if linked_statuses and all(st in _PASSAGE_ONLY_STATUSES for st in linked_statuses):
                errors.append(
                    f"Causal edge '{claim_id}' cannot be '{review_state}' solely on "
                    f"passage-level evidence statuses {linked_statuses}."
                )

        # T08: Mark conflicting evidence without resolution
        has_conflict = (
            "conflicting" in linked_statuses
            or review_state == "conflicting"
            or bool(_get_attr(claim, "has_conflict", False))
        )
        resolution = _get_attr(claim, "conflict_resolution") or _get_attr(claim, "resolution")
        if has_conflict and not resolution and review_state not in {"resolved", "rejected"}:
            unresolved_conflicts.append(claim_id)
            warnings.append(
                f"Claim '{claim_id}' has conflicting evidence without resolution."
            )

        # T09: Reject expert_approved without actual approving review record
        if review_state == "expert_approved":
            claim_reviews = reviews_by_claim.get(claim_id, [])
            has_approving_review = any(
                str(_get_attr(r, "decision", "")).strip().lower() in _APPROVED_STATES
                for r in claim_reviews
            )
            if not has_approving_review:
                errors.append(
                    f"Claim '{claim_id}' is marked 'expert_approved' without an actual approving review record."
                )

        # T10: Reject unapproved edges in approved export
        if approved_export and review_state not in _APPROVED_STATES:
            errors.append(
                f"Unapproved claim/edge '{claim_id}' (state='{review_state}') is not allowed in an approved export."
            )

    if errors and raise_on_error:
        raise EvaluationSchemaError("; ".join(errors))

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "unresolved_conflicts": unresolved_conflicts,
    }


def validate_no_fixture_leakage(
    items: Iterable[Any],
    *,
    allow_fixtures: bool = False,
    raise_on_error: bool = True,
) -> list[str]:
    """Reject records with fixture_only=True when running non-fixture evaluation (T38)."""
    if allow_fixtures:
        return []
    errors: list[str] = []
    for idx, item in enumerate(items):
        if bool(_get_attr(item, "fixture_only", False)):
            ident = (
                _get_attr(item, "scenario_id")
                or _get_attr(item, "run_id")
                or _get_attr(item, "review_id")
                or f"index_{idx}"
            )
            errors.append(f"Fixture-only record '{ident}' leaked into non-fixture evaluation.")
    if errors and raise_on_error:
        raise EvaluationSchemaError("; ".join(errors))
    return errors


def validate_schema_version(
    record: Any,
    expected_major: str = "1",
) -> str:
    """Validate that schema_version is present and matches expected major version (T43)."""
    version = _get_attr(record, "schema_version")
    if not version or not isinstance(version, str):
        raise EvaluationSchemaError("Missing or non-string schema_version.")
    major = version.split(".")[0]
    if major != expected_major:
        raise EvaluationSchemaError(
            f"Incompatible schema_version '{version}'; expected major version '{expected_major}'."
        )
    return version


def strip_reference_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Remove ground-truth reference fields from a method input payload (T37).

    Logs a warning if any reference fields were present and removed.
    Does not mutate the caller's dictionary.
    """
    removed: list[str] = []

    def _clean(obj: Any, prefix: str = "") -> Any:
        if isinstance(obj, dict):
            cleaned: dict[str, Any] = {}
            for k, v in obj.items():
                if k in REFERENCE_FIELDS:
                    removed.append(f"{prefix}{k}")
                else:
                    cleaned[k] = _clean(v, prefix=f"{prefix}{k}.")
            return cleaned
        if isinstance(obj, list):
            return [_clean(elem, prefix=f"{prefix}[]") for elem in obj]
        return copy.deepcopy(obj)

    result = _clean(payload)
    if removed:
        logger.warning(
            "Stripped reference fields from method payload to prevent leakage: %s",
            sorted(set(removed)),
        )
    return result
