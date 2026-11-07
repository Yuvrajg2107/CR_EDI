"""SQLAlchemy Database Models for Relational Storage."""

import datetime
import uuid
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    Text,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def generate_uuid() -> str:
    return str(uuid.uuid4())


class SourceRegistryModel(Base):
    """Registry of free, public engineering knowledge sources."""
    __tablename__ = "source_registry"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(50), nullable=False, index=True)  # category1_papers, category2_patents, etc.
    access_method = Column(String(50), default="REST_API")  # REST_API, PUBLIC_QUERY, DIRECT_HTTP
    base_url = Column(String(500), nullable=False)
    auth_type = Column(String(50), default="NONE")  # NONE, FREE_REGISTRATION, OPTIONAL_KEY
    free_tier = Column(Boolean, default=True)
    rate_limit_rps = Column(Float, default=1.0)
    license = Column(String(100), default="Open Access / Public Domain")
    terms_url = Column(String(500), nullable=True)
    status = Column(String(50), default="ACTIVE")  # ACTIVE, DEGRADED, RESTRICTED, OFFLINE
    last_successful_request = Column(DateTime, nullable=True)
    error_status = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)


class DocumentRecord(Base):
    """Archived and processed engineering documents (papers, patents, datasheets, reports, datasets)."""
    __tablename__ = "documents"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(500), nullable=False, index=True)
    authors = Column(Text, nullable=True)
    year = Column(Integer, nullable=True)
    doi = Column(String(150), nullable=True, index=True)
    source_category = Column(String(50), nullable=False, index=True)
    source_name = Column(String(100), nullable=False, index=True)
    url = Column(String(1000), nullable=True)
    file_path = Column(String(500), nullable=True)
    file_size = Column(Integer, default=0)
    checksum = Column(String(64), nullable=True, index=True)
    mime_type = Column(String(100), default="application/pdf")
    open_access_status = Column(String(50), default="OPEN_ACCESS")
    license = Column(String(150), default="Open")
    download_status = Column(String(50), default="PENDING")  # PENDING, DOWNLOADED, FAILED, METADATA_ONLY
    processing_status = Column(String(50), default="PENDING")  # PENDING, PROCESSED, FAILED
    extraction_status = Column(String(50), default="PENDING")  # PENDING, EXTRACTED, FAILED, SKIPPED
    extracted_text_preview = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    # Relationships
    entities = relationship("ExtractedEntityModel", back_populates="document", cascade="all, delete-orphan")
    evidence_records = relationship("EvidenceRecordModel", back_populates="document", cascade="all, delete-orphan")


class ProcessingJobModel(Base):
    """Persistent background tasks for discovery, extraction, and reasoning."""
    __tablename__ = "processing_jobs"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    job_type = Column(String(50), nullable=False, index=True)  # DISCOVERY, EXTRACTION, VALIDATION, REASONING, GAP_SEARCH
    query = Column(String(500), nullable=False)
    status = Column(String(50), default="QUEUED", index=True)  # QUEUED, RUNNING, PAUSED, COMPLETED, FAILED, CANCELLED
    progress_pct = Column(Integer, default=0)
    total_items = Column(Integer, default=0)
    processed_items = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    config_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class ExtractedEntityModel(Base):
    """Entities classified strictly across the Six Engineering Knowledge Layers."""
    __tablename__ = "extracted_entities"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    layer = Column(String(50), nullable=False, index=True)  # Layer 1: Product, 2: Subsystem, 3: Component, 4: Material, 5: Principle, 6: Model
    name = Column(String(200), nullable=False, index=True)
    normalized_name = Column(String(200), nullable=False, index=True)
    category = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    aliases_json = Column(Text, nullable=True)
    technical_function = Column(Text, nullable=True)
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)  # PENDING, NEEDS_REVIEW, APPROVED, REJECTED
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    document = relationship("DocumentRecord", back_populates="entities")
    properties = relationship("ExtractedPropertyModel", back_populates="entity", cascade="all, delete-orphan")
    models = relationship("MathematicalModelModel", back_populates="entity", cascade="all, delete-orphan")


class ExtractedPropertyModel(Base):
    """Engineering properties and specifications associated with entities."""
    __tablename__ = "extracted_properties"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    property_name = Column(String(150), nullable=False, index=True)
    value = Column(String(250), nullable=False)
    unit = Column(String(50), nullable=True)
    data_type = Column(String(50), default="numeric")  # numeric, categorical, range
    min_value = Column(Float, nullable=True)
    max_value = Column(Float, nullable=True)
    operating_conditions_json = Column(Text, nullable=True)
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    entity = relationship("ExtractedEntityModel", back_populates="properties")


class ExtractedRelationshipModel(Base):
    """Controlled engineering relationships connecting entities across layers."""
    __tablename__ = "extracted_relationships"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    source_entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    target_entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    predicate = Column(String(100), nullable=False, index=True)  # contains, made_of, governed_by, etc.
    direction = Column(String(20), default="OUTGOING")
    explanation = Column(Text, nullable=True)
    relationship_type = Column(String(50), default="EMPIRICAL")  # CAUSAL, STRUCTURAL, GOVERNING, CORRELATION
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    source_entity = relationship("ExtractedEntityModel", foreign_keys=[source_entity_id])
    target_entity = relationship("ExtractedEntityModel", foreign_keys=[target_entity_id])


class MathematicalModelModel(Base):
    """Layer 6 Mathematical Models, governing equations, assumptions and boundary conditions."""
    __tablename__ = "mathematical_models"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="SET NULL"), nullable=True, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    model_name = Column(String(200), nullable=False, index=True)
    equation = Column(Text, nullable=False)
    notation = Column(String(50), default="LaTeX")  # LaTeX, SymPy, PlainText
    variables_json = Column(Text, nullable=True)
    units_json = Column(Text, nullable=True)
    parameters_json = Column(Text, nullable=True)
    assumptions = Column(Text, nullable=True)
    boundary_conditions = Column(Text, nullable=True)
    validity_range = Column(Text, nullable=True)
    model_type = Column(String(50), default="THEORETICAL")  # THEORETICAL, EMPIRICAL, EXPERIMENTAL, SIMULATED
    confidence = Column(Float, default=0.85)
    review_status = Column(String(50), default="PENDING", index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    entity = relationship("ExtractedEntityModel", back_populates="models")


class EvidenceRecordModel(Base):
    """Direct ground-truth evidence linking claims to exact passages in source documents."""
    __tablename__ = "evidence_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=True, index=True)
    relationship_id = Column(String(36), ForeignKey("extracted_relationships.id", ondelete="CASCADE"), nullable=True, index=True)
    model_id = Column(String(36), ForeignKey("mathematical_models.id", ondelete="CASCADE"), nullable=True, index=True)
    property_id = Column(String(36), ForeignKey("extracted_properties.id", ondelete="CASCADE"), nullable=True, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True)
    source_title = Column(String(500), nullable=False)
    original_url = Column(String(1000), nullable=True)
    page_number = Column(Integer, nullable=True)
    section = Column(String(200), nullable=True)
    table_id = Column(String(100), nullable=True)
    figure_id = Column(String(100), nullable=True)
    equation_id = Column(String(100), nullable=True)
    supporting_passage = Column(Text, nullable=False)
    evidence_category = Column(String(100), default="LITERATURE_REPORTED")  # EXPERIMENTAL, THEORETICAL, SIMULATION, SPECIFICATION, PATENT_CLAIM
    validation_status = Column(String(50), default="UNVERIFIED", index=True)  # PENDING, VERIFIED, CONFLICTING_EVIDENCE, NEEDS_REVIEW, APPROVED, REJECTED
    validation_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    document = relationship("DocumentRecord", back_populates="evidence_records")


class ReviewHistoryModel(Base):
    """Audit trail for human expert review decisions."""
    __tablename__ = "review_history"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    target_type = Column(String(50), nullable=False, index=True)  # ENTITY, RELATIONSHIP, MODEL, PROPERTY, EVIDENCE
    target_id = Column(String(36), nullable=False, index=True)
    previous_status = Column(String(50), nullable=False)
    new_status = Column(String(50), nullable=False)
    reviewer_notes = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, default=datetime.datetime.utcnow)


class InnovationOpportunityModel(Base):
    """Evidence-grounded innovation candidates discovered by analyzing constraints & bottlenecks."""
    __tablename__ = "innovation_opportunities"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(300), nullable=False, index=True)
    engineering_problem = Column(Text, nullable=False)
    affected_product = Column(String(200), nullable=False)
    affected_subsystem = Column(String(200), nullable=True)
    candidate_intervention = Column(Text, nullable=False)
    governing_principles_json = Column(Text, nullable=True)
    supporting_models_json = Column(Text, nullable=True)
    advantages_json = Column(Text, nullable=True)
    trade_offs_json = Column(Text, nullable=True)
    missing_evidence = Column(Text, nullable=True)
    confidence = Column(Float, default=0.75)
    uncertainty_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class AuditLogModel(Base):
    """System-wide operational log tracking graph updates and query executions."""
    __tablename__ = "audit_logs"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(String(36), nullable=True)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
