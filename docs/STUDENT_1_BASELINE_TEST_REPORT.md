# Student 1 — Baseline Test Report (Milestone M1)

**Date:** 2026-12-08  
**Environment:** Windows 11, Python 3.12.10 (`D:\Python\Python312\python.exe`), `pytest==9.2.0`  
**Isolation:** `tests/conftest.py` sets `LIVE_AI_ENABLED=False`, `FREE_TIER_CONFIRMED=False`, `BACKGROUND_AGENTS_ENABLED=False`, `BACKGROUND_AUTO_START=False` on `config.settings`. Production `chainreaction.db` was **not** modified. `tests/test_live_sources_integration.py` was excluded (live network test).

---

## 1. Test Execution Summary

| Run | Command | Result | Notes |
|---|---|---|---|
| **Core Reasoning, Validation, Security, API, Innovation, Document Pipeline** | `python -m pytest -v --tb=short tests/test_graph_and_reasoning.py tests/test_validation_engine.py tests/test_config_and_security.py tests/test_jobs_and_api.py tests/test_innovation_engine.py tests/test_document_pipeline.py` | **29 passed** in 10.41s | 100% pass across all 6 core suites. |
| **Cloud/Ollama/Drive, Extraction, Local Dual AI, Provider Gateway** | `python -m pytest -v --tb=short tests/test_cloud_ollama_drive_cleanup.py tests/test_extraction_and_gemini.py tests/test_local_ollama_dual_ai.py tests/test_provider_gateway_and_quotas.py` | **16 passed, 1 failed** in 11.66s | Failure: `test_fail_closed_extraction_without_live_ai` (`ERROR` instead of `BLOCKED_CONFIG`; see §2). |
| **Sources & Adapters, Storage & Backups** | `python -m pytest -v --tb=short tests/test_sources_and_adapters.py tests/test_storage_and_backups.py` | **5 passed, 1 failed** in 8.04s | Failure: `test_conversational_agent_with_mocked_tools_and_offline_fallback` (`ERROR` instead of `BLOCKED_CONFIG`; see §2). |
| **Agents & Orchestrator (excluding hanging test)** | `python -m pytest -v --tb=short tests/test_agents_and_orchestrator.py -k "not test_end_to_end_autonomous_cycle_with_mocked_groq"` | **2 passed, 1 failed, 1 deselected** in 31.49s | Passed: `test_ssrf_url_blocking`, `test_stale_job_recovery_on_restart`. Failed: `test_domain_seeding_and_offline_non_ai_continuation` (Ollama routed under `.env`). Hung previously: `test_end_to_end_autonomous_cycle_with_mocked_groq`. |
| **Quota Recovery & Simulation (excluding 24h test)** | `python -m pytest -v --tb=short tests/test_quota_recovery_and_simulation.py -k "not test_simulated_24h_continuous_scheduler"` | **5 passed, 1 deselected** in 22.52s | Passed: `test_minute_and_daily_quota_recovery_with_simulated_clock`, `test_gemini_input_only_tpm_vs_groq_combined_tpm`, `test_chunk_resume_and_extraction_cache_prevents_duplicates`, `test_user_job_priority_and_queue_backpressure`, `test_no_duplicate_scheduler_lease`. `test_simulated_24h_continuous_scheduler` hung >12m in earlier run. |
| **Live Sources Integration** | `tests/test_live_sources_integration.py` | **Skipped / Excluded** | Excluded to keep baseline tests offline and deterministic. |

**Totals Observed:** **57 passed**, **3 failed**, **2 confirmed hanging tests deselected (`test_end_to_end_autonomous_cycle_with_mocked_groq`, `test_simulated_24h_continuous_scheduler`)**, and **1 live-network file excluded**.

---

## 2. Root Cause of Baseline Failures & Stalls

1. **`.env` Local Ollama Leakage into Offline Tests (3 failures):**
   - `tests/conftest.py` overrides `LIVE_AI_ENABLED=False` and `FREE_TIER_CONFIRMED=False`, **but does not override** `CONVERSATIONAL_AGENT_PROVIDER`, `BACKGROUND_AGENT_PROVIDER`, or `OLLAMA_ENABLED` from the active `.env` (which sets both providers to `ollama`).
   - Consequently, `test_fail_closed_extraction_without_live_ai`, `test_conversational_agent_with_mocked_tools_and_offline_fallback`, and `test_domain_seeding_and_offline_non_ai_continuation` route to local Ollama (`127.0.0.1:11434`) with test model names (e.g. `gemini-4-hydrogen`), receiving `HTTP 404` -> `status="ERROR"` instead of `"BLOCKED_CONFIG"`.
2. **Hanging Async/Worker Tests (2 tests + 1 stalled):**
   - `test_end_to_end_autonomous_cycle_with_mocked_groq` and `test_simulated_24h_continuous_scheduler` (and `test_chunk_resume_and_extraction_cache_prevents_duplicates`) stalled without completing within reasonable offline test bounds.

---

## 3. Core Reasoning Baseline Verification

All 6 tests in `tests/test_graph_and_reasoning.py` passed (`test_graph_manager_subgraph`, `test_forward_impact_reasoning`, `test_backward_constraint_reasoning`, `test_backward_missing_product_returns_empty_not_hardcoded`, `test_safe_math_calculation`, `test_gap_detector`), confirming the qualitative six-layer graph, approval gating, and basic SymPy `evaluate_model` work as designed before M2 changes.

## 4. Live Application Health Check

- Verified `GET http://127.0.0.1:8000/api/v1/overview` returns HTTP 200 with:
  - `knowledge_graph`: `total_nodes=13`, `total_edges=13`
  - `extracted_knowledge`: `entities=483`, `properties=137`, `relationships=243`, `mathematical_models=75`, `pending_reviews=470`, `approved_records=13`, `open_gaps=12`
  - `ai_diagnostics`: `conversational_provider="ollama"`, `background_provider="ollama"`, `qwen3:4b` ready.
