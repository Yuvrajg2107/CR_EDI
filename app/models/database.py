"""SQLAlchemy Database Models for Relational Storage, Quotas, Orchestration, Chat, and Archiving."""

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
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def generate_uuid() -> str:
    return str(uuid.uuid4())


class SourceRegistryModel(Base):
    """Registry of free, public engineering knowledge sources."""
    __tablename__ = "source_registry"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(50), nullable=False, index=True)
    access_method = Column(String(50), default="REST_API")
    base_url = Column(String(500), nullable=False)
    auth_type = Column(String(50), default="NONE")
    free_tier = Column(Boolean, default=True)
    rate_limit_rps = Column(Float, default=1.0)
    license = Column(String(100), default="Open Access / Public Domain")
    terms_url = Column(String(500), nullable=True)
    status = Column(String(50), default="ACTIVE")
    last_successful_request = Column(DateTime, nullable=True)
    error_status = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class DocumentRecord(Base):
    """Archived and processed engineering documents across the 5 universal categories."""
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
    download_status = Column(String(50), default="PENDING")
    processing_status = Column(String(50), default="PENDING")
    extraction_status = Column(String(50), default="PENDING")
    extracted_text_preview = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    # Extended lifecycle & provenance fields (Phase 7 & 8)
    publication_date = Column(String(50), nullable=True)
    revision = Column(String(50), nullable=True)
    external_id = Column(String(150), nullable=True)
    retrieval_date = Column(DateTime, nullable=True)
    archive_status = Column(String(50), default="TEMP_PENDING")
    archive_path = Column(String(500), nullable=True)
    extraction_model = Column(String(120), nullable=True)
    extraction_method = Column(String(60), nullable=True)
    validation_status = Column(String(50), default="PENDING")
    full_text_path = Column(String(500), nullable=True)

    # Temporary Supabase Storage lifecycle & safety-gate fields
    temp_storage_bucket = Column(String(120), nullable=True)
    temp_storage_key = Column(String(500), nullable=True)
    lifecycle_status = Column(String(60), default="DISCOVERED", index=True)
    source_review_released = Column(Boolean, default=False)
    source_review_released_by = Column(String(120), nullable=True)
    source_review_released_at = Column(DateTime, nullable=True)
    temp_uploaded_at = Column(DateTime, nullable=True)
    temp_deleted_at = Column(DateTime, nullable=True)
    local_deleted_at = Column(DateTime, nullable=True)
    cleanup_error = Column(Text, nullable=True)
    cleanup_attempts = Column(Integer, default=0)

    entities = relationship("ExtractedEntityModel", back_populates="document", cascade="all, delete-orphan")
    evidence_records = relationship("EvidenceRecordModel", back_populates="document", cascade="all, delete-orphan")


class ProcessingJobModel(Base):
    """Persistent background tasks with leases, checkpoints, dependencies, and resumable state."""
    __tablename__ = "processing_jobs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    job_type = Column(String(50), nullable=False, index=True)
    query = Column(String(500), nullable=False)
    status = Column(String(50), default="PENDING", index=True)
    progress_pct = Column(Integer, default=0)
    total_items = Column(Integer, default=0)
    processed_items = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    config_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    completed_at = Column(DateTime, nullable=True)

    # Extended orchestrator fields (Phase 4)
    agent_role = Column(String(80), nullable=True)
    research_objective = Column(Text, nullable=True)
    priority = Column(Integer, default=5)
    input_refs_json = Column(Text, nullable=True)
    current_stage = Column(String(100), nullable=True)
    attempt_count = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    next_eligible_at = Column(DateTime, nullable=True)
    checkpoint_json = Column(Text, nullable=True)
    output_refs_json = Column(Text, nullable=True)
    worker_id = Column(String(100), nullable=True)
    heartbeat_at = Column(DateTime, nullable=True)
    lease_expires_at = Column(DateTime, nullable=True)
    depends_on_job_id = Column(String(36), nullable=True)
    dedup_key = Column(String(128), nullable=True, index=True)
    document_id = Column(String(36), nullable=True, index=True)
    quota_restriction_type = Column(String(60), nullable=True)


class ExtractedEntityModel(Base):
    """Entities classified strictly across the Six Engineering Knowledge Layers."""
    __tablename__ = "extracted_entities"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    layer = Column(String(50), nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    normalized_name = Column(String(200), nullable=False, index=True)
    category = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    aliases_json = Column(Text, nullable=True)
    technical_function = Column(Text, nullable=True)
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)
    created_at = Column(DateTime, default=utcnow)

    # Provenance & approval tracking (Phase 9 & 10)
    extraction_method = Column(String(60), default="MANUAL")
    extraction_model = Column(String(120), nullable=True)
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)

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
    data_type = Column(String(50), default="numeric")
    min_value = Column(Float, nullable=True)
    max_value = Column(Float, nullable=True)
    operating_conditions_json = Column(Text, nullable=True)
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)
    created_at = Column(DateTime, default=utcnow)

    extraction_method = Column(String(60), default="MANUAL")
    extraction_model = Column(String(120), nullable=True)
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)

    entity = relationship("ExtractedEntityModel", back_populates="properties")


class ExtractedRelationshipModel(Base):
    """Controlled engineering relationships connecting entities across layers."""
    __tablename__ = "extracted_relationships"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    source_entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    target_entity_id = Column(String(36), ForeignKey("extracted_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    predicate = Column(String(100), nullable=False, index=True)
    direction = Column(String(20), default="OUTGOING")
    explanation = Column(Text, nullable=True)
    relationship_type = Column(String(50), default="EMPIRICAL")
    confidence = Column(Float, default=0.8)
    review_status = Column(String(50), default="PENDING", index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=utcnow)

    extraction_method = Column(String(60), default="MANUAL")
    extraction_model = Column(String(120), nullable=True)
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)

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
    notation = Column(String(50), default="LaTeX")
    variables_json = Column(Text, nullable=True)
    units_json = Column(Text, nullable=True)
    parameters_json = Column(Text, nullable=True)
    assumptions = Column(Text, nullable=True)
    boundary_conditions = Column(Text, nullable=True)
    validity_range = Column(Text, nullable=True)
    model_type = Column(String(50), default="THEORETICAL")
    confidence = Column(Float, default=0.85)
    review_status = Column(String(50), default="PENDING", index=True)
    created_at = Column(DateTime, default=utcnow)

    extraction_method = Column(String(60), default="MANUAL")
    extraction_model = Column(String(120), nullable=True)
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime, nullable=True)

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
    evidence_category = Column(String(100), default="LITERATURE_REPORTED")
    validation_status = Column(String(50), default="UNVERIFIED", index=True)
    validation_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    extraction_provider = Column(String(50), nullable=True)
    extraction_model = Column(String(120), nullable=True)
    extraction_timestamp = Column(DateTime, nullable=True)
    human_review_status = Column(String(50), default="PENDING")
    is_heuristic_generated = Column(Boolean, default=False)

    document = relationship("DocumentRecord", back_populates="evidence_records")


class ReviewHistoryModel(Base):
    """Audit trail for human expert review decisions."""
    __tablename__ = "review_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    target_type = Column(String(50), nullable=False, index=True)
    target_id = Column(String(36), nullable=False, index=True)
    previous_status = Column(String(50), nullable=False)
    new_status = Column(String(50), nullable=False)
    reviewer_notes = Column(Text, nullable=True)
    reviewer = Column(String(100), default="human_expert")
    reviewed_at = Column(DateTime, default=utcnow)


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
    created_at = Column(DateTime, default=utcnow)


class AuditLogModel(Base):
    """System-wide operational log tracking graph updates and query executions."""
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(50), nullable=True)
    entity_id = Column(String(36), nullable=True)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


# --- Phase 3: Persistent Quota & AI Request Telemetry ---

class QuotaUsageWindowModel(Base):
    """Persistent quota window counters surviving application restarts."""
    __tablename__ = "ai_quota_usage_windows"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    provider = Column(String(40), nullable=False, index=True)
    workload = Column(String(20), default="FORGER", index=True)
    quota_scope = Column(String(80), default="gemini:FORGER", index=True)
    model = Column(String(120), nullable=False, index=True)
    window_type = Column(String(20), nullable=False, index=True)  # MINUTE, DAY
    window_key = Column(String(80), nullable=False, index=True)
    window_start = Column(DateTime, nullable=False)
    window_end = Column(DateTime, nullable=False)
    requests_used = Column(Integer, default=0)
    requests_reserved = Column(Integer, default=0)
    tokens_used = Column(Integer, default=0)
    tokens_reserved = Column(Integer, default=0)
    provider_remaining_requests = Column(Integer, nullable=True)
    provider_remaining_tokens = Column(Integer, nullable=True)
    provider_reset_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class QuotaReservationModel(Base):
    """Atomic per-request quota reservations and conservative reconciliations."""
    __tablename__ = "ai_quota_reservations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    provider = Column(String(40), nullable=False, index=True)
    workload = Column(String(20), default="FORGER", index=True)
    quota_scope = Column(String(80), default="gemini:FORGER", index=True)
    model = Column(String(120), nullable=False, index=True)
    agent_role = Column(String(80), nullable=False)
    job_id = Column(String(36), nullable=True, index=True)
    task_type = Column(String(60), nullable=False)
    estimated_input_tokens = Column(Integer, default=0)
    reserved_output_tokens = Column(Integer, default=0)
    reserved_total_tokens = Column(Integer, default=0)
    actual_input_tokens = Column(Integer, nullable=True)
    actual_output_tokens = Column(Integer, nullable=True)
    reasoning_tokens = Column(Integer, nullable=True)
    status = Column(String(40), default="RESERVED", index=True)
    created_at = Column(DateTime, default=utcnow, index=True)
    reconciled_at = Column(DateTime, nullable=True)


class ProviderCircuitStateModel(Base):
    """Circuit breaker and health tracking per AI provider/workload scope."""
    __tablename__ = "ai_provider_states"

    provider = Column(String(60), primary_key=True)  # e.g., gemini:CHAT, gemini:FORGER, groq
    workload = Column(String(20), default="FORGER")
    model = Column(String(120), nullable=True)
    circuit_state = Column(String(20), default="CLOSED")  # CLOSED, OPEN, HALF_OPEN
    consecutive_failures = Column(Integer, default=0)
    last_error_category = Column(String(60), nullable=True)
    last_error_message = Column(Text, nullable=True)
    cooldown_until = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    last_rate_limit_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class AIRequestLogModel(Base):
    """Detailed non-secret audit log of all AI gateway calls."""
    __tablename__ = "ai_request_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    request_id = Column(String(36), nullable=False, index=True)
    provider = Column(String(40), nullable=False, index=True)
    workload = Column(String(20), default="FORGER", index=True)
    quota_scope = Column(String(80), default="gemini:FORGER")
    model = Column(String(120), nullable=False)
    agent_role = Column(String(80), nullable=False)
    job_id = Column(String(36), nullable=True, index=True)
    task_type = Column(String(60), nullable=False)
    request_purpose = Column(String(120), nullable=True)
    input_token_estimate = Column(Integer, default=0)
    actual_input_tokens = Column(Integer, nullable=True)
    actual_output_tokens = Column(Integer, nullable=True)
    reasoning_tokens = Column(Integer, nullable=True)
    execution_duration_ms = Column(Integer, default=0)
    status = Column(String(40), nullable=False, index=True)
    error_category = Column(String(60), nullable=True)
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow, index=True)


# --- Phase 4 & 5: Autonomous Multi-Agent System & Knowledge Gaps ---

class SystemControlStateModel(Base):
    """Singleton-style key-value state for orchestrator lifecycle and cycle controls."""
    __tablename__ = "system_control_state"

    key = Column(String(100), primary_key=True)
    value_json = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class KnowledgeGapModel(Base):
    """Persistent knowledge gaps discovered from the approved knowledge graph."""
    __tablename__ = "knowledge_gaps"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    gap_type = Column(String(80), nullable=False, index=True)
    associated_entity = Column(String(200), nullable=False, index=True)
    layer = Column(String(60), nullable=False)
    description = Column(Text, nullable=False)
    supporting_db_evidence_json = Column(Text, nullable=True)
    research_objective = Column(Text, nullable=False)
    priority = Column(Integer, default=5, index=True)
    expected_information = Column(Text, nullable=True)
    recommended_categories_json = Column(Text, nullable=True)
    estimated_cost_tokens = Column(Integer, default=2000)
    status = Column(String(40), default="OPEN", index=True)  # OPEN, PLANNED, IN_PROGRESS, RESOLVED, DISMISSED
    plan_json = Column(Text, nullable=True)
    resolution_notes = Column(Text, nullable=True)
    cooldown_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


# --- Phase 7, 8 & 9: Engineering Domains, Discovered Technologies & Research Memory ---

class EngineeringDomainModel(Base):
    """Configurable engineering domain registry for universal multi-discipline research."""
    __tablename__ = "engineering_domains"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), unique=True, nullable=False, index=True)
    keywords_json = Column(Text, nullable=False)
    priority_weight = Column(Float, default=1.0)
    approved_entity_count = Column(Integer, default=0)
    document_count = Column(Integer, default=0)
    last_researched_at = Column(DateTime, nullable=True)
    cooldown_until = Column(DateTime, nullable=True)
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class DiscoveredTechnologyModel(Base):
    """Genuine emerging/novel technologies discovered from retrieved engineering source metadata."""
    __tablename__ = "discovered_technologies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    technology_name = Column(String(300), nullable=False, index=True)
    engineering_domain = Column(String(120), nullable=False, index=True)
    discovery_source = Column(String(100), nullable=False)
    source_url = Column(String(1000), nullable=True)
    publication_date = Column(String(50), nullable=True)
    discovery_date = Column(DateTime, default=utcnow)
    reason_for_research = Column(Text, nullable=False)
    novelty_status = Column(String(50), default="NEW_TO_DB")  # NEW_TO_DB, RECENT_PUBLICATION
    relevance_score = Column(Float, default=0.75)
    available_evidence = Column(Text, nullable=True)
    research_priority = Column(Integer, default=3)
    status = Column(String(40), default="DISCOVERED", index=True)  # DISCOVERED, RESEARCHING, COMPLETED, COOLDOWN
    created_at = Column(DateTime, default=utcnow)


class ResearchHistoryModel(Base):
    """Persistent goal-directed research memory across cycles."""
    __tablename__ = "research_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    research_objective = Column(Text, nullable=False)
    engineering_domain = Column(String(120), nullable=False, index=True)
    research_mode = Column(String(50), nullable=False, index=True)  # NEW_TECH_DISCOVERY, GAP_RESEARCH, CROSS_DOMAIN, USER_DIRECTED
    selection_reason = Column(Text, nullable=True)
    search_queries_json = Column(Text, nullable=True)
    sources_searched_json = Column(Text, nullable=True)
    documents_discovered = Column(Integer, default=0)
    documents_retrieved = Column(Integer, default=0)
    duplicate_documents = Column(Integer, default=0)
    extracted_candidates = Column(Integer, default=0)
    approved_knowledge = Column(Integer, default=0)
    rejected_candidates = Column(Integer, default=0)
    remaining_gaps = Column(Integer, default=0)
    outcome_status = Column(String(40), default="IN_PROGRESS", index=True)  # IN_PROGRESS, COMPLETED, DEFERRED_QUOTA, NO_NEW_DOCS, SKIPPED
    outcome_summary = Column(Text, nullable=True)
    next_proposed_objective = Column(Text, nullable=True)
    api_requests_used = Column(Integer, default=0)
    tokens_used = Column(Integer, default=0)
    started_at = Column(DateTime, default=utcnow, index=True)
    completed_at = Column(DateTime, nullable=True)


# --- Phase 8: Google Drive Archive & Database Backups ---

class ArchiveRecordModel(Base):
    """Tracks local-to-archive replication, checksums, and cloud sync status."""
    __tablename__ = "archive_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    artifact_type = Column(String(60), nullable=False)  # PAPER, PATENT, DATASHEET, REPORT, DATASET, PROCESSED_JSON, BACKUP, INNOVATION_REPORT, LOG
    local_path = Column(String(500), nullable=False)
    archive_relative_path = Column(String(500), nullable=False)
    archive_full_path = Column(String(600), nullable=True)
    sha256_checksum = Column(String(64), nullable=False, index=True)
    file_size = Column(Integer, default=0)
    status = Column(String(50), default="LOCAL_CREATED", index=True)  # LOCAL_CREATED, QUEUED, STAGED_IN_SYNC_FOLDER, SYNC_UNKNOWN, CLOUD_CONFIRMED, FAILED
    error_message = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)
    archived_at = Column(DateTime, nullable=True)


class DatabaseBackupModel(Base):
    """Tracks consistent SQLite snapshots and archive replication."""
    __tablename__ = "database_backups"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    filename = Column(String(255), nullable=False)
    local_path = Column(String(500), nullable=False)
    archive_path = Column(String(500), nullable=True)
    sha256_checksum = Column(String(64), nullable=False)
    file_size = Column(Integer, default=0)
    integrity_check = Column(String(50), default="ok")
    archive_status = Column(String(50), default="LOCAL_ONLY")
    created_at = Column(DateTime, default=utcnow)


# --- Phase 12: Conversational AI Sessions ---

class ChatSessionModel(Base):
    """Persistent conversational AI sessions."""
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(300), default="Engineering Analysis Session")
    provider = Column(String(40), default="gemini")
    model = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    messages = relationship("ChatMessageModel", back_populates="session", cascade="all, delete-orphan")


class ChatMessageModel(Base):
    """Individual messages and tool call traces inside a chat session."""
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(30), nullable=False)  # user, assistant, tool
    content = Column(Text, nullable=False)
    tool_calls_json = Column(Text, nullable=True)
    citations_json = Column(Text, nullable=True)
    provider = Column(String(40), nullable=True)
    model = Column(String(120), nullable=True)
    status = Column(String(40), default="OK")
    created_at = Column(DateTime, default=utcnow)

    session = relationship("ChatSessionModel", back_populates="messages")


# --- Phase 13: Customized Innovation Reports ---

class InnovationReportModel(Base):
    """Persisted customized engineering and innovation reports with frozen evidence snapshots."""
    __tablename__ = "innovation_reports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    report_type = Column(String(60), nullable=False, index=True)
    title = Column(String(400), nullable=False)
    user_objective = Column(Text, nullable=False)
    content_json = Column(Text, nullable=False)
    markdown_content = Column(Text, nullable=False)
    html_path = Column(String(500), nullable=True)
    provider = Column(String(40), nullable=True)
    model = Column(String(120), nullable=True)
    db_snapshot_summary = Column(String(300), nullable=True)
    is_replay_saved = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)


class ExtractionCacheModel(Base):
    """Persistent chunk-level extraction cache keyed by content hash, chunk, schema/prompt version, provider & model."""
    __tablename__ = "extraction_cache"

    cache_key = Column(String(64), primary_key=True)
    document_id = Column(String(36), nullable=True, index=True)
    content_sha256 = Column(String(64), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False, default=0)
    schema_version = Column(String(30), nullable=False)
    prompt_version = Column(String(30), nullable=False)
    provider = Column(String(40), nullable=False)
    model = Column(String(120), nullable=False)
    result_json = Column(Text, nullable=False)
    tokens_used = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)


# --- Supabase Temporary Document Lifecycle, Worker Coordination & Graph Revisions ---

class DocumentCleanupJobModel(Base):
    """Database-backed cleanup outbox for verified temporary document deletion."""
    __tablename__ = "document_cleanup_jobs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    bucket_name = Column(String(120), nullable=False)
    object_key = Column(String(500), nullable=False)
    local_file_path = Column(String(500), nullable=True)
    status = Column(String(40), nullable=False, default="CLEANUP_PENDING", index=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    next_retry_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)
    worker_id = Column(String(120), nullable=True)
    bytes_reclaimed_remote = Column(Integer, default=0)
    bytes_reclaimed_local = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    completed_at = Column(DateTime, nullable=True)


class WorkerRegistrationModel(Base):
    """Shared multi-laptop worker registry and heartbeat state."""
    __tablename__ = "worker_registrations"

    worker_id = Column(String(120), primary_key=True)
    hostname = Column(String(200), nullable=True)
    platform = Column(String(100), nullable=True)
    ollama_model = Column(String(120), nullable=True)
    status = Column(String(40), default="ONLINE")
    is_scheduler_owner = Column(Boolean, default=False)
    current_job_id = Column(String(36), nullable=True)
    last_heartbeat_at = Column(DateTime, default=utcnow)
    registered_at = Column(DateTime, default=utcnow)
    metadata_json = Column(Text, nullable=True)


class GraphRevisionModel(Base):
    """Authoritative graph revision tracker for multi-laptop cache invalidation."""
    __tablename__ = "graph_revisions"

    id = Column(Integer, primary_key=True, default=1)
    revision = Column(Integer, nullable=False, default=1)
    graph_snapshot_id = Column(String(128), nullable=True)
    approved_entities_count = Column(Integer, default=0)
    approved_relationships_count = Column(Integer, default=0)
    approved_properties_count = Column(Integer, default=0)
    approved_models_count = Column(Integer, default=0)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    updated_by = Column(String(120), nullable=True)


class StorageUsageEventModel(Base):
    """Tracks Supabase Storage uploads, deletions, and reclaimed bytes."""
    __tablename__ = "storage_usage_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), nullable=True)
    worker_id = Column(String(120), nullable=True)
    event_type = Column(String(40), nullable=False)
    bucket_name = Column(String(120), nullable=True)
    object_key = Column(String(500), nullable=True)
    bytes_delta = Column(Integer, default=0)
    created_at = Column(DateTime, default=utcnow, index=True)
