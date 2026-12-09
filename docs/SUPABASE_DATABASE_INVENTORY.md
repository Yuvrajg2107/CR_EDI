# Supabase Migration — SQLite Source Database Inventory

## 1. Active & Historical Database Candidates Inspected

| Database Path | File Size (Bytes) | Modified Time | Integrity Check | FK Errors | Documents | Entities (Approved) | Properties (Approved) | Relationships (Approved) | Math Models (Approved) | Evidence (Approved) | Latest Research Timestamp |
| --- | ---: | --- | --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| `backups/supabase_migration_pre/chainreaction_pre_supabase.db` (SQLite backup API snapshot of live `chainreaction.db` + WAL) | 2,326,528 | 2026-12-09 11:43:11 | `ok` | 0 | 160 | 494 (24) | 137 (0) | 257 (27) | 78 (5) | 447 (7) | 2026-12-09 05:36:27.526238 |
| `backups/chainreaction_pre_m2_backup.db` | 2,207,744 | 2026-12-08 22:19:21 | `ok` | 0 | 151 | 483 (13) | 137 (0) | 243 (13) | 75 (2) | 440 (0) | 2026-12-03 12:31:18.815646 |
| `backups/local_ollama_pre/chainreaction_pre_local_ollama.db` | 1,490,944 | 2026-12-08 22:19:21 | `ok` | 0 | 127 | 378 (13) | 6 (0) | 209 (13) | 58 (2) | 258 (0) | 2026-12-03 10:35:22.505398 |
| `backups/cloud_migration_pre/chainreaction_pre_cloud_migration.db` | 1,376,256 | 2026-12-08 22:19:21 | `ok` | 0 | 110 | 378 (13) | 6 (0) | 209 (13) | 58 (2) | 258 (0) | 2026-12-01 15:57:07.689472 |
| `backups/dual_gemini_pre/chainreaction_pre_dual_gemini.db` | 1,286,144 | 2026-12-08 22:19:21 | `ok` | 0 | 106 | 378 (13) | 6 (0) | 209 (13) | 58 (2) | 258 (0) | N/A |
| `backups/phase0_baseline/chainreaction_phase0.db` | 819,200 | 2026-12-08 22:19:21 | `ok` | 0 | 82 | 372 (13) | 0 (0) | 209 (13) | 58 (2) | 252 (0) | N/A |

## 2. Verified Pre-Migration Snapshot

- **Snapshot path**: `backups/supabase_migration_pre/chainreaction_pre_supabase.db`
- **SHA-256**: `07638b9354ff05db1aa06db313f934868cf0091b4d960fb9ddd835438a760401`
- **Creation method**: Python `sqlite3.Connection.backup()` API (includes committed WAL transactions safely without modifying or deleting `chainreaction.db-wal` / `chainreaction.db-shm`).
- **Additional counts in live snapshot**: `knowledge_gaps`: 22, `discovered_technologies`: 5, `research_history`: 18, `processing_jobs`: 37, `engineering_domains`: 14, `archive_records`: 174, `chat_sessions`: 12, `chat_messages`: 23, `audit_logs`: 45, `extraction_cache`: 37, `ai_request_logs`: 110, `ai_provider_states`: 5, `ai_quota_usage_windows`: 13, `ai_quota_reservations`: 115.
