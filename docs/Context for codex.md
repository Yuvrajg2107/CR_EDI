# Project Context & Current Progress Handover (Context for Codex)

**Project:** ChainReaction of Innovation: Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation  
**Workspace:** `E:\ChainReaction_Innovation_Platform`  
**OS / Runtime:** Windows 11, Python `3.12.10` (`D:\Python\Python312\python.exe`)  
**Last Updated:** 2026-12-01  

---

## 1. Purpose & Non-Negotiable Architectural Decisions

This is an existing, ongoing local-first FastAPI + SQLite + NetworkX engineering intelligence platform. Do **not** restart from scratch, introduce local LLMs (Ollama/LM Studio), fine-tuning (LoRA/QLoRA), paid APIs, Redis/Celery, Kubernetes, or automatic paid-model fallback.

| Component | Finalized Implementation |
|---|---|
| **Backend & Web UI** | Python FastAPI (`app/main.py`, `app/api/routes.py`) serving a 14-tab SPA (`app/web/index.html`) on `127.0.0.1:8000` |
| **Conversational AI Agent** | Google Gemini API via `google-genai` SDK (`gemini-4-hydrogen`, alternative `gemini-3.8-flash`) |
| **Background Autonomous Agents** | Groq API via `groq` SDK (`openai/gpt-oss-120b` primary, `openai/gpt-oss-20b` lightweight) |
| **Agent Architecture** | Forger/OpenClaw-inspired 9 coordinated logical roles (`app/agents/`) sharing **one** Groq API key |
| **Quota Governance** | Persistent SQLite-backed atomic reservation & circuit breakers (`app/ai/quota_manager.py`) |
| **Knowledge Representation** | Six-Layer Engineering Graph (`Product` → `Subsystem` → `Component` → `Material` → `Physical/Chemical Principle` → `Mathematical Model`) + 23 controlled predicates |
| **Database** | Local SQLite WAL (`E:\ChainReaction_Innovation_Platform\chainreaction.db`) — **keep outside Google Drive sync folders** |
| **Long-Term Archive** | Google Drive for Desktop sync folder (`G:\My Drive\ChainReaction_Innovation_Storage`) via `app/storage/archive_manager.py` (no OAuth/Drive API) |

---

## 2. What Has Been Completed (Phases 0–19 + Post-Setup Drive Fix)

All 20 implementation phases and a follow-up Google Drive auto-archiving fix have been completed and verified:

1. **Phase 0 Backup & Audit:**
   - Consistent baseline SQLite backup saved at `backups/phase0_baseline/chainreaction_phase0.db` (`82` documents, `integrity_check=ok`) and source zip at `backups/phase0_baseline/source_phase0.zip`.
   - Full audit documented in `docs/EXISTING_SYSTEM_AUDIT.md`.
2. **Configuration, Security & Secrets (`app/core/config.py`, `app/core/security.py`, `app/core/logging_config.py`, `.env.example`, `.gitignore`):**
   - Fail-closed readiness (`evaluate_provider_readiness`): requires API key + `LIVE_AI_ENABLED=true` + `FREE_TIER_CONFIRMED=true` + positive RPM/RPD quota limits.
   - Secret redaction in logs (`SafeFormatter` -> `storage/logs/chainreaction.log`), prompt-injection sanitization, path traversal protection (`safe_file_path`), and SSRF validation (`validate_public_http_url`).
3. **Central AI Provider Gateway & Persistent Quotas (`app/ai/`):**
   - `CentralAIGateway` (`app/ai/gateway.py`) with `GeminiProviderAdapter`, `GroqProviderAdapter`, and `MockAIProviderAdapter`.
   - `PersistentQuotaManager` (`app/ai/quota_manager.py`) using `ai_quota_reservations`, `ai_quota_usage_windows`, `ai_provider_states`, and `ai_request_logs`. Enforces `API_QUOTA_SAFETY_RESERVE_PERCENT=20`, rolling 60s RPM/TPM, rolling 24h RPD/TPD, exponential backoff with jitter on transient errors only, and immediate circuit break on `AUTH_ERROR`.
   - Refactored `app/extraction/gemini_client.py` to route through `ai_gateway` without silently promoting heuristic output.
4. **Persistent Job Orchestrator & 9 Coordinated Agents (`app/jobs/`, `app/agents/`):**
   - `PersistentJobQueue` (`app/jobs/queue.py`) with leases, heartbeats, checkpoints, `dedup_key`, stale-job recovery on startup, and `pause`/`resume`/`retry`/`cancel`.
   - Agents: `MasterOrchestrator`, `KnowledgeGapDiscoveryAgent`, `ResearchPlanningAgent`, `SourceDiscoveryAgent`, `DocumentCollectionAgent`, `KnowledgeExtractionAgent` (bounded chunking preserving `--- PAGE N ---`), `KnowledgeValidationAgent`, `DatabaseIntegrationAgent`, `MonitoringAgent`, plus `ConversationalEngineeringAgent` (13 allowlisted backend tools + persistent `chat_sessions`/`chat_messages` + offline deterministic fallback).
5. **Source Adapters & Document Pipeline (`app/sources/`, `app/document_processing/`):**
   - 15 adapters across 5 universal categories + `SourceRegistry.get_capability_registry()`. Removed synthetic/fabricated fallbacks in `datasheet_finder.py`, `nist_reports.py`, `wipo_patentscope.py`, and `materials_project.py`.
   - `DocumentPipeline` enforces SSRF checks, `%PDF-` header validation, SHA-256 deduplication, and full-text caching (`storage/cache/*_fulltext.txt`).
6. **Six-Layer Graph, Data Quality Quarantine, Reasoning & Reports:**
   - Fixed `app/main.py` startup bug (now uses `lifespan` and always synchronizes `APPROVED` records into `KnowledgeGraphManager`).
   - Phase 10 reversible quarantine (`app/validation/data_quality.py`): flagged `252` legacy generic heuristic `evidence_records` and isolated unapproved legacy `VERIFIED` records (`96` entities, `196` relationships, `56` models) into `NEEDS_REVIEW` without deleting rows.
   - Directed causal `ForwardImpactEngine`, no-hardcoded-fallback `BackwardConstraintEngine`, `SymPy`-based `SafeMathReasoningEngine` (`app/reasoning/math_engine.py`, with explicit `Symbol` locals so `I` is current, not $\sqrt{-1}$), graph-driven `InnovationDiscoveryEngine`, and 11-section `InnovationReportGenerator` (`app/reports/report_generator.py`).
7. **Google Drive Auto-Archiving & Backups (`app/storage/`):**
   - Fixed double-nesting in `ArchiveManager.get_drive_root()` when `GOOGLE_DRIVE_ARCHIVE_PATH` already ends with `ChainReaction_Innovation_Storage`.
   - Integrated automatic, quota-independent archiving into `DocumentPipeline.download_and_store()` (both new & duplicate-reused paths), `DocumentCollectionAgent`, `run_discovery_and_extraction_job()` (runs before extraction so `WAITING_FOR_QUOTA` does not block archiving), `MasterOrchestrator`, and startup `CR-ArchiveRecovery` thread in `app/main.py`.
   - `DatabaseBackupService` uses `sqlite3.Connection.backup()` + `PRAGMA integrity_check` to save snapshots locally (`backups/db/`) and stage copies to `07_Database_Backups/`.
8. **Frontend & Operational Scripts (`app/web/index.html`, `scripts/*.ps1`):**
   - 14-tab UI with `escapeHtml()` XSS protection.
   - PowerShell scripts: `setup.ps1`, `start.ps1`, `stop.ps1` (fixed to only match `python` processes running `run.py` or `uvicorn app.main:app`), `run_tests.ps1`, `backup_database.ps1`, `check_configuration.ps1`, `smoke_test_live.ps1`.

---

## 3. Current Environment, Database & Verification State

### Current `.env` Configuration (User-Configured — Do Not Overwrite or Print Secrets)
- `LIVE_AI_ENABLED=true`, `FREE_TIER_CONFIRMED=true`, `ALLOW_PAID_FALLBACK=false`
- `GEMINI_API_KEY` set (`gemini-4-hydrogen`, `rpm=5`, `rpd=20`, `tpm=250000`, `tpd=500000`)
- `GROQ_API_KEY` set (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`, `rpm=20`, `rpd=800`, `tpm=6000`, `tpd=160000`)
- `BACKGROUND_AGENTS_ENABLED=true`, `BACKGROUND_AUTO_START=false`
- `GOOGLE_DRIVE_ARCHIVE_ENABLED=true`, `GOOGLE_DRIVE_ARCHIVE_PATH=G:/My Drive/ChainReaction_Innovation_Storage`

### Live SQLite Database Counts (`chainreaction.db` as of 2026-12-01 17:45)
- `documents`: **97** (`20` `DOWNLOADED` with existing local files, `40` legacy `DOWNLOADED` rows with `file_path=None`, `37` `METADATA_ONLY`)
- `extracted_entities`: **373** (`13` `APPROVED` baseline + staged/pending/quarantined)
- `extracted_relationships`: **209** (`13` `APPROVED` baseline)
- `mathematical_models`: **58** (`2` `APPROVED` baseline)
- `evidence_records`: **254**
- `knowledge_gaps`: **15**
- `processing_jobs`: **7**
- `archive_records`: **30** (`20` source documents + `10` extracted full-text files, all `STAGED_IN_SYNC_FOLDER` in `G:\My Drive\ChainReaction_Innovation_Storage`, `0` failed, `0` pending)
- `ai_request_logs`: **9** (both Groq and Gemini live smoke tests passed)
- `chat_sessions`: **2**
- `innovation_reports`: **0**

### Automated Test Suite Status
- Command: `D:\Python\Python312\python.exe -m pytest -v --ignore=tests/test_live_sources_integration.py`
- Result: **46 passed in 15.25s** (0 failures).
- `tests/conftest.py` forces `LIVE_AI_ENABLED=False` and `FREE_TIER_CONFIRMED=False` during `pytest` so tests never spend live API tokens even when `.env` has live mode enabled.

### Current Server Process State
- The background server (`run.py`) was stopped by a host/IDE server restart shortly before this file was written (port `8000` is currently free). Start it again with `.\scripts\start.ps1` or `D:\Python\Python312\python.exe run.py`.

---

## 4. Known Operational Notes & Immediate Next Actions for Codex

1. **Start the Server if Needed:** Run `D:\Python\Python312\python.exe run.py` (or `.\scripts\start.ps1`) to bring `http://127.0.0.1:8000` back up.
2. **Groq TPM Pacing (`GROQ_TOKENS_PER_MINUTE=6000` → `4800` effective):**
   - During live discovery/extraction (`job 72e14c9c...`), two extraction calls within 60 seconds hit the `4,800` effective TPM cap and cleanly deferred the job to `WAITING_FOR_QUOTA`.
   - If the user wants smoother continuous extraction under a `6,000` TPM cap, consider pacing extraction chunks in `KnowledgeExtractionAgent` / `run_discovery_and_extraction_job` (e.g., smaller `max_chunk_chars` or brief inter-chunk delay / respecting `retry_after_seconds`), or retrying `WAITING_FOR_QUOTA` jobs automatically when `next_eligible_at` passes via a lightweight periodic dispatcher tick.
3. **Gemini Reasoning Latency:** `gemini-4-hydrogen` is a reasoning model (~196s on minimal smoke test); `gemini-3.8-flash` is configured as `GEMINI_ALTERNATIVE_MODEL` if faster interactive chat is desired.
4. **Human Review Queue & Reports:** Staged candidates in **Review Queue** await human approval before entering the `APPROVED` 6-layer graph, and `innovation_reports` currently has `0` saved reports ready to be generated/tested via UI or `POST /api/v1/reports/generate`.
5. **Regular Backups:** `.\scripts\backup_database.ps1` creates verified SQLite snapshots in `backups/db/` and stages them to `07_Database_Backups/`.

---

## 5. Key Documentation Files in `docs/`

- `docs/FINAL_HANDOVER.md` — Complete technical handover & API endpoint list
- `docs/EXISTING_SYSTEM_AUDIT.md` — Phase 0 baseline audit
- `docs/IMPLEMENTATION_PROGRESS.md` — Phase-by-phase completion log
- `docs/SYSTEM_ARCHITECTURE.md` & `docs/AGENT_ARCHITECTURE.md` — System and 9-agent design
- `docs/API_CONFIGURATION.md` & `docs/QUOTA_MANAGEMENT.md` — Provider config & quota governance
- `docs/DATABASE_SCHEMA.md` & `docs/ENGINEERING_KNOWLEDGE_SCHEMA.md` — 22 tables & 6-layer schema
- `docs/GOOGLE_DRIVE_SETUP.md`, `docs/USER_GUIDE.md`, `docs/TEST_REPORT.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/PRESENTATION_GUIDE.md`

