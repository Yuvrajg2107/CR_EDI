# Cloud Migration Audit (Phase 0)

## 1. Pre-Migration Checkpoint
- **SQLite Backup:** `backups/cloud_migration_pre/chainreaction_pre_cloud_migration.db` (`PRAGMA integrity_check = ok`)
- **Record Counts at Checkpoint:** `110` documents, `378` extracted entities, `209` extracted relationships, `58` mathematical models.
- **Source Code Checkpoint:** `backups/cloud_migration_pre/source_pre_cloud_migration.zip` (`295,254` bytes, excludes `.env`, `chainreaction.db`, `storage/`, `logs/`).
- **Git Status:** Local Git `2.56.1` and GitHub CLI `2.106.0` installed on `master`; `gh auth login` and remote repository configuration pending user authentication.

## 2. Actual Implemented Functionality (Preserved)
- **FastAPI Backend & SPA Frontend:** `app/main.py`, `app/api/routes.py`, `app/web/index.html`.
- **Six-Layer Knowledge Graph & Reasoning:** `app/graph/manager.py`, `app/reasoning/forward_impact.py`, `app/reasoning/backward_constraint.py`, `app/reasoning/math_engine.py`, `app/reasoning/gap_detector.py`, `app/innovation/opportunity_engine.py`.
- **9 Forger Agent Roles:** `master_orchestrator.py`, `gap_discovery.py`, `research_planner.py`, `source_discovery.py`, `document_collector.py`, `knowledge_extractor.py`, `knowledge_validator.py`, `db_integrator.py`, `monitoring_agent.py` + `domain_manager.py`, `technology_discovery.py`, `conversational_agent.py`.
- **Persistent Job Queue & Quota Manager:** `app/jobs/queue.py`, `app/jobs/workers.py` (with chunk-level resume & `ExtractionCacheModel`), `app/ai/gateway.py`, `app/ai/quota_manager.py`.
- **5 Universal Source Categories:** `app/sources/category1_papers`..`category5_scientific`, `app/sources/universal_discovery.py`.
- **Windows Google Drive Desktop Archive:** `app/storage/archive_manager.py`, `app/storage/backup_service.py`.

## 3. ARM64 & Linux Compatibility Assessment
- **Python Dependencies (`requirements.txt`):** All 15 core packages (`fastapi`, `uvicorn`, `pydantic`, `sqlalchemy`, `httpx`, `google-genai`, `pypdf`, `networkx`, `sympy`, `numpy`, `neo4j`, `pytest`, `python-dotenv`) are pure Python or provide official `linux/arm64` wheels.
- **Hardcoded Windows Paths:** Zero hardcoded `G:\`, `E:\`, or `C:\` paths inside `app/`; all paths are driven by `app/core/config.py` (`Settings`). Windows scripts reside cleanly in `scripts/*.ps1`.
- **Additions Needed for Cloud:**
  - `app/providers/ollama_client.py` (self-hosted Ollama adapter for `qwen3:4b` & `qwen2.5:1.5b` bound to `127.0.0.1:11434`).
  - `app/storage/google_drive_client.py` + `scripts/authorize_google_drive.py` (Google Drive API OAuth 2.0 backend alongside existing Windows local/sync-folder backend).
  - `app/storage/cleanup_manager.py` (safe temporary data cleanup gated on verified remote upload & human-review preservation).
  - `infrastructure/` (OCI Always Free ARM64 preflight, provisioning, inspection, recovery).
  - `deploy/` (Ubuntu ARM64 bootstrap, Ollama install, systemd services, backup/restore, healthcheck).
  - `.github/workflows/forger-watchdog.yml` (external infrastructure watchdog).

## 4. Existing Data Integrity & Risk Assessment
- **Legacy Data State:** Preserved non-destructively; `REQUIRE_HUMAN_APPROVAL=true`, `ALLOW_UNVERIFIED_GRAPH_WRITES=false`, `ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE=false`.
- **SQLite Concurrency:** WAL mode + `timeout=30` already enabled in `app/database/session.py`; `active_scheduler_lease` prevents duplicate orchestrators.
- **Risks:** OCI `VM.Standard.A1.Flex` capacity in home region may require bounded retries across availability domains; Google Cloud OAuth Testing mode expires refresh tokens after 7 days unless Personal/Internal or Production mode is configured.

