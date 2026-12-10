"""Safe, idempotent, versioned SQLite/SQL schema migrations."""

from typing import Dict, List, Tuple
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from app.core.logging_config import logger


# Additive column migrations keyed by table -> list of (column_name, SQLite/SQL type DDL)
ADDITIVE_COLUMN_MIGRATIONS: Dict[str, List[Tuple[str, str]]] = {
    "documents": [
        ("publication_date", "VARCHAR(50)"),
        ("revision", "VARCHAR(50)"),
        ("external_id", "VARCHAR(150)"),
        ("retrieval_date", "DATETIME"),
        ("archive_status", "VARCHAR(50) DEFAULT 'LOCAL_ONLY'"),
        ("archive_path", "VARCHAR(500)"),
        ("extraction_model", "VARCHAR(120)"),
        ("extraction_method", "VARCHAR(60)"),
        ("validation_status", "VARCHAR(50) DEFAULT 'PENDING'"),
        ("full_text_path", "VARCHAR(500)"),
        ("temp_storage_bucket", "VARCHAR(120)"),
        ("temp_storage_key", "VARCHAR(500)"),
        ("lifecycle_status", "VARCHAR(60) DEFAULT 'DISCOVERED'"),
        ("source_review_released", "BOOLEAN DEFAULT FALSE"),
        ("source_review_released_by", "VARCHAR(120)"),
        ("source_review_released_at", "DATETIME"),
        ("temp_uploaded_at", "DATETIME"),
        ("temp_deleted_at", "DATETIME"),
        ("local_deleted_at", "DATETIME"),
        ("cleanup_error", "TEXT"),
        ("cleanup_attempts", "INTEGER DEFAULT 0"),
    ],
    "processing_jobs": [
        ("agent_role", "VARCHAR(80)"),
        ("research_objective", "TEXT"),
        ("priority", "INTEGER DEFAULT 5"),
        ("input_refs_json", "TEXT"),
        ("current_stage", "VARCHAR(100)"),
        ("attempt_count", "INTEGER DEFAULT 0"),
        ("max_attempts", "INTEGER DEFAULT 3"),
        ("next_eligible_at", "DATETIME"),
        ("checkpoint_json", "TEXT"),
        ("output_refs_json", "TEXT"),
        ("worker_id", "VARCHAR(100)"),
        ("heartbeat_at", "DATETIME"),
        ("lease_expires_at", "DATETIME"),
        ("depends_on_job_id", "VARCHAR(36)"),
        ("dedup_key", "VARCHAR(128)"),
        ("document_id", "VARCHAR(36)"),
        ("quota_restriction_type", "VARCHAR(60)"),
    ],
    "extracted_entities": [
        ("extraction_method", "VARCHAR(60) DEFAULT 'MANUAL'"),
        ("extraction_model", "VARCHAR(120)"),
        ("approved_by", "VARCHAR(120)"),
        ("approved_at", "DATETIME"),
    ],
    "extracted_properties": [
        ("extraction_method", "VARCHAR(60) DEFAULT 'MANUAL'"),
        ("extraction_model", "VARCHAR(120)"),
        ("approved_by", "VARCHAR(120)"),
        ("approved_at", "DATETIME"),
    ],
    "extracted_relationships": [
        ("extraction_method", "VARCHAR(60) DEFAULT 'MANUAL'"),
        ("extraction_model", "VARCHAR(120)"),
        ("approved_by", "VARCHAR(120)"),
        ("approved_at", "DATETIME"),
    ],
    "mathematical_models": [
        ("extraction_method", "VARCHAR(60) DEFAULT 'MANUAL'"),
        ("extraction_model", "VARCHAR(120)"),
        ("approved_by", "VARCHAR(120)"),
        ("approved_at", "DATETIME"),
    ],
    "evidence_records": [
        ("extraction_provider", "VARCHAR(50)"),
        ("extraction_model", "VARCHAR(120)"),
        ("extraction_timestamp", "DATETIME"),
        ("human_review_status", "VARCHAR(50) DEFAULT 'PENDING'"),
        ("is_heuristic_generated", "BOOLEAN DEFAULT 0"),
    ],
    "review_history": [
        ("reviewer", "VARCHAR(100) DEFAULT 'human_expert'"),
    ],
    "ai_quota_usage_windows": [
        ("workload", "VARCHAR(20) DEFAULT 'FORGER'"),
        ("quota_scope", "VARCHAR(80) DEFAULT 'gemini:FORGER'"),
    ],
    "ai_quota_reservations": [
        ("workload", "VARCHAR(20) DEFAULT 'FORGER'"),
        ("quota_scope", "VARCHAR(80) DEFAULT 'gemini:FORGER'"),
    ],
    "ai_provider_states": [
        ("workload", "VARCHAR(20) DEFAULT 'FORGER'"),
    ],
    "ai_request_logs": [
        ("workload", "VARCHAR(20) DEFAULT 'FORGER'"),
        ("quota_scope", "VARCHAR(80) DEFAULT 'gemini:FORGER'"),
        ("request_purpose", "VARCHAR(120)"),
    ],
    "knowledge_gaps": [
        ("cooldown_until", "DATETIME"),
    ],
}


def run_safe_migrations(connection: Connection, *, schema: str | None = None) -> List[str]:
    """
    Apply additive migrations and normalize legacy automatic decision labels.
    Returns list of applied migration descriptions.
    """
    applied: List[str] = []
    inspector = inspect(connection)
    is_pg = connection.dialect.name == "postgresql"
    quote = connection.dialect.identifier_preparer.quote_identifier
    existing_tables = set(inspector.get_table_names(schema=schema))
    for table_name, columns in ADDITIVE_COLUMN_MIGRATIONS.items():
        if table_name not in existing_tables:
            continue
        existing_cols = {c["name"] for c in inspector.get_columns(table_name, schema=schema)}
        table = quote(table_name)
        if schema is not None:
            table = f"{quote(schema)}.{table}"
        for col_name, col_ddl in columns:
            if col_name in existing_cols:
                continue
            if is_pg:
                col_ddl = col_ddl.replace("DATETIME", "TIMESTAMP").replace("BOOLEAN DEFAULT 0", "BOOLEAN DEFAULT FALSE")
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {quote(col_name)} {col_ddl}"))
            msg = f"{table_name}.{col_name}"
            applied.append(msg)
            logger.info(f"Applied additive schema migration: {msg}")
    for name, column in (
        ("extracted_entities", "review_status"),
        ("extracted_relationships", "review_status"),
        ("extracted_properties", "review_status"),
        ("mathematical_models", "review_status"),
        ("evidence_records", "human_review_status"),
    ):
        if name not in existing_tables or column not in {
            field["name"] for field in inspector.get_columns(name, schema=schema)
        }:
            continue
        table = f"{quote(schema)}.{quote(name)}" if schema is not None else quote(name)
        status = quote(column)
        result = connection.execute(text(
            f"UPDATE {table} SET {status} = :decision WHERE {status} IN ('WITHHELD')"
        ), {"decision": "INSUFFICIENT_EVIDENCE"})
        if result.rowcount > 0:
            applied.append(f"{name}: {result.rowcount} legacy evidence decisions normalized")
    return applied

