"""Pydantic schemas and typed definitions for the Six Engineering Layers and Extraction."""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SourceCategory(str, Enum):
    CATEGORY_1_PAPERS = "category1_papers"
    CATEGORY_2_PATENTS = "category2_patents"
    CATEGORY_3_DATASHEETS = "category3_datasheets"
    CATEGORY_4_REPORTS = "category4_reports"
    CATEGORY_5_SCIENTIFIC = "category5_scientific"


class EngineeringLayer(str, Enum):
    LAYER_1_PRODUCT = "Layer 1: Product"
    LAYER_2_SUBSYSTEM = "Layer 2: Subsystem"
    LAYER_3_COMPONENT = "Layer 3: Component"
    LAYER_4_MATERIAL = "Layer 4: Material"
    LAYER_5_PRINCIPLE = "Layer 5: Physical/Chemical Principle"
    LAYER_6_MODEL = "Layer 6: Mathematical Model"


class ControlledPredicate(str, Enum):
    CONTAINS = "contains"
    CONSISTS_OF = "consists_of"
    PART_OF = "part_of"
    MADE_OF = "made_of"
    FABRICATED_FROM = "fabricated_from"
    EMITS = "emits"
    ABSORBS = "absorbs"
    CONVERTS = "converts"
    TRANSMITS = "transmits"
    CONDUCTS = "conducts"
    DISSIPATES_HEAT = "dissipates_heat"
    DRIVES = "drives"
    CONTROLS = "controls"
    INFLUENCES = "influences"
    GOVERNED_BY = "governed_by"
    CONSTRAINED_BY = "constrained_by"
    CHARACTERIZED_BY = "characterized_by"
    IS_MODELLED_BY = "is_modelled_by"
    INTERACTS_WITH = "interacts_with"
    DEPENDS_ON = "depends_on"
    PRODUCES = "produces"
    ENABLES = "enables"
    CONNECTED_TO = "connected_to"


class EvidenceCategory(str, Enum):
    EXPERIMENTAL_MEASUREMENT = "experimental_measurement"
    THEORETICAL_DERIVATION = "theoretical_derivation"
    SIMULATION = "simulation"
    MANUFACTURER_SPECIFICATION = "manufacturer_specification"
    PATENT_CLAIM = "patent_claim"
    LITERATURE_REPORTED_RESULT = "literature_reported_result"
    GOVERNMENT_TECHNICAL_REPORT = "government_technical_report"
    DATABASE_REPORTED_PROPERTY = "database_reported_property"
    AI_INFERRED_HYPOTHESIS = "ai_inferred_hypothesis"
    USER_PROVIDED_INFORMATION = "user_provided_information"
    CALCULATED_VALUE = "calculated_value"


class VerificationStatus(str, Enum):
    PENDING = "PENDING"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    VERIFIED = "VERIFIED"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    UNVERIFIED = "UNVERIFIED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


# --- Schemas for Extraction ---

class ExtractedPropertySchema(BaseModel):
    property_name: str = Field(description="Name of technical specification or property, e.g. 'Bandgap', 'Luminous Efficacy'")
    value: str = Field(description="Reported value exactly as stated")
    unit: Optional[str] = Field(default=None, description="Physical unit, e.g. 'eV', 'lm/W', 'K'")
    data_type: str = Field(default="numeric")
    operating_conditions: Optional[Dict[str, Any]] = Field(default=None, description="Operating temp, pressure, voltage, etc.")
    evidence_passage: str = Field(description="Exact verbatim passage from document proving this value")
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class ExtractedEntitySchema(BaseModel):
    name: str = Field(description="Name of engineering entity, e.g. 'Gallium Nitride', 'OLED Subsystem', 'Buck Converter'")
    layer: EngineeringLayer = Field(description="Strict knowledge layer assignment")
    category: Optional[str] = Field(default=None, description="Subcategory, e.g. 'Wide Bandgap Semiconductor'")
    description: str = Field(description="Engineering description based solely on source evidence")
    aliases: List[str] = Field(default_factory=list, description="Common engineering aliases or formulas, e.g. ['GaN']")
    technical_function: Optional[str] = Field(default=None, description="Operational role or function in system")
    evidence_passage: Optional[str] = Field(default=None, description="Verbatim source passage describing this entity and its technical role")
    properties: List[ExtractedPropertySchema] = Field(default_factory=list)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class ExtractedRelationshipSchema(BaseModel):
    source_entity: str = Field(description="Source entity name")
    predicate: ControlledPredicate = Field(description="Controlled predicate from authorized vocabulary")
    target_entity: str = Field(description="Target entity name")
    direction: str = Field(default="OUTGOING")
    explanation: str = Field(description="Technical mechanism connecting source and target")
    relationship_type: str = Field(default="EMPIRICAL", description="CAUSAL, GOVERNING, STRUCTURAL, EMPIRICAL")
    evidence_passage: str = Field(description="Exact verbatim quote proving the relationship")
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


class ExtractedMathematicalModelSchema(BaseModel):
    model_name: str = Field(description="Model or equation name, e.g. 'Shockley-Queisser Limit', 'Fourier Heat Conduction'")
    entity_name: Optional[str] = Field(default=None, description="Associated entity or physical principle")
    equation: str = Field(description="Exact mathematical formulation, preferably LaTeX or clear text")
    notation: str = Field(default="LaTeX")
    variables: Dict[str, str] = Field(default_factory=dict, description="Variable symbols and their physical definitions")
    units: Dict[str, str] = Field(default_factory=dict, description="Units for each variable")
    parameters: Dict[str, str] = Field(default_factory=dict, description="Constant parameters and default values")
    assumptions: Optional[str] = Field(default=None, description="Theoretical assumptions and boundary limits")
    validity_range: Optional[str] = Field(default=None, description="Range over which model is empirically or theoretically valid")
    model_type: str = Field(default="THEORETICAL", description="THEORETICAL, EMPIRICAL, EXPERIMENTAL, SIMULATED")
    evidence_passage: str = Field(description="Exact quote containing the model and derivation")
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class DocumentExtractionResult(BaseModel):
    document_title: str
    entities: List[ExtractedEntitySchema] = Field(default_factory=list)
    relationships: List[ExtractedRelationshipSchema] = Field(default_factory=list)
    mathematical_models: List[ExtractedMathematicalModelSchema] = Field(default_factory=list)
    evidence_category: EvidenceCategory = Field(default=EvidenceCategory.LITERATURE_REPORTED_RESULT)
    summary_of_findings: str = Field(description="Factual synopsis strictly grounded in source content")


# --- Query Planning & Discovery Schemas ---

class DiscoveryQueryPlan(BaseModel):
    original_query: str
    primary_search_terms: List[str]
    alternative_terms: List[str]
    material_terms: List[str]
    component_terms: List[str]
    principle_terms: List[str]
    mathematical_terms: List[str]
    target_categories: List[str]  # category1_papers, category2_patents, etc.
    rationale: str


class SourceAdapterStatus(BaseModel):
    source_name: str
    category: str
    access_method: str
    is_operational: bool
    free_tier: bool
    rate_limit_rps: float
    last_check_status: str
    error_message: Optional[str] = None


class ForwardImpactResult(BaseModel):
    starting_entity: str
    starting_layer: str
    parameter_or_property_change: str
    propagation_paths: List[List[Dict[str, Any]]]
    subsystem_impacts: List[Dict[str, Any]]
    product_performance_impacts: List[Dict[str, Any]]
    supporting_equations: List[str]
    evidence_trail: List[Dict[str, Any]]


class BackwardConstraintResult(BaseModel):
    target_product_limitation: str
    subsystem_bottlenecks: List[Dict[str, Any]]
    component_constraints: List[Dict[str, Any]]
    material_property_limits: List[Dict[str, Any]]
    governing_principles: List[Dict[str, Any]]
    mathematical_parameters: List[Dict[str, Any]]
    evidence_trail: List[Dict[str, Any]]


class KnowledgeGap(BaseModel):
    gap_type: str  # MISSING_LAYER, UNGROUNDED_RELATIONSHIP, CONFLICTING_PROPERTY, MISSING_MODEL
    entity_name: str
    layer: str
    description: str
    targeted_search_queries: List[str]
    recommended_categories: List[str]
