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

## Supabase verification on 9 December 2026

The protected pre-migration SQLite snapshot passed `PRAGMA quick_check` when opened read-only. A primary-key comparison against Supabase's private `chainreaction` schema found every snapshot record across all 21 populated tables in the migration manifest. The entity, relationship, property, model, and evidence review or validation states matched their snapshot counterparts. No repeat import was needed.

| Table | SQLite snapshot | Supabase | Records marked approved in Supabase |
| --- | ---: | ---: | ---: |
| Documents | 160 | 161 | |
| Entities | 494 | 494 | 24 |
| Relationships | 257 | 257 | 27 |
| Properties | 137 | 137 | 0 |
| Mathematical models | 78 | 78 | 5 |
| Evidence records | 447 | 447 | 7 human-reviewed |

The relationship and model approval labels were preserved. Every one of the 27 approved relationships and five approved models lacks a linked source document and evidence record. These records cannot support an evidence-grounded finding until a reviewer verifies and links the source evidence.

The private temporary Storage bucket contained zero objects. Supabase retained 160 legacy document metadata rows and one document row marked `TEMP_DOCUMENT_DELETED`. The read-only inspection verified the current state of the bucket and the stored lifecycle status.

The private schema's 30 tables had row-level security enabled, and database checks confirmed that the browser-facing roles lacked schema usage and table read privileges. Migration `20261209073808` (`004_restrict_rls_trigger_execute`) revoked browser-facing access to the RLS event-trigger function while preserving its enabled trigger and service-role grant. The two corresponding advisory warnings cleared. The remaining security advisories were informational RLS checks for tables with no client policies. [Supabase database advisors](https://supabase.com/docs/guides/observability/advisors)
