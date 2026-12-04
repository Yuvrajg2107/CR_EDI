# Database Schema & Migrations

**Engine:** SQLite with WAL mode (`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`) in `chainreaction.db` (configured via `DATABASE_URL`).  
**Models:** `app/models/database.py`  
**Safe Additive Migrations:** `app/database/migrations.py` (`run_safe_migrations`)

## Tables (22 Total)

### Engineering Knowledge & Provenance
- `documents` — collected papers, patents, datasheets, reports, datasets (`checksum` SHA-256, `download_status`, `extraction_status`, `validation_status`, `archive_status`, `full_text_path`).
- `extracted_entities` — six-layer entities (`layer`, `normalized_name`, `review_status`, `extraction_method`, `extraction_model`, `approved_by`, `approved_at`).
- `extracted_properties` — quantitative/categorical entity properties with units and operating conditions.
- `extracted_relationships` — directed relationships with controlled predicates.
- `mathematical_models` — Layer 6 equations, notation, variables, units, assumptions, validity ranges.
- `evidence_records` — verbatim supporting passages, page/section refs, `evidence_category`, `validation_status`, `is_heuristic_generated`.
- `review_history` — audit trail of human `APPROVE` / `REJECT` / `EDIT` decisions.
- `knowledge_gaps` — persistent research gap hypotheses and bounded research plans.
- `innovation_opportunities` & `innovation_reports` — saved reports with frozen evidence snapshots.

### Orchestration, AI Quotas, Chat & Storage
- `processing_jobs` — persistent resumable jobs with `priority`, `current_stage`, `checkpoint_json`, `heartbeat_at`, `lease_expires_at`, `depends_on_job_id`, `dedup_key`.
- `system_control_state` — singleton orchestrator mode and research budget limits.
- `ai_quota_usage_windows`, `ai_quota_reservations`, `ai_provider_states`, `ai_request_logs`.
- `chat_sessions`, `chat_messages` — persistent conversational AI sessions and tool traces.
- `archive_records`, `database_backups` — Drive staging manifests and SQLite backup verification records.
- `source_registry`, `audit_logs`.

