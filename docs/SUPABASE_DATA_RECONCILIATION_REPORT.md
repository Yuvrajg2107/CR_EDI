# Supabase Migration — Data Reconciliation Report

## 1. Reconciliation Method

Primary-key set comparison was executed across all structured knowledge tables (`documents`, `extracted_entities`, `extracted_properties`, `extracted_relationships`, `mathematical_models`, `evidence_records`, `knowledge_gaps`, `discovered_technologies`, `research_history`) comparing `backups/supabase_migration_pre/chainreaction_pre_supabase.db` against all five historical backups in `backups/`.

## 2. Findings

- **Missing records in live database vs. any backup**: `0` across all 9 core tables and all 5 backups (`{}`).
- **Conclusion**: `chainreaction.db` (snapshotted to `backups/supabase_migration_pre/chainreaction_pre_supabase.db`) is a strict superset of every historical backup in the workspace.
- **Primary-key / approval conflicts**: `0` unresolved conflicts.
- **Sanitization rules applied during migration**:
  - `documents`: `file_path`, `full_text_path`, and `archive_path` cleared (`NULL`); `archive_status` converted to `LEGACY_SOURCE_METADATA`; `lifecycle_status` set to `LEGACY_MIGRATED`. No local or Google Drive document binaries are uploaded.
  - `processing_jobs`: stale `worker_id` and `lease_expires_at` cleared; any `RUNNING` jobs reset to `PENDING` for safe recovery.
  - `archive_records`: `archive_full_path` cleared (`NULL`), `status` set to `LEGACY_ARCHIVED` for historical provenance only.
