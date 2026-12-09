# Teammate Local Setup Report

**Date:** 9 December 2026  
**Project Root:** `c:\Users\HP\Documents\CR_EDI`  
**Python Environment:** `c:\Users\HP\Documents\CR_EDI\.venv\Scripts\python.exe` (Python 3.11.9)  
**GPU / Drives:** NVIDIA GeForce RTX 3050 Laptop GPU (4 GB VRAM) + AMD Radeon(TM) Graphics; `C:` 70.24 GB free, `D:` 292.87 GB free

---

## 1. Environment & Ollama Setup

- **`.env` Configuration:** Backed up previous `.env` to `.env.bak` and configured `.env` from `.env.local-ollama.example` with:
  - `CONVERSATIONAL_AGENT_PROVIDER=ollama`
  - `BACKGROUND_AGENT_PROVIDER=ollama`
  - `OLLAMA_ENABLED=true`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`
  - `OLLAMA_CHAT_MODEL=qwen2.5:1.5b`, `OLLAMA_PRIMARY_MODEL=qwen3:4b`, `OLLAMA_LIGHT_MODEL=qwen2.5:1.5b` (using `qwen2.5:1.5b` for chat because Ollama GPU discovery hit `0xc0000005` on this machine and runs on CPU)
  - `BACKGROUND_AUTO_START=false` (safe manual control)
  - `GOOGLE_DRIVE_ARCHIVE_ENABLED=false` (local-only disk mode)
  - `REQUIRE_HUMAN_APPROVAL=true`, `ALLOW_UNVERIFIED_GRAPH_WRITES=false`
- **Ollama Environment Variables (User scope):**
  - `OLLAMA_MODELS=D:\Ollama_Models`
  - `OLLAMA_NO_CLOUD=1`
  - `OLLAMA_HOST=127.0.0.1:11434`
- **Ollama Version & Models:**
  - `ollama` client/server v0.40.19 running on `http://127.0.0.1:11434`
  - `qwen2.5:1.5b` (`65ec06548149`, 986 MB) — installed and verified via `/api/generate` JSON smoke test (`Gallium nitride` / `high critical electric field`).
  - `qwen3:4b` (`359d7dd4bcda`, 2.5 GB) — installed into `D:\Ollama_Models` and verified via `/api/generate` JSON smoke test (`Gallium nitride` / `high critical electric field`).

---

## 2. Database & Knowledge Graph Status

- Restored from `backups/chainreaction_pre_m2_backup.db` and merged reviewed Student 2 records (`scripts/seed_reviewed_snapshot.py`):
  - `PRAGMA integrity_check`: `ok`
  - `extracted_entities`: `494` (`24` `APPROVED`)
  - `extracted_relationships`: `257` (`27` `APPROVED`)
  - `extracted_properties`: `137`
  - `mathematical_models`: `78`
  - `evidence_records`: `447`
  - `documents`: `157`
  - `open_gaps`: `17`
  - `knowledge_graph`: `24` nodes, `26` edges

---

## 3. Application, API & Reasoning Verification

- **FastAPI Server:** Running on `http://127.0.0.1:8000` (`task-385`).
- **Health Checks:**
  - `GET /api/v1/overview`: `200 OK`, `chat.provider = "ollama"`, `chat.ready = true`, `blockers = []`, `orchestrator.mode = "STOPPED"`, `storage.archive_enabled = false`.
  - `GET /api/v1/agents/status`: `200 OK`, `background_provider = "ollama"`, `cycle_running = false`.
  - `POST /api/v1/chat/message`: `status = OK`, `provider = "ollama"`, `model = "qwen2.5:1.5b"` (substantive grounded reply returned).
  - `POST /api/v1/reasoning/synthetic-demo/forward`: `status = completed`, `epistemic_status = supported_conditional`, `fixture_only = true`.
  - `POST /api/v1/reasoning/synthetic-demo/backward`: `status = completed`, `epistemic_status = supported_conditional`, `fixture_only = true`.
- **CLI Exports:**
  - `scripts/run_reasoning_eval.py --direction forward --fixture` → `docs/examples/synthetic_forward_export.json` (`completed`, `supported_conditional`).
  - `scripts/run_reasoning_eval.py --direction backward --fixture` → `docs/examples/synthetic_backward_export.json` (`completed`, `supported_conditional`).

---

## 4. Automated Test Results

- **Batch 1** (`test_reasoning_acceptance_t01_t32.py`, `test_graph_and_reasoning.py`, `test_validation_engine.py`, `test_config_and_security.py`, `test_jobs_and_api.py`, `test_innovation_engine.py`, `test_document_pipeline.py`, `tests/evaluation`): **79 passed in 6.38s**.
- **Batch 2** (`test_agents_and_orchestrator.py`, `test_quota_recovery_and_simulation.py`, `test_cloud_ollama_drive_cleanup.py`, `test_extraction_and_gemini.py`, `test_local_ollama_dual_ai.py`, `test_provider_gateway_and_quotas.py`, `test_sources_and_adapters.py`, `test_storage_and_backups.py`): **33 passed in 24.42s**.
- **Combined Offline Total:** **112 passed, 0 failed, 0 deselected**.

---

## 5. Remaining Notes

1. `qwen3:4b` is still finishing its download into `D:\Ollama_Models` (`task-343`); once complete, `POST /api/v1/chat/message` and controlled 1-cycle Forger runs will use `qwen3:4b` automatically (or `qwen2.5:1.5b` can be used immediately).
2. Live network source integration (`tests/test_live_sources_integration.py`) and external expert review (`docs/expert_review_summary.md`) remain separate from offline regression verification.
