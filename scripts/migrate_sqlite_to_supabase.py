"""Controlled, idempotent SQLite-to-Supabase PostgreSQL migration utility.

Migrates only structured engineering knowledge, scientific evidence, provenance,
review history, research memory, and required operational metadata.
Never migrates source document binaries, Google Drive files, or stale worker PIDs.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

MIGRATION_ORDER: List[Tuple[str, str]] = [
    ("source_registry", "id"),
    ("engineering_domains", "id"),
    ("system_control_state", "key"),
    ("documents", "id"),
    ("processing_jobs", "id"),
    ("extracted_entities", "id"),
    ("extracted_properties", "id"),
    ("extracted_relationships", "id"),
    ("mathematical_models", "id"),
    ("evidence_records", "id"),
    ("review_history", "id"),
    ("knowledge_gaps", "id"),
    ("discovered_technologies", "id"),
    ("research_history", "id"),
    ("innovation_opportunities", "id"),
    ("innovation_reports", "id"),
    ("chat_sessions", "id"),
    ("chat_messages", "id"),
    ("audit_logs", "id"),
    ("archive_records", "id"),
    ("database_backups", "id"),
    ("extraction_cache", "cache_key"),
    ("ai_provider_states", "provider"),
    ("ai_quota_usage_windows", "id"),
    ("ai_quota_reservations", "id"),
    ("ai_request_logs", "id"),
]

BOOLEAN_COLUMNS = {
    "free_tier",
    "is_heuristic_generated",
    "enabled",
    "is_replay_saved",
    "source_review_released",
}


def _sanitize_row(table: str, row: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize SQLite values for PostgreSQL and strip legacy Google Drive / local paths."""
    cleaned = dict(row)
    for col in BOOLEAN_COLUMNS:
        if col in cleaned and cleaned[col] is not None:
            cleaned[col] = bool(cleaned[col])

    if table == "documents":
        cleaned["file_path"] = None
        cleaned["full_text_path"] = None
        cleaned["archive_path"] = None
        cleaned["archive_status"] = "LEGACY_SOURCE_METADATA"
        cleaned["lifecycle_status"] = "LEGACY_MIGRATED"
        cleaned.setdefault("source_review_released", False)
        cleaned.setdefault("cleanup_attempts", 0)

    elif table == "processing_jobs":
        cleaned["worker_id"] = None
        cleaned["lease_expires_at"] = None
        if cleaned.get("status") == "RUNNING":
            cleaned["status"] = "PENDING"
            cleaned["error_message"] = (
                (cleaned.get("error_message") or "")
                + " [Reset from RUNNING during SQLite->Supabase migration]"
            ).strip()

    elif table == "archive_records":
        cleaned["archive_full_path"] = None
        cleaned["local_path"] = Path(str(cleaned.get("local_path") or "")).name or "legacy_artifact"
        cleaned["status"] = "LEGACY_ARCHIVED"

    elif table == "database_backups":
        cleaned["archive_path"] = None
        cleaned["archive_status"] = "LEGACY_LOCAL_ONLY"

    return cleaned


def run_migration(
    source_db: Path,
    target_url: Optional[str],
    dry_run: bool = True,
    batch_size: int = 200,
    schema: str = "chainreaction",
) -> Dict[str, Any]:
    if not source_db.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {source_db}")

    src = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    src_tables = {
        r[0]
        for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }

    report: Dict[str, Any] = {
        "source_db": str(source_db),
        "dry_run": dry_run,
        "schema": schema,
        "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "tables": [],
        "errors": [],
    }

    pg_conn = None
    if not dry_run:
        if not target_url:
            raise ValueError("DATABASE_URL / --target-url is required for non-dry-run migration.")
        import psycopg

        pg_url = target_url.replace("postgresql+psycopg://", "postgresql://", 1)
        pg_conn = psycopg.connect(pg_url, connect_timeout=15)

    try:
        for table, pk_col in MIGRATION_ORDER:
            if table not in src_tables:
                report["tables"].append(
                    {
                        "table": table,
                        "source_count": 0,
                        "inserted_count": 0,
                        "destination_count": 0 if not dry_run else None,
                        "status": "SKIPPED_MISSING_IN_SOURCE",
                    }
                )
                continue

            rows = [dict(r) for r in src.execute(f'SELECT * FROM "{table}"').fetchall()]
            source_count = len(rows)
            sanitized = [_sanitize_row(table, r) for r in rows]

            if dry_run:
                report["tables"].append(
                    {
                        "table": table,
                        "source_count": source_count,
                        "inserted_count": 0,
                        "destination_count": None,
                        "status": "DRY_RUN_READY",
                    }
                )
                continue

            assert pg_conn is not None
            inserted = 0
            with pg_conn.cursor() as cur:
                # Inspect destination columns so we only insert matching columns
                cur.execute(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    """,
                    (schema, table),
                )
                dest_cols = {r[0] for r in cur.fetchall()}

                if sanitized:
                    cols = [c for c in sanitized[0].keys() if c in dest_cols]
                    col_list = ", ".join(f'"{c}"' for c in cols)
                    placeholders = ", ".join(["%s"] * len(cols))
                    sql = (
                        f'INSERT INTO "{schema}"."{table}" ({col_list}) '
                        f'VALUES ({placeholders}) '
                        f'ON CONFLICT ("{pk_col}") DO NOTHING'
                    )
                    for i in range(0, len(sanitized), batch_size):
                        batch = sanitized[i : i + batch_size]
                        values = [tuple(item.get(c) for c in cols) for item in batch]
                        cur.executemany(sql, values)
                        inserted += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0

                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
                dest_count = cur.fetchone()[0]
            pg_conn.commit()

            status = "VERIFIED" if dest_count >= source_count else "COUNT_MISMATCH"
            report["tables"].append(
                {
                    "table": table,
                    "source_count": source_count,
                    "inserted_count": inserted,
                    "destination_count": dest_count,
                    "status": status,
                }
            )

        if not dry_run and pg_conn is not None:
            with pg_conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE "{schema}".graph_revisions
                    SET
                        approved_entities_count = (SELECT COUNT(*) FROM "{schema}".extracted_entities WHERE review_status = 'APPROVED'),
                        approved_relationships_count = (SELECT COUNT(*) FROM "{schema}".extracted_relationships WHERE review_status = 'APPROVED'),
                        approved_properties_count = (SELECT COUNT(*) FROM "{schema}".extracted_properties WHERE review_status = 'APPROVED'),
                        approved_models_count = (SELECT COUNT(*) FROM "{schema}".mathematical_models WHERE review_status = 'APPROVED'),
                        updated_at = CURRENT_TIMESTAMP,
                        updated_by = 'sqlite_migration_script'
                    WHERE id = 1
                    """
                )
            pg_conn.commit()
    finally:
        src.close()
        if pg_conn is not None:
            pg_conn.close()

    report["completed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate ChainReaction SQLite knowledge to Supabase PostgreSQL.")
    parser.add_argument(
        "--source-db",
        default="backups/supabase_migration_pre/chainreaction_pre_supabase.db",
        help="Path to verified SQLite snapshot.",
    )
    parser.add_argument(
        "--target-url",
        default=os.getenv("DATABASE_URL"),
        help="PostgreSQL connection URL (defaults to DATABASE_URL env).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Inspect and plan without writing to PostgreSQL.")
    parser.add_argument("--batch-size", type=int, default=200)
    args = parser.parse_args()

    res = run_migration(
        source_db=Path(args.source_db),
        target_url=args.target_url,
        dry_run=args.dry_run,
        batch_size=args.batch_size,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
