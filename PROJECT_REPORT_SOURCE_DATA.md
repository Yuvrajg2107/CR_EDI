# ChainReaction of Innovation — Complete Project Report Source Data

> **Purpose of this document:** This file contains the complete, verified technical, architectural, functional, evaluation, and academic-compliance information for **ChainReaction of Innovation**, structured to match the VIT Pune **SY – EDI (Engineering Design and Innovation)** project report format (matching `SmartCELL_Project_Report_ (1).docx` and `SY-SEDA-07-Report-EDI-Multi LLM-final.docx`). An AI report generator can use this file directly to produce the final `.docx` report without inventing any technical details.

---

## 0. Report Metadata & Front-Matter Placeholders

* **Project Title:** ChainReaction of Innovation — Evidence-Backed Scientific & Engineering Intelligence Platform
* **Software Version:** `3.0.0` (verified in `app/core/config.py`)
* **Project Domain:** Artificial Intelligence, Knowledge Graphs, Scientific Information Retrieval, and Engineering Reasoning
* **Project Type:** Engineering Design and Innovation (EDI) Academic Project
* **Repository / Root Directory:** `ChainReaction_Innovation_Platform` (`https://github.com/Yuvrajg2107/CR_EDI.git`)
* **Student / Group Details (Fill in before final `.docx` export):**
  * **Academic Year:** `[e.g., 2026–27]`
  * **Department:** `[e.g., Department of Computer Engineering / Computer Science & Engineering (AI & ML)]`
  * **Year / Division / Group No.:** `[Fill in]`
  * **Student Names, Roll Numbers, PRN / G.R. No.:**
    1. `[Student 1 Name] — [Roll No.] — [PRN]` *(Core reasoning engine, quantitative solver, evaluation package, data quality)*
    2. `[Student 2 Name] — [Roll No.] — [PRN]` *(Multi-agent orchestration, 15 source adapters, Supabase migration, dual-AI gateway, web workspace)*
    3. `[Additional team members if applicable]`
  * **Project Guide Name:** `[Fill in]`

---

## Abstract (Draft Content)

**ChainReaction of Innovation** is an evidence-backed scientific research and engineering intelligence platform designed to trace how a proposed technological change propagates forward through an engineering system and how a target product limitation traces backward to its governing physical principles, materials, components, and mathematical constraints. Unlike conventional Large Language Model (LLM) chatbots that generate ungrounded prose, ChainReaction enforces strict epistemic separation between verified source-backed knowledge, candidate extractions, and unverified hypotheses.

The platform organizes engineering knowledge into a **Six-Layer Engineering Ontology** (Product, Subsystem, Component, Material, Physical/Chemical Principle, and Mathematical Model) stored across a **30-table relational database** (PostgreSQL/Supabase in shared deployments; SQLite for local/isolated testing) and a **dual-engine Knowledge Graph** (NetworkX in-memory multigraph with optional Neo4j mirror). It integrates **15 free public scientific source adapters** across five categories (research papers, patents, datasheets, technical reports, and scientific reference datasets), processes documents through a security-hardened acquisition pipeline (SHA-256 deduplication, 25 MB ceiling, prompt-injection sanitization, temporary Supabase Storage auto-cleanup), and extracts structured knowledge via a **Dual-AI Gateway** prioritizing local Ollama (`qwen3:4b` and `qwen2.5:1.5b`) with optional free-tier Gemini (`gemini-4-hydrogen`) and Groq (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`) fallbacks.

For quantitative engineering analysis, a deterministic **SymPy + Pint** mathematical reasoning engine validates model applicability, checks dimensional consistency, evaluates forward parameter changes, solves backward requirement bounds, and computes local sensitivity—without delegating math to an LLM. A responsive editorial web workspace (**FastAPI + Vanilla HTML/CSS/JS + Vis.js**) exposes 15 integrated views for innovation analysis, source discovery, evidence auditing, interactive graph exploration, quantitative reasoning, job queues, and report generation.

---

## 1. Project Overview / Introduction

### 1.1 Background
Engineers, researchers, and R&D teams routinely ask two fundamental questions when designing or modifying a system:
1. **Forward Impact:** *"If we change a material property, operating parameter, or physical mechanism, what downstream components, subsystems, and product-level performance metrics will be affected?"*
2. **Backward Constraint Tracing:** *"To overcome a product bottleneck or achieve a quantitative target, which upstream components, materials, physical laws, and design variables must change, and within what bounds?"*

Answering these questions requires synthesizing fragmented knowledge across academic papers, patents, manufacturer datasheets, government technical reports, and physical constants—and verifying that every claimed causal link is grounded in real evidence and dimensionally consistent equations.

### 1.2 Problem Statement
Existing tools fail to bridge qualitative literature discovery with rigorous engineering reasoning:
* **Keyword & Patent Search Engines** return lists of documents rather than structured causal chains across system layers.
* **General-Purpose LLM Chatbots** frequently hallucinate citations, conflate hypotheses with verified facts, and perform unreliable arithmetic.
* **Static Knowledge Graphs** lack automated, rate-limit-aware scientific ingestion and temporary document lifecycle governance.
* **Standalone CAS / Simulation Tools** require manual equation entry and lack traceability back to primary literature passages.

There is a need for an integrated, zero-paid-API-cost engineering intelligence platform that automates multi-source scientific discovery while strictly preserving evidence provenance, human/automated auditability, and deterministic mathematical rigor.

### 1.3 Objectives
1. **Six-Layer Ontology:** Model engineering systems uniformly across Product, Subsystem, Component, Material, Physical/Chemical Principle, and Mathematical Model layers using 23 controlled predicates.
2. **Free Multi-Source Discovery:** Integrate 15 free public scientific APIs across 5 source categories with strict robots.txt/rate-limit etiquette and zero paywall bypass.
3. **Dual-AI & Local-First Inference:** Route conversational and background extraction workloads through a centralized AI Gateway with persistent quota reservation, preferring local Ollama models (`qwen3:4b`, `qwen2.5:1.5b`) and enforcing fail-closed free-tier limits.
4. **Evidence Grounding & Auditability:** Automatically evaluate extracted claims against source passages, detect reversed relationships and >20% quantitative contradictions, and quarantine unverified legacy records.
5. **Deterministic Quantitative Reasoning:** Execute forward impact evaluation, backward constraint solving, dimensional unit conversion, and local sensitivity analysis using SymPy and Pint.
6. **Production-Ready Web Workspace & Deployment:** Deliver an accessible, responsive web application backed by FastAPI, persistent checkpointed job queues, Supabase PostgreSQL + temporary storage lifecycle, and automated test/evaluation suites.

### 1.4 Functional Requirements
* **FR1 — Innovation Analysis (`POST /api/v1/innovation/analyze`):** Accept natural-language innovation descriptions and optional quantitative scenarios; return matched entities, 6-layer coverage, forward/backward paths, subgraph, linked equations, measurements, evidence passages, and knowledge gaps.
* **FR2 — Universal Source Discovery (`POST /api/v1/discovery/search`, `/plan`):** Generate multi-layer query plans and dispatch background discovery/collection/extraction jobs across 5 selectable categories.
* **FR3 — Document Processing & Temporary Lifecycle:** Download up to 25 MB documents, deduplicate via SHA-256, sanitize against prompt injection, upload temporarily to Supabase Storage, extract structured knowledge, and auto-delete temporary files after verified extraction.
* **FR4 — Knowledge Graph Exploration (`GET /api/v1/graph/subgraph`, `/coverage`):** Render interactive Vis.js 6-layer subgraphs with entity centering, pan/zoom, and validated vs. stored record views.
* **FR5 — Qualitative & Quantitative Reasoning (`/reasoning/forward`, `/backward`, `/reasoning/v2/forward`, `/reasoning/v2/backward`):** Trace qualitative impact/bottleneck chains and solve deterministic SymPy/Pint equations with unit checks and bounds.
* **FR6 — Evidence Audit & Data Quality (`/reviews/pending`, `/validation/data-quality`):** Inspect evidence-status approvals, owner approvals, flagged records, and provenance passages.
* **FR7 — Autonomous Forger Scheduler (`/agents/*`):** Start, pause, resume, stop, and run single cycles of autonomous domain/gap/technology discovery with configurable cycle limits and user-directed objectives.
* **FR8 — Persistent Background Job Queue (`/jobs/*`):** Checkpoint long-running jobs, inspect per-document candidates, pause/resume/retry/cancel, retry failed documents, and archive stale jobs.
* **FR9 — Innovation Opportunity & Custom Reports (`/reports/*`, `/innovation/opportunities`):** Generate, save, and download HTML reports across 6 report types while preserving `HYPOTHESIS_REQUIRING_VERIFICATION` status.
* **FR10 — Conversational Research Assistant (`/chat/*`):** Multi-session engineering Q&A grounded in approved entities, equations, and gaps.
* **FR11 — Storage, Backups & AI Telemetry (`/storage/status`, `/backups/*`, `/ai/activity`):** Monitor PostgreSQL/Supabase connectivity, temp cleanup outbox, DB backups, and Groq/Ollama usage.
* **FR12 — Role-Based Access Control (`/access`, `/development/status`):** Enforce `member` vs. `operator` privileges via `CHAINREACTION_ACCOUNTS` and same-origin CSRF protection.

### 1.5 Non-Functional Requirements
* **NFR1 — Epistemic Integrity:** Never promote unverified LLM extractions or hypotheses to verified graph knowledge without passage grounding.
* **NFR2 — Zero Paid API Spend (Fail-Closed):** `LIVE_AI_ENABLED=False`, `FREE_TIER_CONFIRMED=False`, `ALLOW_PAID_FALLBACK=False` by default; cloud quotas enforced persistently in DB.
* **NFR3 — Security Hardening:** Prompt-injection neutralization (50,000-char limit + regex redaction), SSRF protection (loopback/private/IPv6 NAT64 checks), path traversal prevention, and secret-masking log formatter.
* **NFR4 — Resumability & Fault Tolerance:** Checkpointed `PersistentJobQueue` with stale-job recovery, extraction caching (`extraction_cache`), and chunk-level resume.
* **NFR5 — Accessibility & Responsiveness:** WCAG 2.2 AA contrast targets, keyboard `:focus-visible` outlines, `prefers-reduced-motion` support, responsive 12-column CSS grid (`390px` mobile to `1920px` desktop).
* **NFR6 — Deterministic Reproducibility:** Frozen evaluation snapshot (`snap-db12d4609af5b8b6`), leakage-isolated scenario/reference splits, and deterministic SymPy/Pint math.

### 1.6 Users and Benefits
| User Role | Capabilities & Access | Key Benefits |
|---|---|---|
| **Member** (`member` role) | Access to Analyze (`#workspace`), Research (`#discovery`), Knowledge Graph (`#graph`), and Advanced Reasoning (`#reasoning`). | Rapidly explores innovation impacts, traces constraints, runs quantitative models, and inspects verified evidence. |
| **Operator** (`operator` role) | Full access to all 15 views including Evidence Audit, Job History, Reports, Research Assistant, Documents, Knowledge Gaps, Source Registry, Forger Scheduler, Storage/Backups, AI Usage, and Diagnostics. | Governs autonomous research cycles, audits evidence quality, manages temporary document cleanup, and generates formal engineering reports. |

### 1.7 Scope & Boundaries
* **In Scope:** Literature/patent/datasheet/report/dataset discovery via free public APIs; local Ollama & free-tier cloud LLM extraction; automated evidence validation; NetworkX/Neo4j graph traversal; SymPy/Pint equation evaluation; persistent job orchestration; editorial web UI.
* **Explicitly Out of Scope:** Paid API subscriptions, paywall/CAPTCHA circumvention, automated promotion of unverified hypotheses, and ungrounded LLM arithmetic.

---

## 2. Literature Review & Research Gap

### 2.1 Comparison of Existing Approaches
| Approach / Existing System | Mechanism | Key Limitations | How ChainReaction Addresses the Gap |
|---|---|---|---|
| **Academic & Patent Search Engines** (Google Scholar, PatentsView, arXiv) | Keyword/boolean document retrieval | Returns unstructured PDFs/abstracts; no cross-layer causal tracing or equation solving. | Extracts 6-layer entities/relationships from 15 adapters into a unified traversable graph. |
| **General-Purpose LLM Chatbots** (ChatGPT, standard RAG) | Next-token generation over retrieved text chunks | Hallucinates citations, mixes hypotheses with facts, weak at dimensional math. | Enforces passage-level evidence validation, preserves hypothesis labels, and delegates math to SymPy + Pint. |
| **Static Engineering Knowledge Graphs** | Manually curated ontologies & RDF triples | Expensive to maintain; lacks automated discovery and temporary document governance. | Autonomous Forger orchestrator continuously discovers gaps and ingests evidence-backed triples. |
| **Symbolic CAS & Simulation Tools** (MATLAB, standalone SymPy) | Manual equation definition & numerical solving | Disconnected from literature provenance and system-wide impact chains. | Links `MathematicalModelModel` nodes directly to entities, applicability conditions, and source passages. |

### 2.2 Supporting Technology Background
* **FastAPI & Uvicorn:** High-performance asynchronous Python web framework serving both the REST API (`/api/v1/*`) and the frontend single-page workspace (`/`).
* **SQLAlchemy 2.0 + Supabase PostgreSQL / SQLite:** Portable ORM supporting 30 relational tables with advisory locking on PostgreSQL schema initialization and WAL mode on local SQLite.
* **NetworkX + Optional Neo4j:** In-memory directed multigraph for sub-millisecond forward/backward path traversal, with optional Cypher synchronization to Neo4j.
* **SymPy + Pint:** Symbolic expression parsing/solving (`solve_for_unknown`, local sensitivity) paired with physical unit normalization and dimensional consistency checks.
* **Ollama + Dual-AI Gateway:** Local LLM execution (`qwen3:4b`, `qwen2.5:1.5b`) on loopback `127.0.0.1:11434`, isolated between interactive chat and background Forger workloads.
* **Vis.js Network (`vis-network@9.1.9`):** Interactive browser graph visualization styled with the 6-layer pastel Monograph palette.

### 2.3 Research Gap Addressed
Current engineering intelligence tools lack a **closed-loop, zero-cost, epistemically transparent architecture** that connects: (1) free multi-category scientific discovery, (2) automated passage-grounded evidence validation, (3) a 6-layer causal knowledge graph, and (4) dimensionally verified symbolic mathematical reasoning in one unified platform.

---

## 3. Proposed System, Architecture & Implementation

### 3.1 Six-Layer Engineering Ontology
Every entity and relationship in ChainReaction maps to one of six hierarchical engineering layers (`EngineeringLayer` in `app/models/schemas.py`):

| Layer | Name | Description & Role | UI / Graph Color Token |
|---|---|---|---|
| **Layer 1** | Product | End-use systems and engineered artifacts (e.g., LED luminaire, EV battery pack). | Periwinkle `#E2E7F7` (border `#8A98CC`) |
| **Layer 2** | Subsystem | Functional assemblies and process stages (e.g., thermal management assembly). | Pistachio `#E2EFDF` (border `#78A67A`) |
| **Layer 3** | Component | Discrete parts, interfaces, and measurable parameters (e.g., heat sink fin, junction). | Glacier Mint `#DFF0EA` (border `#629E8B`) |
| **Layer 4** | Material | Alloys, polymers, semiconductors, ceramics, and media (e.g., GaN, aluminum, copper). | Soft Peach `#F6E5D5` (border `#C88459`) |
| **Layer 5** | Physical/Chemical Principle | Governing physical and chemical mechanisms (e.g., Fourier heat conduction, radiative recombination). | Soft Lavender `#E8E5F4` (border `#8E7FC0`) |
| **Layer 6** | Mathematical Model | Validated equations, variables, units, applicability conditions, and bounds. | Blush Pink `#F4E2E6` (border `#BF7688`) |

Controlled predicates (`ControlledPredicate`, 23 total) govern relationship semantics across layers (distinguishing causal forward/backward propagation from structural composition, principle binding, and model binding).

### 3.2 System Architecture & End-to-End Flow

```mermaid
flowchart LR
  UI["Web Workspace<br/>HTML/CSS/JS + Vis.js"] --> API["FastAPI REST API<br/>74 /api/v1 Routes + RBAC"]
  API --> Jobs["PersistentJobQueue<br/>run.py & worker.py"]
  API --> Reason["Reasoning Engine<br/>Forward/Backward + SymPy/Pint"]
  API --> Chat["Conversational Agent<br/>& Report Generator"]
  Jobs --> Disc["UniversalDiscoveryEngine<br/>15 Free Source Adapters"]
  Disc --> Doc["DocumentPipeline<br/>25MB, SHA-256, Sanitizer"]
  Doc --> Temp["Temp Supabase Storage<br/>Auto-Cleanup Outbox"]
  Doc --> Ext["KnowledgeExtractor<br/>CentralAIGateway: Ollama/Gemini/Groq"]
  Ext --> Val["EvidenceValidationEngine<br/>Passage Grounding & Contradiction Check"]
  Val --> DB["30-Table Relational DB<br/>Supabase PostgreSQL / SQLite"]
  DB --> KG["KnowledgeGraphManager<br/>NetworkX + Optional Neo4j"]
  KG --> Reason
```

### 3.3 Tools & Technology Stack
| Resource / Tool | Specification / Version | Purpose |
|---|---|---|
| **Python** | `3.11+` (`3.12` / `3.14` verified) | Core backend runtime, orchestration, and testing |
| **FastAPI & Uvicorn** | `fastapi>=0.115.0`, `uvicorn>=0.30.0` | REST API server, middleware, lifespan management, static UI serving |
| **Pydantic & Settings** | `pydantic>=2.8.0`, `pydantic-settings>=2.4.0` | Schema validation, fail-closed environment configuration |
| **SQLAlchemy & Psycopg** | `sqlalchemy>=2.0.0`, `psycopg[binary]>=3.2.0` | 30-table ORM for PostgreSQL (Supabase) and SQLite |
| **Supabase Client** | `supabase>=2.10.0` | Private temporary document bucket upload, signed URLs, and auto-cleanup |
| **HTTPX & PyPDF** | `httpx>=0.27.0`, `pypdf>=4.3.0` | Async/sync HTTP source fetching and PDF text extraction |
| **NetworkX & Neo4j** | `networkx>=3.3`, `neo4j>=5.20.0` | In-memory directed multigraph reasoning and optional Neo4j persistence |
| **SymPy, Pint, NumPy** | `sympy>=1.13.0`, `pint>=0.24.0`, `numpy>=1.26.0` | Symbolic equation solving, unit conversion, dimensional checking, sensitivity |
| **Local & Cloud AI** | Ollama (`qwen3:4b`, `qwen2.5:1.5b`), `google-genai>=0.1.0`, `groq>=1.0.0` | Dual-workload extraction and conversational assistance |
| **Frontend Stack** | HTML5, CSS3 (Monograph Design System, Tailwind 3.4.17 utilities, embedded WOFF2: Instrument Serif, Manrope, IBM Plex Mono), Vanilla JS, `vis-network@9.1.9` | 15-view editorial research & engineering workspace |
| **Testing & Ops** | `pytest>=8.0.0`, `psutil>=6.0.0`, `oci>=2.130.0`, Docker (`python:3.11-slim`) | Automated regression/evaluation suites and containerized deployment |

### 3.4 Core Backend Modules & Working (`app/`)
1. **`app/core/`**:
   * `config.py`: `Settings(BaseSettings)` v3.0.0 enforcing fail-closed AI/cost defaults, loopback Ollama URLs, 25 MB document ceiling, and schema isolation.
   * `access.py`: `validate_deployment()` and `enforce_access()` middleware implementing HTTP Basic auth against `CHAINREACTION_ACCOUNTS`, `member` vs. `operator` RBAC, and same-origin CSRF checks.
   * `security.py`: `sanitize_untrusted_text()` (50k-char cap + prompt-injection redaction), `validate_public_http_url()` + `is_private_or_loopback_ip()` (SSRF defense), `safe_file_path()`, `mask_secrets_in_text()`.
2. **`app/sources/` (15 Free Public Adapters across 5 Categories)**:
   * `category1_papers`: `OpenAlexAdapter`, `CrossrefAdapter`, `ArxivAdapter`, `SemanticScholarAdapter`, `EuropePMCAdapter`.
   * `category2_patents`: `PatentsViewAdapter`, `GooglePatentsAdapter`, `WipoPatentscopeAdapter`.
   * `category3_datasheets`: `ComponentDatasheetAdapter`.
   * `category4_reports`: `NasaNtrsAdapter`, `OstiGovAdapter`, `NistReportsAdapter`.
   * `category5_scientific`: `PubChemAdapter`, `NistConstantsAdapter`, `MaterialsProjectAdapter`.
   * Orchestrated by `SourceRegistry` and `UniversalDiscoveryEngine`.
3. **`app/document_processing/` & `app/storage/`**:
   * `DocumentExtractor` + `DocumentPipeline` extract PDF/HTML/XML/JSON/CSV/TXT, normalize MathML (`replace_mathml()`), compute SHA-256 hashes, and sanitize text.
   * `TempStorageService` & `SafeCleanupManager` store raw documents temporarily in Supabase Storage (`chainreaction-temp-documents`) and automatically delete them via an outbox (`document_cleanup_jobs`) after verified extraction.
   * `DatabaseBackupService` creates protected database backups.
4. **`app/ai/` & `app/providers/`**:
   * `CentralAIGateway` + `SharedInferenceScheduler` isolate interactive `CHAT` from background `FORGER` workloads using priority queues (`PRIORITY_CHAT`, `PRIORITY_USER_DISCOVERY`, `PRIORITY_FORGER_BACKGROUND`).
   * `PersistentQuotaManager` reserves and tracks token/request budgets in PostgreSQL/SQLite; `OllamaProviderAdapter` enforces loopback inference; `GeminiProviderAdapter` and `GroqProviderAdapter` provide optional free-tier cloud fallbacks.
5. **`app/agents/` (12 Specialized Agents)**:
   * `MasterOrchestrator` (scheduler lease & autonomous cycles), `EngineeringDomainManager`, `AutonomousTechnologyDiscoveryAgent`, `KnowledgeGapDiscoveryAgent`, `ResearchPlanningAgent`, `SourceDiscoveryAgent`, `DocumentCollectionAgent`, `KnowledgeExtractionAgent` (chunking & `extraction_cache`), `KnowledgeValidationAgent`, `DatabaseIntegrationAgent`, `MonitoringAgent`, `ConversationalEngineeringAgent`.
6. **`app/validation/`**:
   * `EvidenceValidationEngine`, `evaluate_document_candidates()`, and `quarantine_unverified_legacy_records()` verify that extracted entities, relationships, and measurements are supported by actual source passages, flagging reversed relationships and >20% quantitative contradictions.
7. **`app/graph/`, `app/reasoning/`, & `app/innovation/`**:
   * `KnowledgeGraphManager`: NetworkX multigraph + optional Neo4j Cypher mirror.
   * `ForwardImpactEngine` & `BackwardConstraintEngine`: Multi-hop causal path traversal and bottleneck tracing with `rank_paths()`.
   * `SafeMathReasoningEngine` + `solver.py` + `expression_validator.py` + `applicability.py` + `units.py` + `sensitivity.py`: Deterministic SymPy evaluation/inversion, Pint dimensional analysis, and local sensitivity.
   * `analyze_innovation()` & `InnovationDiscoveryEngine`: End-to-end natural-language innovation analysis and hypothesis-stage opportunity discovery.
8. **`app/jobs/` & `app/reports/`**:
   * `PersistentJobQueue` + `workers.py` handle `DISCOVERY_AND_EXTRACTION`, `DISCOVERY_AND_COLLECTION`, and `EXTRACTION` with checkpointing and stale recovery.
   * `InnovationReportGenerator` builds and exports downloadable HTML reports.

### 3.5 Database Architecture (`app/models/database.py` — 30 Tables)
* **Knowledge & Provenance (8):** `source_registry`, `documents`, `extracted_entities`, `extracted_properties`, `extracted_relationships`, `mathematical_models`, `evidence_records`, `graph_revisions`.
* **Validation, Gaps & Innovation (5):** `review_history`, `innovation_opportunities`, `innovation_reports`, `knowledge_gaps`, `discovered_technologies`.
* **Orchestration, Jobs & Workers (6):** `processing_jobs`, `engineering_domains`, `research_history`, `system_control_state`, `worker_registrations`, `audit_logs`.
* **AI Gateway & Caching (5):** `ai_quota_usage_windows`, `ai_quota_reservations`, `ai_provider_states`, `ai_request_logs`, `extraction_cache`.
* **Chat, Storage & Backups (6):** `chat_sessions`, `chat_messages`, `document_cleanup_jobs`, `storage_usage_events`, `archive_records`, `database_backups`.

### 3.6 API Endpoints Summary (74 `/api/v1` Routes + System Routes)
* **System (`app/main.py`):** `GET /`, `GET /healthz`.
* **Overview & Graph:** `GET /api/v1/overview`, `GET /api/v1/graph/coverage`, `GET /api/v1/graph/subgraph`.
* **Discovery, Sources & Documents:** `POST /api/v1/discovery/plan`, `POST /api/v1/discovery/search`, `GET /api/v1/discovery/stage-summary`, `GET /api/v1/sources`, `GET /api/v1/sources/capabilities`, `GET /api/v1/sources/{name}/health`, `GET /api/v1/documents`, `GET /api/v1/extraction/status`.
* **Reasoning, Math & Innovation:** `POST /api/v1/reasoning/forward`, `POST /api/v1/reasoning/backward`, `GET /api/v1/reasoning/gaps`, `POST /api/v1/math/calculate`, `POST /api/v1/reasoning/v2/forward`, `POST /api/v1/reasoning/v2/backward`, `GET /api/v1/reasoning/models`, `GET /api/v1/reasoning/models/{model_id}`, `POST /api/v1/reasoning/models/{model_id}/evaluate`, `POST /api/v1/reasoning/synthetic-demo/forward`, `POST /api/v1/reasoning/synthetic-demo/backward`, `POST /api/v1/innovation/analyze`, `GET /api/v1/innovation/opportunities`.
* **Evidence & Quality:** `GET /api/v1/reviews/pending`, `GET /api/v1/reviews/history`, `GET /api/v1/validation/data-quality`, `POST /api/v1/validation/data-quality/quarantine`.
* **Agents, Domains & Gaps:** `GET /api/v1/agents/status`, `POST /api/v1/agents/start|pause|resume|stop|run-cycle|limits|objective`, `GET /api/v1/domains`, `POST /api/v1/domains/refresh`, `GET /api/v1/technologies/discovered`, `GET /api/v1/research/history`, `GET /api/v1/gaps`, `POST /api/v1/gaps/discover`, `POST /api/v1/gaps/{gap_id}/dismiss`.
* **Jobs, Chat, Reports, Storage, AI, Access:** `GET /api/v1/jobs`, `POST /api/v1/jobs/archive-stale`, `GET /api/v1/jobs/{id}`, `GET /api/v1/jobs/{id}/candidates`, `POST /api/v1/jobs/{id}/pause|resume|retry|cancel`; `GET /api/v1/chat/sessions`, `GET /api/v1/chat/sessions/{id}`, `POST /api/v1/chat/message`; `GET /api/v1/reports`, `POST /api/v1/reports/generate`, `GET /api/v1/reports/{id}`, `GET /api/v1/reports/{id}/download`; `GET /api/v1/storage/status`, `GET /api/v1/cloud/status`, `POST /api/v1/storage/cleanup-pending`, `POST /api/v1/documents/{id}/release-source`, `GET /api/v1/documents/{id}/temp-source-url`, `GET /api/v1/workers/status`, `GET /api/v1/backups`, `POST /api/v1/backups/create`, `GET /api/v1/ai/status`, `GET /api/v1/ai/quotas`, `GET /api/v1/ai/activity`, `POST /api/v1/ai/smoke-test`, `GET /api/v1/development/status`, `GET /api/v1/access`, `GET /api/v1/settings`.

### 3.7 Frontend UI/UX Architecture (`app/web/index.html`)
* **15 Integrated Views:** Analyze (`#workspace`), Research (`#discovery`), Evidence Audit (`#reviews`), Knowledge Graph (`#graph`), Advanced Reasoning (`#reasoning`), Job History (`#jobs`), Reports (`#innovation`), Research Assistant (`#chat`), Documents (`#documents`), Knowledge Gaps (`#gaps`), Source Registry (`#sources`), Research Scheduler (`#agents`), Storage & Backups (`#storage`), AI Usage (`#quotas`), Development Status (`#diagnostics`).
* **Design System:** Consolidated CSS design system (`#E7EFF8` canvas, `#F7F9FC` surface, `#303F76` navy, `#DA613B`/`#B34425` vermilion, 6 pastel layer colors), locally bundled WOFF2 fonts (`Instrument Serif`, `Manrope`, `IBM Plex Mono`), 12-column responsive layout (`max-width: 1440px`), 65%/35% Analyze workspace, dotted-grid Vis.js graph canvas, and `prefers-reduced-motion` support.

---

## 4. Testing, Evaluation & Results

### 4.1 Offline Evaluation Framework (`datasets/evaluation/` & `evaluation/`)
* **Frozen Evaluation Package:** `ChainReaction_Student2_Evaluation_Package` v1.0.0 (`snapshot_id: snap-db12d4609af5b8b6`, `fixture_only: false`).
* **Dataset Composition:** 24 entities, 27 edges, 3 mathematical models, 7 sources, 7 evidence records, 7 verified reviews, 4 patent corpus documents, 6 dev scenarios + 6 dev references, 6 test scenarios + 6 test references across 3 engineering domains:
  * **Blue LED:** `LED-F01`, `LED-F02`, `LED-B01`, `LED-B02`, `LED-N01`.
  * **Thermal Conduction:** `THERM-F01`, `THERM-B01`, `THERM-B02-INFEASIBLE`, `THERM-N01`.
  * **Resistive Loss:** `ELEC-F01`, `ELEC-B01`, `ELEC-N01`.
* **Leakage Prevention:** `scenarios_*.jsonl` contain zero ground-truth labels; expected answers are isolated in `references_*.jsonl` and verified by `runner.py`.
* **Baselines & Metrics:** Compares `chainreaction` against `patent_similarity` (TF-IDF + cosine), `network_search` (NetworkX BFS), and `link_prediction` (Jaccard, Common Neighbors, Adamic-Adar) using `precision_at_k`, `recall_at_k`, `path_accuracy`, `path_availability`, `strict_valid_path`, `within_tolerance_rate`, and `calculation_coverage`.

### 4.2 Automated Test Suite Inventory (`tests/` — 28 Files, 152 Test Functions)
* **Evaluation Suite (`tests/evaluation/`):** `test_schema.py` (9), `test_metrics.py` (3), `test_baselines.py` (4), `test_runner_and_integration.py` (4).
* **Reasoning & Acceptance:** `test_reasoning_acceptance_t01_t32.py` (25), `test_graph_and_reasoning.py` (6), `test_innovation_engine.py` (1), `test_innovation_analysis_workflow.py` (9).
* **AI Gateway, Quotas & Ollama:** `test_provider_gateway_and_quotas.py` (12), `test_local_ollama_dual_ai.py` (3), `test_cloud_ollama_drive_cleanup.py` (3), `test_quota_recovery_and_simulation.py` (7), `test_research_provider_recovery.py` (2), `test_extraction_and_gemini.py` (4).
* **Sources, Documents & Validation:** `test_sources_and_adapters.py` (4), `test_live_sources_integration.py` (5), `test_document_pipeline.py` (4), `test_validation_engine.py` (3), `test_automatic_knowledge.py` (5), `test_publisher_equations.py` (3), `test_replacement_evidence.py` (5).
* **Agents, Security, Storage & API:** `test_agents_and_orchestrator.py` (4), `test_research_outcomes_and_trace.py` (3), `test_config_and_security.py` (6), `test_private_access.py` (1), `test_jobs_and_api.py` (10), `test_storage_and_backups.py` (2), `test_supabase_temp_lifecycle.py` (5).

### 4.3 Observed Runtime & Verification Results
* **Server & Worker Startup:** `run.py` (`127.0.0.1:8000`) and `worker.py` (`standalone_worker`) initialized cleanly, synchronizing **388 nodes and 80 edges** into the approved Knowledge Graph.
* **Live HTTP Verification:** `GET /` (`200 OK`), `GET /healthz` (`200 OK`), `GET /api/v1/graph/coverage` (`200 OK`), `GET /api/v1/sources/capabilities` (`200 OK`).
* **Pytest Checks Run During Session:**
  * `tests/test_private_access.py`: `1 passed in 6.76s`.
  * `tests/test_private_access.py` + `tests/test_jobs_and_api.py`: `9 passed, 2 failed` (the 2 failures—`test_api_graph_subgraph` and `test_api_innovation_opportunities`—occurred because the isolated empty test SQLite DB contained 0 seeded nodes/opportunities).
* **Browser Visual QA (Headless Edge):** Verified rendered layout, locally embedded WOFF2 fonts (`Instrument Serif`, `Manrope`, `IBM Plex Mono`), 65%/35% Analyze grid, 6-layer pastel cards, Knowledge Graph toolbar, Reasoning panels, Reports composer, and Job History across `1920px`, `1440px`, `1280px`, `1024px`, and `768px` viewports.

---

## 5. Environment, Sustainability, Safety, Ethics, Cost, SDG & CO–PO–PSO Data

### 5.1 Environment & Hardware Requirements
* **Local Laptop Runtime:** Python 3.11+, 8–16 GB RAM recommended for local Ollama (`qwen3:4b` / `qwen2.5:1.5b`), loopback `127.0.0.1:11434`.
* **Cloud / Team Deployment:** Docker (`python:3.11-slim`), `docker-compose.yml` (`network_mode: host`), systemd services (`deploy/systemd/`), Supabase PostgreSQL + private Storage bucket.
* **Energy & Compute Efficiency:** Offloading mathematical solving to deterministic SymPy/Pint and caching chunk extractions (`extraction_cache`) avoids repeated heavy LLM GPU/CPU inference.

### 5.2 Sustainability
* **Environmental:** Small quantized local models (`qwen3:4b`, `qwen2.5:1.5b`), deterministic graph/symbolic math, and automatic temporary document deletion minimize redundant compute and cloud storage bloat.
* **Economic:** $0 mandatory API cost via free public scientific APIs, local Ollama, and fail-closed free-tier cloud quota guards.
* **Long-Term Maintainability:** Modular `app/` package separation, 28 automated test files, frozen evaluation benchmarks, and database backup/migration scripts (`scripts/migrate_sqlite_to_supabase.py`).

### 5.3 Safety, Security & Ethics
* **Security Controls:** Prompt-injection neutralization (`sanitize_untrusted_text`), SSRF blocking (`validate_public_http_url`), path traversal defense (`safe_file_path`), secret-masking logs (`SafeFormatter`), private-team RBAC + same-origin CSRF (`app/core/access.py`).
* **Scientific & AI Ethics:** Strict epistemic labeling (`HYPOTHESIS_REQUIRING_VERIFICATION`, `INSUFFICIENT_EVIDENCE`, `SYNTHETIC SOFTWARE TEST`), zero fabrication of citations, zero paywall/CAPTCHA circumvention, and temporary storage auto-deletion respecting publisher copyright boundaries.

### 5.4 Cost Analysis
* **Software & Libraries:** ₹0 / $0 (100% open-source Python, FastAPI, SQLAlchemy, NetworkX, SymPy, Pint, Vis.js, Ollama).
* **Data Sources:** ₹0 / $0 (15 free public scientific/patent/datasheet/report APIs).
* **Infrastructure:** Runs locally on existing student hardware or free/low-cost Supabase + OCI tiers with `ALLOW_PAID_FALLBACK=false` enforced in code.

### 5.5 SDG Mapping
* **SDG 4 — Quality Education:** Transparent, source-grounded engineering knowledge exploration for students and researchers.
* **SDG 9 — Industry, Innovation, and Infrastructure:** Accelerates systematic R&D impact tracing, bottleneck diagnosis, and resilient engineering design.
* **SDG 12 — Responsible Consumption and Production:** Reduces wasteful trial-and-error experimentation and redundant cloud compute/storage.

### 5.6 CO–PO–PSO Mapping Template (for Academic Section 16)
* **CO1:** Formulate and model multi-layer engineering knowledge graphs and relational schemas.
* **CO2:** Design and implement multi-source scientific retrieval, sanitization, and temporary storage pipelines.
* **CO3:** Apply local/cloud LLM extraction with strict evidence validation and quota governance.
* **CO4:** Implement deterministic forward/backward graph and symbolic mathematical reasoning (`SymPy` + `Pint`).
* **CO5:** Evaluate system accuracy against baselines using leakage-isolated benchmarks and automated regression tests.

---

## 6. Conclusion, Future Scope, References & Startup Appendix

### 6.1 Conclusion
ChainReaction of Innovation successfully integrates automated multi-source scientific discovery, passage-grounded evidence validation, a 6-layer engineering knowledge graph, and deterministic SymPy/Pint mathematical reasoning inside an editorial, access-controlled web platform—proving that AI-assisted engineering intelligence can be both expressive and scientifically accountable at zero paid API cost.

### 6.2 Future Scope
1. Complete domain-expert review on the frozen evaluation snapshot (`expert_review_status: PENDING_EXPERT_REVIEW` -> verified benchmark).
2. Expand mathematical model coverage across additional engineering disciplines (fluid dynamics, electrochemistry, structural mechanics).
3. Scale Neo4j graph mirroring for multi-million-edge institutional knowledge bases.
4. Add collaborative annotation workflows and multi-tenant workspace isolation.

### 6.3 Key References
1. FastAPI Documentation — Tiangolo, S. (`https://fastapi.tiangolo.com/`)
2. SQLAlchemy 2.0 Documentation (`https://docs.sqlalchemy.org/`)
3. NetworkX Documentation — Hagberg, A., Schult, D., Swart, P. (`https://networkx.org/`)
4. SymPy: Symbolic Mathematics in Python (`https://www.sympy.org/`)
5. Pint: Physical Quantities and Units in Python (`https://pint.readthedocs.io/`)
6. Vis.js Network Visualization (`https://visjs.github.io/vis-network/docs/network/`)
7. Public Scientific APIs: OpenAlex, Crossref, arXiv, Semantic Scholar, Europe PMC, USPTO PatentsView, NASA NTRS, DOE OSTI, NIST, PubChem, Materials Project.

### 6.4 Startup & Verification Commands (Appendix)
```powershell
# 1. Start Web & API Server (http://127.0.0.1:8000)
python run.py

# 2. Start Standalone Forger Background Worker
python worker.py

# 3. Run Offline/Mocked Test Suite
.\scripts\run_tests.ps1

# 4. Run Deterministic Evaluation Benchmark
python -m scripts.run_reasoning_eval
```

