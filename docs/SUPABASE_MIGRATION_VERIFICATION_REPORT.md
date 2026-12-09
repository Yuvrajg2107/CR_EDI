# Supabase Migration Verification Report

- **Source Snapshot**: `backups/supabase_migration_pre/chainreaction_pre_supabase.db`
- **Target Project**: `dlifauqfnpyxowjvtlry` (`ap-northeast-1`, Free Plan, PostgreSQL 17.12)
- **Target Schema**: `chainreaction` (30 tables, RLS enabled)
- **Status**: `VERIFIED` (0 errors across all 26 migrated tables)

## Migrated Table Counts

| Table | Source Count | Destination Count | Status |
| --- | ---: | ---: | --- |
| `source_registry` | 0 | 0 | VERIFIED |
| `engineering_domains` | 14 | 14 | VERIFIED |
| `system_control_state` | 2 | 2 | VERIFIED |
| `documents` | 160 | 160 | VERIFIED |
| `processing_jobs` | 37 | 37 | VERIFIED |
| `extracted_entities` | 494 | 494 | VERIFIED |
| `extracted_properties` | 137 | 137 | VERIFIED |
| `extracted_relationships` | 257 | 257 | VERIFIED |
| `mathematical_models` | 78 | 78 | VERIFIED |
| `evidence_records` | 447 | 447 | VERIFIED |
| `review_history` | 0 | 0 | VERIFIED |
| `knowledge_gaps` | 22 | 22 | VERIFIED |
| `discovered_technologies` | 5 | 5 | VERIFIED |
| `research_history` | 18 | 18 | VERIFIED |
| `innovation_opportunities` | 0 | 0 | VERIFIED |
| `innovation_reports` | 0 | 0 | VERIFIED |
| `chat_sessions` | 12 | 12 | VERIFIED |
| `chat_messages` | 25 | 25 | VERIFIED |
| `audit_logs` | 45 | 45 | VERIFIED |
| `archive_records` | 174 | 174 | VERIFIED |
| `database_backups` | 0 | 0 | VERIFIED |
| `extraction_cache` | 37 | 37 | VERIFIED |
| `ai_provider_states` | 5 | 5 | VERIFIED |
| `ai_quota_usage_windows` | 13 | 13 | VERIFIED |
| `ai_quota_reservations` | 117 | 117 | VERIFIED |
| `ai_request_logs` | 112 | 112 | VERIFIED |

## Preserved Approved Knowledge Counts

- `extracted_entities` (`APPROVED`): `24`
- `extracted_properties` (`APPROVED`): `0`
- `extracted_relationships` (`APPROVED`): `27`
- `mathematical_models` (`APPROVED`): `5`
- `evidence_records` (`APPROVED`): `7`

## Google Drive Non-Migration Confirmation

- Zero source PDFs, patents, datasheets, or Google Drive archive files were uploaded to Supabase Storage.
- All `documents` records were migrated with `archive_status = 'LEGACY_SOURCE_METADATA'` and `lifecycle_status = 'LEGACY_MIGRATED'`.
