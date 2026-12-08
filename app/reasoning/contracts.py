"""Typed scientific data contracts for bidirectional engineering reasoning (WP1-WP7)."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field
from app.reasoning.errors import EpistemicStatus, ReasoningStatusCode


class QuantityValue(BaseModel):
    value: float
    unit: str = "dimensionless"


class ParameterBound(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    min_inclusive: bool = True
    max_inclusive: bool = True
    unit: str = "dimensionless"


class ParameterSpec(BaseModel):
    parameter_id: str
    entity_id: Optional[str] = None
    name: str
    quantity_kind: str = "scalar"
    canonical_unit: str = "dimensionless"
    value: Optional[float] = None
    bound: Optional[ParameterBound] = None
    conditions: Dict[str, Any] = Field(default_factory=dict)
    evidence_ids: List[str] = Field(default_factory=list)
    review_status: str = "APPROVED"


class ModelVariableSpec(BaseModel):
    symbol: str
    parameter_id: str
    unit: str = "dimensionless"
    quantity_kind: str = "scalar"
    description: str = ""
    domain_min: Optional[float] = None
    domain_min_inclusive: bool = True
    domain_max: Optional[float] = None
    domain_max_inclusive: bool = True
    validity_min: Optional[float] = None
    validity_min_inclusive: bool = True
    validity_max: Optional[float] = None
    validity_max_inclusive: bool = True


class MathematicalModelSpec(BaseModel):
    model_id: str
    version: str = "1.0"
    model_name: str
    expression: str
    lhs_symbol: str
    rhs_expression: str
    output: ModelVariableSpec
    inputs: List[ModelVariableSpec] = Field(default_factory=list)
    constants: Dict[str, QuantityValue] = Field(default_factory=dict)
    assumptions: List[str] = Field(default_factory=list)
    required_context: Dict[str, Any] = Field(default_factory=dict)
    boundary_conditions: List[str] = Field(default_factory=list)
    constraints: List[str] = Field(default_factory=list)
    evidence_ids: List[str] = Field(default_factory=list)
    review_status: str = "APPROVED"
    fixture_only: bool = False


class ApplicabilityCheck(BaseModel):
    name: str
    status: Literal["passed", "failed", "unknown"]
    code: ReasoningStatusCode = ReasoningStatusCode.OK
    detail: str = ""


class SensitivityResult(BaseModel):
    parameter_id: str
    symbol: str
    output_parameter_id: str
    dy_dx: float
    unit: str
    elasticity: Optional[float] = None
    elasticity_status: str = "defined"
    operating_point: Dict[str, QuantityValue] = Field(default_factory=dict)
    method: str = "symbolic"
    perturbation: Optional[float] = None
    finite_diff_verified: Optional[float] = None
    applicability_note: str = "Local derivative valid only at reported operating point within model bounds."


class CalculationTrace(BaseModel):
    model_id: str
    model_version: str
    equation: str
    status_code: ReasoningStatusCode
    original_inputs: Dict[str, QuantityValue] = Field(default_factory=dict)
    normalized_inputs: Dict[str, QuantityValue] = Field(default_factory=dict)
    unit_conversions: List[str] = Field(default_factory=list)
    baseline_output: Optional[QuantityValue] = None
    changed_output: Optional[QuantityValue] = None
    absolute_delta: Optional[QuantityValue] = None
    relative_change: Optional[float] = None
    relative_change_status: str = "defined"
    sensitivity: Optional[SensitivityResult] = None
    assumptions: List[str] = Field(default_factory=list)
    checks: List[ApplicabilityCheck] = Field(default_factory=list)
    evidence_ids: List[str] = Field(default_factory=list)
    solver_method: str = "symbolic_eval"
    residual: Optional[float] = None
    error_detail: Optional[str] = None


class ChangeRequest(BaseModel):
    kind: Literal["absolute_value", "delta", "relative_pct"] = "absolute_value"
    value: float
    unit: str = "dimensionless"


class ReasoningForwardRequest(BaseModel):
    schema_version: str = "1.0"
    scenario_id: str = "ad-hoc-forward"
    graph_snapshot_id: Optional[str] = None
    start_entity_id: Optional[str] = None
    start_entity_name: Optional[str] = None
    start_parameter_id: str
    change: ChangeRequest
    baseline: Dict[str, QuantityValue] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    target_scope: Optional[List[str]] = None
    approved_only: bool = True
    max_hops: int = Field(default=6, ge=1, le=12)
    max_paths: int = Field(default=10, ge=1, le=50)
    max_frontier: int = Field(default=200, ge=10, le=2000)
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)


class BackwardTargetSpec(BaseModel):
    entity_id: Optional[str] = None
    entity_name: Optional[str] = None
    parameter_id: str
    operator: Literal[">=", "<=", "="] = ">="
    value: float
    unit: str = "dimensionless"


class ReasoningBackwardRequest(BaseModel):
    schema_version: str = "1.0"
    scenario_id: str = "ad-hoc-backward"
    graph_snapshot_id: Optional[str] = None
    target: BackwardTargetSpec
    adjustable_parameters: List[str] = Field(default_factory=list)
    fixed_values: Dict[str, QuantityValue] = Field(default_factory=dict)
    bounds: Dict[str, ParameterBound] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    approved_only: bool = True
    max_hops: int = Field(default=6, ge=1, le=12)
    max_paths: int = Field(default=10, ge=1, le=50)
    max_frontier: int = Field(default=200, ge=10, le=2000)
    timeout_seconds: float = Field(default=5.0, gt=0.1, le=30.0)


class ReasoningStep(BaseModel):
    relationship_id: str
    from_entity_id: str
    from_entity_name: str
    to_entity_id: str
    to_entity_name: str
    predicate: str
    semantic_category: str
    direction: str
    mechanism: str
    parameter_id: Optional[str] = None
    effect_sign: str = "unknown"
    model_id: Optional[str] = None
    model_version: Optional[str] = None
    calculation: Optional[CalculationTrace] = None
    evidence_ids: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    supporting_passages: List[str] = Field(default_factory=list)
    validation_status: str = "APPROVED"
    assumptions: List[str] = Field(default_factory=list)
    checks: List[ApplicabilityCheck] = Field(default_factory=list)
    status_code: ReasoningStatusCode = ReasoningStatusCode.OK
    unresolved_reason: Optional[str] = None


class ReasoningPath(BaseModel):
    rank: int
    path_id: str
    epistemic_status: EpistemicStatus
    entity_ids: List[str]
    entity_names: List[str]
    relationship_ids: List[str]
    unresolved_step_count: int = 0
    steps: List[ReasoningStep] = Field(default_factory=list)
    summary: str = ""


class BackwardCandidateResult(BaseModel):
    rank: int
    parameter_id: str
    entity_id: Optional[str] = None
    entity_name: Optional[str] = None
    epistemic_status: EpistemicStatus
    status_code: ReasoningStatusCode
    model_id: Optional[str] = None
    model_version: Optional[str] = None
    target_operator: Optional[str] = None
    target_normalized: Optional[QuantityValue] = None
    required_operator: Optional[str] = None
    required_value: Optional[QuantityValue] = None
    feasible_interval: Optional[str] = None
    roots: List[float] = Field(default_factory=list)
    forward_verified: bool = False
    forward_verification_output: Optional[QuantityValue] = None
    residual: Optional[float] = None
    evidence_ids: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)
    checks: List[ApplicabilityCheck] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    path_id: Optional[str] = None


class UnresolvedItem(BaseModel):
    step_index: Optional[int] = None
    entity_id: Optional[str] = None
    relationship_id: Optional[str] = None
    parameter_id: Optional[str] = None
    code: ReasoningStatusCode
    reason: str


class ReasoningResult(BaseModel):
    schema_version: str = "1.0"
    request_id: str
    scenario_id: str
    graph_snapshot_id: str
    direction: Literal["forward", "backward", "model_eval"]
    status: Literal["completed", "unresolved", "infeasible", "error"]
    epistemic_status: EpistemicStatus
    approved_only: bool = True
    fixture_only: bool = False
    ranking_unit: Literal["path", "parameter", "model"] = "path"
    ranking_policy_version: str = "provisional-deterministic-v1"
    paths: List[ReasoningPath] = Field(default_factory=list)
    backward_candidates: List[BackwardCandidateResult] = Field(default_factory=list)
    calculation: Optional[CalculationTrace] = None
    unresolved: List[UnresolvedItem] = Field(default_factory=list)
    search_truncated: bool = False
    truncation_reason: Optional[str] = None
    execution_budget: Dict[str, Any] = Field(default_factory=dict)

