# ChainReaction of Innovation Platform

**Official Title:** ChainReaction of Innovation: Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation

An autonomous, local-first engineering intelligence platform built on **FastAPI**, **SQLite (WAL)**, **NetworkX**, **SymPy**, **Google Gemini API** (Conversational AI), and **Groq API** (`openai/gpt-oss-120b` / `openai/gpt-oss-20b` for coordinated background research agents).

## Key Capabilities

- **Six-Layer Engineering Knowledge Representation:** `Product` -> `Subsystem` -> `Component` -> `Material` -> `Physical/Chemical Principle` -> `Mathematical Model` with 23 controlled predicates and human-approval gating.
- **Central AI Provider Gateway & Persistent Quotas:** Fail-closed readiness (`LIVE_AI_ENABLED=false`, `FREE_TIER_CONFIRMED=false`, `ALLOW_PAID_FALLBACK=false`), atomic SQLite-persisted RPM/RPD/TPM/TPD reservations, safety reserves, exponential backoff, and circuit breakers.
- **Forger/OpenClaw-Inspired Multi-Agent System:** 9 coordinated logical agents (`MasterOrchestrator`, `KnowledgeGapDiscoveryAgent`, `ResearchPlanningAgent`, `SourceDiscoveryAgent`, `DocumentCollectionAgent`, `KnowledgeExtractionAgent`, `KnowledgeValidationAgent`, `DatabaseIntegrationAgent`, `MonitoringAgent`) sharing one Groq key.
- **Gemini Conversational AI Agent:** 13 allowlisted backend tools over the approved six-layer knowledge graph, evidence records, forward/backward reasoning, SymPy math evaluation, and offline deterministic fallback.
- **Five Universal Source Categories (15 Adapters):** Research papers, patents, datasheets, government/engineering reports, and scientific/material databases with SSRF protection and SHA-256 deduplication.
- **Google Drive Sync-Folder Archiving & Consistent SQLite Backups:** Keeps live DB local while staging snapshots and artifacts safely.

## Quick Start (Windows PowerShell)

```powershell
cd E:\ChainReaction_Innovation_Platform
.\scripts\setup.ps1
.\scripts\check_configuration.ps1
.\scripts\run_tests.ps1
.\scripts\start.ps1
```

Open `http://127.0.0.1:8000`.

## Documentation Index

- `docs/FINAL_HANDOVER.md` — Complete technical handover, feature classification, and next steps
- `docs/EXISTING_SYSTEM_AUDIT.md` — Phase 0 baseline audit
- `docs/API_CONFIGURATION.md` — Gemini & Groq credential and quota configuration
- `docs/QUOTA_MANAGEMENT.md` — Persistent atomic quota & circuit breaker design
- `docs/AGENT_ARCHITECTURE.md` — Multi-agent workflow & roles
- `docs/GOOGLE_DRIVE_SETUP.md` — Google Drive archiving & DB backup guide
- `docs/USER_GUIDE.md` & `docs/PRESENTATION_GUIDE.md` — Daily usage & offline demo guide
- `docs/TEST_REPORT.md` — Automated test results (46 passed)
