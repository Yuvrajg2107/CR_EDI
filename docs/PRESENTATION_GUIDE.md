# Presentation & Semester Demo Guide

## 1. Zero-Failure Presentation Strategy

Even if Wi-Fi is unstable or an AI provider hits a rate limit during a live academic demo, the platform remains **100% demonstrable offline**:
- **Overview & 6-Layer Graph (`http://127.0.0.1:8000`):** Renders the human-approved 6-layer engineering graph from SQLite (`13` baseline approved nodes and `13` directed edges, plus any records you approve beforehand).
- **Forward Impact & Backward Constraint Reasoning:** Deterministic graph traversal + SymPy calculations (`app/reasoning/`) run locally with zero API calls.
- **Saved Reports (`Reports` tab):** Previously generated reports are persisted in `innovation_reports` and `storage/reports/*.html` for instant reopening and HTML download without new AI calls.
- **Conversational AI Offline Fallback:** If Gemini is offline or disabled, the chat tab transparently displays the provider status and performs local verified DB retrieval.

## 2. Evaluation Metrics Procedure (Post-Credential Setup)

After enabling live AI (`LIVE_AI_ENABLED=true`) and processing real human-reviewed engineering documents, evaluate system quality using database queries against `ai_request_logs`, `evidence_records`, `review_history`, and `processing_jobs`:
- **Human Approval Rate:** `APPROVED / (APPROVED + REJECTED)` from `review_history`.
- **Evidence Match Rate:** Percentage of `evidence_records` passing `EvidenceValidationEngine.passage_matches_source()` (`validation_status='VERIFIED_PASSAGE'`).
- **Token Consumption per Document:** Sum of `actual_input_tokens + actual_output_tokens` in `ai_request_logs` divided by extracted documents.
- **Job Completion & Recovery Rate:** `COMPLETED` vs `FAILED` / `WAITING_FOR_QUOTA` in `processing_jobs`.
- **Storage Growth & Deduplication:** `ArchiveManager.get_storage_usage()` and `documents` SHA-256 duplicate hits.

