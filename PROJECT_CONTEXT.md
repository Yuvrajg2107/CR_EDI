# ChainReaction of Innovation — Project Context & Product Overview

> **Document Purpose:** This is a standalone product, research, and conceptual system guide for **ChainReaction of Innovation** (v3.0.0). It is designed so a new teammate, faculty mentor, reviewer, presentation designer, or AI assistant can fully understand what the platform is, why it exists, how its subsystems work together to create a "chain reaction" of engineering intelligence, and what is currently completed, partially working, or pending—without reading source code.

---

## 1. Project Overview

**ChainReaction of Innovation** (*Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation*) is an evidence-backed scientific research and engineering intelligence platform.

When an engineer proposes changing a material, component, or operating condition—or wants to solve a product bottleneck such as overheating or power loss—that change rarely stays isolated. Changing a semiconductor material affects heat generation, cooling assemblies, device efficiency, reliability, and final product performance. Conversely, solving a high-level product limitation requires tracing backward down to the component, material, physical principle, and mathematical bounds that actually restrict it.

ChainReaction turns fragmented scientific knowledge (papers, patents, datasheets, technical reports, and physical reference data) into an interconnected, six-layer engineering intelligence workspace that supports:
- **Forward Impact Propagation:** Tracing what downstream components, subsystems, and product-level outcomes change when an upstream parameter or technology changes.
- **Backward Constraint Tracing:** Identifying which upstream materials, physical principles, design variables, and mathematical requirements must change—and within what feasible bounds—to meet a product goal.
- **Evidence-Grounded Knowledge Discovery:** Continuously finding public technical literature, extracting structured relationships and equations via AI, verifying every claim against exact source passages, and showing explicit knowledge gaps whenever evidence is missing.
- **Deterministic Engineering Math:** Computing quantitative what-if scenarios, target inversion, unit conversions, applicability checks, and parameter sensitivity using symbolic math and physical unit rules rather than guessing with a language model.

---

## 2. Problem Statement

Engineering R&D teams, hardware designers, and academic researchers struggle with four disconnected workflows when evaluating an innovation or diagnosing a design bottleneck:

1. **Search Engines Return Documents, Not Causal Chains:** Academic portals and patent search engines return long lists of PDFs and abstracts. Engineers still have to manually read dozens of documents and stitch together how a material property affects a subsystem or final product.
2. **General AI Chatbots Hallucinate and Guess Math:** Standard LLM assistants often invent citations, blend unverified speculation with established physical facts, ignore operating assumptions, and make arithmetic or unit-conversion mistakes.
3. **Static Knowledge Graphs Stagnate Quickly:** Traditional ontology graphs require expensive manual curation and lack automated, legal, rate-limit-friendly pipelines to discover new literature, validate claims against verbatim text, and safely clean up temporary files.
4. **Calculation Tools Lack System & Literature Traceability:** Symbolic math and simulation tools compute formulas accurately only after an engineer manually enters equations, units, and assumptions—with no direct link back to the supporting research papers or downstream system components.

As a result, engineering teams lack a unified, zero-paid-API-cost platform that connects **multi-source literature discovery**, **passage-level scientific verification**, **multi-layer system mapping**, and **unit-checked mathematical reasoning**.

---

## 3. Why This Problem Matters

- **Hidden Cross-Layer Side Effects:** In complex hardware and environmental systems (electric vehicles, LED lighting, battery packs, stormwater treatment infrastructure), improving one metric (like switching speed or energy density) often creates unexpected bottlenecks elsewhere (like junction heating, thermal runaway, or structural cost).
- **High Cost of Late Discovery:** Missing a physical constraint—such as a material thermal limit or an infeasible operating bound—late in prototyping wastes engineering hours, lab budgets, and hardware iterations.
- **Trust & Scientific Accountability:** In real engineering decisions, knowing *that evidence is missing* or *what assumptions an equation depends on* is just as important as getting an answer. A system that clearly separates proven facts from hypotheses prevents false confidence.
- **Accessibility for Academic & Small R&D Teams:** Many existing intelligence platforms rely on expensive commercial APIs or closed proprietary databases. Demonstrating rigorous engineering intelligence using free public scientific portals and local open-weight models makes systematic R&D planning accessible to university teams and early-stage innovators.

---

## 4. Proposed Solution

ChainReaction of Innovation addresses these gaps with a four-pillar closed-loop platform:

1. **Six-Layer Engineering Knowledge Representation:** Maps all technical concepts uniformly across six levels—from high-level **Products** down to **Mathematical Models**—while strictly separating structural composition ("made of", "contains") from verified physical causality ("influences", "causes", "depends on").
2. **Automated, Security-Hardened Research Pipeline:** Queries 15 free public portals across 5 source categories (research papers, patents, datasheets, government reports, and scientific datasets), sanitizes downloaded documents against prompt injection and size abuse, extracts structured knowledge via local-first AI, and stores temporary source files safely with automated post-extraction cleanup.
3. **Strict Epistemic Governance & Automatic Evidence Audit:** Every extracted relationship, measurement, and equation must link back to a verified source passage. Unverified claims, heuristic guesses, contradicted values, and hypothetical opportunities are isolated so they never masquerade as proven engineering facts.
4. **Bidirectional Qualitative + Deterministic Quantitative Reasoning Engine:** Combines multi-hop graph traversal (forward and backward) with a symbolic algebra and physical-units calculation engine (`SymPy` + `Pint`) that checks assumptions, validity ranges, dimensional consistency, sensitivity, and target feasibility before returning numbers.

---

## 5. Core Idea and Vision

The core insight behind **ChainReaction of Innovation** is right in its name:

> **No engineering idea exists in isolation—every material choice, physical mechanism, or parameter shift triggers a chain reaction across system layers.**

Rather than treating AI as an answer oracle that writes fluent paragraphs, ChainReaction uses AI strictly as a **structured reader and research assistant**, while keeping:
- **Evidence** anchored to real source passages and clickable references,
- **System causality** anchored to a structured multi-layer graph, and
- **Numbers and constraints** anchored to deterministic mathematical equations and unit physics.

The long-term vision is an autonomous yet accountable **Engineering Intelligence Laboratory**: when an engineer describes an innovation or bottleneck, the system immediately traces everything already proven across literature, honestly highlights what is missing, and dispatches background research agents to gather, validate, and connect the missing links into a growing, self-auditing engineering atlas.

---

## 6. Project Objectives

1. **Represent Multi-Layer Engineering Systems:** Model technologies across Product, Subsystem, Component, Material, Physical/Chemical Principle, and Mathematical Model layers using controlled predicates that distinguish structure from causality.
2. **Enable Bidirectional Engineering Reasoning:** Trace both **forward impacts** (innovation/change $\rightarrow$ product outcomes) and **backward constraints** (product goal/bottleneck $\rightarrow$ governing materials, laws, and required variable ranges).
3. **Unify Free Public Scientific Discovery:** Query 15 free scientific, patent, datasheet, government report, and physical-data portals in parallel with polite rate limiting and zero paywall bypass.
4. **Automate & Audit Knowledge Extraction Safely:** Run local-first Ollama (and optional free-tier cloud) extraction with prompt-injection defenses, SHA-256 deduplication, and automated rule-based verification against verbatim passages.
5. **Guarantee Deterministic Quantitative Rigor:** Validate model assumptions and operating bounds, enforce physical unit compatibility, solve forward/backward equations symbolically, compute sensitivity/elasticity, and abstain cleanly when a target is mathematically infeasible or ambiguous.
6. **Support Continuous Autonomous Discovery & Governance:** Operate a persistent background queue and autonomous research orchestrator with role-based access control, quota protection, temporary cloud storage lifecycle management, and transparent diagnostics.
7. **Deliver an Editorial Research Workspace:** Provide a cohesive, responsive web application usable across desktop laptops and mobile devices so engineers can analyze, explore graphs, run calculations, monitor jobs, and generate structured reports effortlessly.

---

## 7. Target Users

The platform currently implements a two-tier private-team access model (`member` vs. `operator`), serving two primary user personas:

| User Persona / Role | Who They Are | What They Use the Platform For | System Access Scope |
|---|---|---|---|
| **Engineering Researcher / Team Member (`member`)** | Students, hardware engineers, R&D analysts, product designers | Entering natural-language innovation ideas, inspecting forward/backward causal paths and source evidence, launching targeted topic research, exploring the 6-layer interactive Knowledge Graph, and running quantitative forward/backward equation scenarios. | Access to **Analyze**, **Research** (discovery launch), **Knowledge Graph** (validated view), **Advanced Reasoning** (model evaluation & scenarios), and status of their own submitted research jobs. |
| **Research Lead / System Operator (`operator`)** | Project leads, lab administrators, ontology auditors, graduate researchers | Governing autonomous Forger research cycles, auditing extracted evidence decisions and flagged contradictions, reviewing knowledge gaps and ingested documents, checking source adapter health, monitoring persistent jobs and AI quotas, generating formal engineering reports, and managing database backups & temporary file cleanup. | Full access across all platform workspaces, operations, reports, assistant, storage, and diagnostics. |

---

## 8. Real-World Applications and Use Cases

Implemented scenarios, tests, and live database records across the workspace demonstrate real-world applicability in several engineering domains:

1. **Power Electronics & EV Drivetrain Design:**
   - Tracing how substituting **Silicon (Si)** with **Silicon Carbide (SiC)** or **Gallium Nitride (GaN)** in power MOSFET switches inside **EV traction inverters** or **solar microinverters** reduces switching and Joule conduction losses ($P_{\text{loss}} = I^2 R$), lowers cooling load, and shifts thermal margins.
2. **Solid-State Optoelectronics & Display Engineering:**
   - Mapping the historical **Blue LED** innovation chain from **Sapphire Substrate** and **InGaN/GaN Multiple Quantum Well** active regions through **Electroluminescence** and **Radiative Band-to-Band Recombination** ($E = hc/\lambda$) to **YAG:Ce Phosphor** down-conversion, white lighting, and **LED-backlit displays**.
3. **Thermal Management & Cooling Systems:**
   - Evaluating forward heat-transfer improvements when changing thermal conductivity ($k$), cross-sectional area ($A$), or wall thickness ($L$) under 1D Fourier conduction ($\dot{Q} = k A \Delta T / L$), or solving backward to determine the minimum material conductivity required to dissipate a target heat load—and flagging when no alloy within a bounded range satisfies the goal.
4. **Battery & Mobile Hardware Engineering:**
   - Investigating lithium-ion (`LiFePO4`, `NMC`, `Lithium-Sulfur`, `Sodium-ion`) anode/battery energy limits, charge-rate thermal constraints, and design trade-offs reported in scientific literature.
5. **Civil & Environmental Stormwater Infrastructure:**
   - Tracing **Floating Treatment Wetlands (FTWs)** and **real-time controlled detention basins**: connecting root zone biofilms, hydraulic residence time (HRT), hydraulic loading rate, and wetland coverage ratios to nitrate ($\text{NO}_3\text{-N}$) removal rates and first-order decay kinetics ($C = C_0 e^{-kt}$), as well as weir discharge geometry ($Q = \frac{2}{3}\sqrt{2g} C_d L H_T^{3/2}$).

---

## 9. Major Features and Their Purpose

### Core Discovery, Analysis & Intelligence Features
1. **Innovation Workspace (`Analyze`):**
   - **Purpose:** Primary entry point where a user enters a natural-language engineering change or requirement. Automatically matches concepts (including chemical notation, plurals, and acronyms), shows a live **Knowledge Index** (approved entities and relationships), generates a multi-section editorial report (key findings, 6-layer coverage, downstream impacts, upstream dependencies, subgraph, measurements, calculable/reference equations, verified source findings, and explicit missing-knowledge gaps), and lets the user deliberately trigger **Research missing details** if evidence is sparse.
2. **Interactive Six-Layer Knowledge Graph (`Knowledge graph`):**
   - **Purpose:** Visualizes the approved causal and structural engineering network color-coded by layer, distinguishing evidence-backed causal links (solid edges) from structural/principle links (dashed edges), with search centering, zoom/fit controls, an entity/relationship detail inspector, and an operator-only stored inventory view.
3. **Bidirectional Qualitative & Quantitative Reasoning (`Advanced reasoning`):**
   - **Purpose:** Lets users run focused forward ("What happens if X changes?") and backward ("What needs to change to achieve goal Y?") inquiries. Quantitative mode validates assumptions and operating bounds, handles unit conversions (including absolute temperature vs. temperature differences), evaluates changes, solves backward variable ranges, computes local sensitivity/elasticity, and exports structured JSON reports.
4. **Guided Source Research (`Research` & `Source registry`):**
   - **Purpose:** Lets users query up to 15 free scientific portals across 5 source categories (**Research Papers**, **Patents**, **Datasheets**, **Engineering Reports**, **Scientific Data**), preview multi-layer query plans, monitor a 7-stage discovery/collection/temp-storage/preprocessing/extraction/evaluation/cleanup telemetry strip, and inspect adapter health and full-text vs. metadata-only status.
5. **Evidence Audit & Data Quality (`Evidence audit`):**
   - **Purpose:** Preserves scientific accountability by letting operators inspect extracted claims, relationship types, verification badges (`VERIFIED_PASSAGE`, `INSUFFICIENT_EVIDENCE`, owner approvals vs. automated evidence decisions), quantitative contradictions, and verbatim supporting quotes in a master-detail library.
6. **Engineering & Innovation Reports (`Reports`):**
   - **Purpose:** Surfaces automatically synthesized candidate opportunities (always clearly flagged as `HYPOTHESIS_REQUIRING_VERIFICATION`) alongside a structured **Report Composer** supporting custom report types (*Innovation Opportunities*, *Product Analysis*, *Technology Impact*, *Backward Constraints*, *Material Comparisons*, *Knowledge Gaps*) with downloadable HTML export.
7. **Knowledge Gap Detection (`Knowledge gaps`):**
   - **Purpose:** Scans the approved graph for missing structural links, missing material properties, missing physical principles, or weak evidence coverage, turning blind spots into prioritized research tasks.
8. **Document Provenance & Lifecycle (`Documents`):**
   - **Purpose:** Tracks every ingested paper, patent, or report, its SHA-256 provenance, extraction progress, and temporary file retention/release state.

### Autonomous & Operational Governance Features
9. **Autonomous Forger Research Scheduler (`Research scheduler`):**
   - **Purpose:** Coordinates continuous background intelligence across 14 engineering domains using four operating modes: **Mode A** (New Technology Discovery), **Mode B** (Knowledge Gap Research), **Mode C** (Cross-Domain Coupling), and **Mode D** (User-Directed Research Objectives), with start/pause/resume/stop/single-cycle controls, rate/cycle limits, and a multi-worker database lease.
10. **Persistent Background Job Queue (`Job history`):**
    - **Purpose:** Manages long-running discovery, collection, and extraction jobs with database checkpoints, chunk-level progress, pause/resume/cancel, retry of failed documents, stale-job archiving, and per-job candidate trace inspection.
11. **AI Gateway & Quota Telemetry (`AI usage`):**
    - **Purpose:** Routes requests between interactive and background workloads with strict free-tier budget tracking and automatic fallback between local Ollama (`qwen3:4b` / `qwen2.5:1.5b`) and opt-in cloud models (Groq / Gemini), preventing silent overspend or cloud hangs.

### Direct-Route Administrative & Supporting Utilities
*(Retained and fully operational via direct URL hashes `#chat`, `#storage`, `#diagnostics`, though intentionally hidden from the streamlined primary sidebar navigation)*
12. **Conversational Research Assistant (`#chat`):** Multi-session technical Q&A using 13 backend knowledge-graph and math tools (with deterministic local retrieval fallback when AI providers are offline).
13. **Temporary Storage & Database Backups (`#storage`):** Monitors Supabase private temporary bucket capacity, enforces multi-gate safe deletion of reviewed source files, and triggers protected DB backups.
14. **Development Status (`#diagnostics`):** Checks live database health, graph approval coverage, paused/failed jobs, Groq/Ollama availability, Supabase storage reachability, and recent browser API failures in development mode.

---

## 10. Complete User Journey and Workflow (How the Platform Creates a "Chain Reaction")

### A. End-to-End User Journey
1. **Investigate (`#workspace`):** An engineer types a design question or proposed change into **Analyze** and submits.
2. **Trace & Separate Truth (`Analyze` Results):** Within seconds, the system matches concepts across aliases and presents an editorial analysis report showing:
   - What is **already proven** across the 6 layers (downstream paths, upstream dependencies, structural architecture, measurements, verified source passages, and interactive equations), alongside
   - What is **missing or unverified** (broken chains, missing equations, or unestablished application contexts).
3. **Quantify (`Analyze` / `Advanced reasoning`):** If an approved mathematical model links to the topic, the user enters baseline and proposed values (e.g., thermal conductivity or current) and verifies exact physical impact or required design bounds—complete with sensitivity metrics and feasibility warnings.
4. **Discover Missing Details (`Research` + `Job history`):** If knowledge gaps remain, the user clicks **Research missing details** (or starts a custom query in **Research**). A persistent background job queries the selected free public portals, downloads eligible files cleanly, neutralizes untrusted text, extracts 6-layer candidates in resumable chunks, and uploads temporary raw documents safely.
5. **Automatically Verify & Ground (`Evidence audit`):** Deterministic evidence rules check every extracted entity, relationship, measurement, and equation against exact verbatim document passages, checking unit validity and detecting >20% contradictions. Only grounded claims promote to the approved Knowledge Graph; unsupported claims are marked insufficient evidence rather than silently polluted into results.
6. **Re-Analyze & Watch the Chain Reaction Grow:** The user reruns analysis or opens the **Knowledge graph** / **Reports** view—now seeing newly connected paths linking materials to mechanisms, subsystems, and product performance, along with newly revealed secondary gaps to guide the next cycle.

### B. System Workflow Demonstrations (Conceptual Walkthroughs)

#### Demonstration 1: Qualitative Discovery & Evidence Chain Reaction (e.g., *Floating Treatment Wetlands for Stormwater Nitrate Removal*)
1. **User Action:** User enters *"Install a floating treatment wetland in a stormwater retention pond. How do root surface area and hydraulic residence time affect nitrate removal?"* in **Analyze**.
2. **Initial Gap Response:** If the graph initially lacks causal links between `Root Surface Area`, `Hydraulic Residence Time`, and `Nitrate Removal`, the report displays structural links it already knows (`Floating Treatment Wetland` $\rightarrow$ `Root Zone`) and explicitly flags *"Missing knowledge & uncertainty"* instead of inventing answers.
3. **Deliberate Research Trigger:** User clicks **Research missing details**. The backend launches a `DISCOVERY_AND_EXTRACTION` job across academic/technical portals (`OpenAlex`, `arXiv`, `Europe PMC`, etc.).
4. **Pipeline Execution:** Collected PDFs/articles are hashed (SHA-256 deduplication), sanitized, parsed (preserving ligatures, chemical formulas like $\text{NO}_3\text{-N}$, and measurements like `64%`, `0.45 m/day`, `1.85 g/m2/day`), temporarily held in private storage, and processed by the AI extractor.
5. **Validation Gate:** The evidence engine verifies that the extracted claim *"Hydraulic residence time influences nitrate removal"* appears verbatim in a reviewed paper passage, validates units, links the extracted first-order decay formula ($C = C_0 e^{-kt}$), promotes verified items to the approved graph, and queues temporary raw files for safe cleanup.
6. **Updated Analysis Result:** Rerunning the query now traces the complete multi-hop chain, clusters equivalent terms (`Floating Treatment Wetland`, `FTW System`), displays deduplicated engineering measurements, renders the subgraph with solid causal arrows and dashed structural edges, and verifies that `stormwater retention pond` matches the evidence's application scope.

#### Demonstration 2: Deterministic Quantitative Forward & Backward Reasoning (e.g., *1D Thermal Conduction Design Bound*)
1. **Scenario Context:** An engineer wants to evaluate heat transfer through a component governed by 1D steady-state Fourier conduction: $\dot{Q} = k A \Delta T / L$.
2. **Applicability Gate:** Before calculating anything, the engine checks required assumptions (`steady_state=True`, `one_dimensional=True`, `constant_conductivity=True`) and verifies physical bounds (e.g., $k \in [0.1, 500]\text{ W/(m}\cdot\text{K)}$) and temperature-difference units (`20 degC` difference $\rightarrow 20\text{ K}$, not $293.15\text{ K}$).
3. **Forward Check:** Increasing thermal conductivity $k$ from $10$ to $15\text{ W/(m}\cdot\text{K)}$ ($L = 20\text{ mm} \rightarrow 0.02\text{ m}$, $A = 0.01\text{ m}^2$, $\Delta T = 20\text{ K}$) deterministically computes baseline $\dot{Q} = 100\text{ W}$, proposed $\dot{Q} = 150\text{ W}$ ($+50\%$), and sensitivity $\partial\dot{Q}/\partial k = 10$ (elasticity $= 1.0$).
4. **Backward Constraint Solve:** Setting target $\dot{Q} \ge 150\text{ W}$ solves symbolically and verifies $k \ge 15.0\text{ W/(m}\cdot\text{K)}$. If the designer restricts the candidate alloy to $k \in [100, 250]\text{ W/(m}\cdot\text{K)}$ while demanding $\dot{Q} \ge 5000\text{ W}$, the solver returns `NO_FEASIBLE_SOLUTION` cleanly rather than hallucinating an impossible design.

---

## 11. Conceptual System Architecture

```mermaid
flowchart TB
  subgraph UI["1. Presentation & Workspace Layer (Web UI)"]
    W1["Analyze & Reports"]
    W2["Research & Knowledge Graph"]
    W3["Evidence Audit & Gaps"]
    W4["Advanced Reasoning & Operations"]
  end

  subgraph API["2. API Gateway & Access Control Layer"]
    R1["REST Endpoints & Role-Based Access (Member vs Operator)"]
    R2["Security Guards (SSRF, Input Sanitization, CSRF, Secret Masking)"]
  end

  subgraph ORCH["3. Research & Discovery Subsystems"]
    J1["Persistent Job Queue & Forger Orchestrator (Modes A-D)"]
    S1["15 Free Public Source Adapters (5 Categories)"]
    D1["Document Pipeline (25MB Cap, SHA-256, Sanitizer, MathML)"]
    ST["Temp Cloud Storage & Safe Deletion Outbox"]
  end

  subgraph AI["4. Dual-AI & Validation Core"]
    GW["Central AI Gateway & Quota Manager (Ollama First, Free-Tier Cloud Fallback)"]
    EX["Structured 6-Layer Knowledge Extractor (Resumable Chunks + Cache)"]
    EV["Automatic Evidence Validator (Verbatim Passages, Units, Contradictions)"]
  end

  subgraph STORE["5. Authoritative Persistence & Graph"]
    DB["30-Table Relational Database (Supabase PostgreSQL / Local SQLite)"]
    KG["6-Layer Knowledge Graph (NetworkX + Optional Neo4j Mirror)"]
  end

  subgraph REASON["6. Deterministic Reasoning & Synthesis"]
    F1["Forward Impact & Backward Constraint Graph Engines"]
    M1["SymPy + Pint Quantitative Solver, Applicability & Sensitivity Engine"]
    OP["Gap Detector, Report Builder & Hypothesis Opportunity Engine"]
  end

  UI --> API
  API --> ORCH
  API --> REASON
  ORCH --> AI
  S1 --> D1 --> ST
  D1 --> EX
  GW --> EX --> EV --> DB --> KG --> REASON
```

### Component Responsibilities (Conceptual Summary)

- **Presentation & Editorial Workspace:** Responsive web interface organized into a collapsible fixed sidebar (`12` primary destinations) plus `3` direct utility routes, presenting Monograph Navy hierarchy, pastel layer indicators, interactive graph canvas, and mobile navigation drawer.
- **API & Security Layer:** Exposes REST capabilities while enforcing loopback/HTTPS boundaries, member vs. operator RBAC, prompt-injection sanitization of external text, SSRF protection against private/internal IPs, and secret redaction in logs.
- **Universal Source & Document Pipeline:** Abstracts heterogeneous scientific portals behind uniform rate-limit/health interfaces, fetches eligible PDFs/pages safely, deduplicates via SHA-256, parses math notation, and governs temporary storage lifecycles.
- **Dual-AI Gateway & Quota Governance:** Prioritizes interactive chat over background autonomous tasks, keeps inference zero-cost by favoring local Ollama models, and tracks database-backed rate/token budgets before touching cloud APIs.
- **Evidence Validation & Relational/Graph Store:** Acts as the system's "epistemic firewall"—evaluating extracted facts against verbatim passages and physical units, storing full audit trails across 30 relational tables, and projecting only approved entities and causal/structural edges into the in-memory graph.
- **Deterministic Reasoning & Reporting Engine:** Traverses multi-hop causal chains, merges alias variants, checks equation applicability and dimensional units, solves algebraic constraints safely, identifies missing knowledge, and compiles exportable reports.

---

## 12. Technologies Used and Why They Are Relevant

| Layer / Role | Technology | Why It Was Chosen |
|---|---|---|
| **Backend Web & API** | Python + FastAPI + Uvicorn + Pydantic | Fast validation, strict data contracts, async/threaded background coordination, and clean REST routing. |
| **Database & Persistence** | SQLAlchemy + Supabase PostgreSQL (+ SQLite for tests/local dev) | Portable 30-table relational model allowing shared multi-laptop PostgreSQL persistence in production and zero-setup isolated SQLite during automated testing. |
| **Temporary Document Lifecycle** | Supabase Private Storage Bucket | Stores raw downloaded research files briefly during extraction and enables auditable automated deletion after verification, minimizing storage footprint and respecting publisher boundaries. |
| **Knowledge Graph Traversal** | NetworkX (+ optional Neo4j driver) | Sub-millisecond in-memory multi-hop forward/backward path traversal without heavy external infrastructure requirements, with an optional graph-DB mirror path. |
| **Quantitative Engineering Math** | SymPy + Pint + NumPy | Ensures exact symbolic solving, unit conversions, dimensional safety, and sensitivity calculus—eliminating LLM math hallucinations. |
| **AI Extraction & Assistance** | Local Ollama (`qwen3:4b`, `qwen2.5:1.5b`) + optional Groq / Gemini | Local-first quantized models provide private, zero-marginal-cost inference; centralized gateway routing isolates interactive queries from background tasks under strict free-tier caps. |
| **Document Parsing & Security** | `pypdf`, HTTPX, MathML converter, allowlisted AST parser | Safely extracts scientific text and fractional formulas across heterogeneous web formats without arbitrary code execution. |
| **Frontend Workspace & Graph UI** | HTML5, CSS3 (Monograph Design System, Tailwind utilities, bundled WOFF2 fonts), Vanilla JS, Vis.js | Lightweight single-file SPA with zero build-step complexity, responsive mobile-to-desktop layout, local typography reliability, and interactive graph exploration. |
| **Testing & Quality Assurance** | `pytest`, leakage-isolated evaluation runner, headless browser CDP checks | Verifies API contracts, security guards, deterministic math acceptance (`T01`–`T32`), retrieval benchmarks, and visual responsiveness. |

---

## 13. What Makes This Project Innovative or Different

1. **Strict Epistemic Accountability:** Instead of blurring retrieved facts, model guesses, and final conclusions together like generic chatbots, ChainReaction maintains explicit provenance states—separating verified passage-backed claims from candidate extractions, insufficient-evidence records, and hypothetical innovation opportunities.
2. **Bidirectional Six-Layer Ontology with Causal vs. Structural Separation:** Generic graphs treat every link equally, which creates false conclusions when following "part of" structural links as physical cause-and-effect. ChainReaction separates structural composition from causal propagation across six engineering layers.
3. **LLM for Reading, Symbolic Physics Engine for Calculating:** AI never performs engineering arithmetic. Equations extracted from literature are validated through an allowlisted AST, checked for unit dimensions (`Pint`) and physical assumptions, and solved deterministically (`SymPy`).
4. **Zero-Paid-API Architecture with Continuous Autonomous Growth:** Combines 15 free public data portals, local Ollama inference, persistent quota reservation, and fail-closed billing defaults—meaning it does not depend on paid subscriptions to operate or improve.
5. **Privacy- & Copyright-Conscious Document Lifecycle:** Raw downloaded files are treated as ephemeral intermediate artifacts—deduplicated, scanned for prompt injection, temporarily uploaded, verified against extracted passages, and cleanly purged via an auditable outbox once knowledge is durably persisted.

---

## 14. Current Development Status

* **Software Version:** `3.0.0` (verified in active codebase and runtime config).
* **Active Deployment Shape:** Functional local/team full-stack platform (`run.py` web/API server + optional `worker.py` standalone Forger daemon), configured for shared Supabase PostgreSQL + Storage (with automatic local SQLite test fallback) and local-first Ollama with opt-in Groq cloud research extraction.
* **UI/UX State:** Recently upgraded to **MONOGRAPH — POLYCHROME EDITION V2** (collapsible fixed desktop sidebar with 12 streamlined primary items + 3 direct-route utilities, responsive mobile drawer, and 320px–1920px mobile compatibility), committed and pushed on `main` (`8198917`).
* **Verification Evidence Observed in Workspace:**
  * Comprehensive offline test suite documented at **150 passed, 0 failed** (`docs/SESSION_CHANGES_SUMMARY.md`, 2026-12-10, excluding live external network tests).
  * Targeted post-UI-refinement regression run (`tests/test_private_access.py`, `test_config_and_security.py`, `test_reasoning_acceptance_t01_t32.py`, `test_jobs_and_api.py`): **45 passed, 2 failed** (the 2 failures in `test_jobs_and_api.py` expect $\ge 10$ graph nodes and $\ge 1$ opportunity against an unseeded empty isolated test DB fixture).
  * Leakage-isolated offline evaluation package (`datasets/evaluation/` v1.0.0, snapshot `snap-db12d4609af5b8b6`) runs end-to-end across 12 scenarios (`dev` + `test`) in 3 domains (Blue LED, 1D thermal conduction, Joule heating), passing 3/3 quantitative accuracy checks within tolerance and outperforming/matching baselines on precision/recall at $K=5$ (`0.1143`).
  * Live environment telemetry during recent checks synchronized **425 approved graph nodes and 82 edges** at startup (`403` causal-view entities / `30` causal relationships rendered on the Knowledge Graph explorer, `268` documents / `1,565` evidence records checked earlier on Diagnostics), while local Ollama (`127.0.0.1:11434`) and the `supabase` Storage client dependency/bucket were unavailable in the global Python runtime (causing temporary bucket operations and Ollama fallbacks to defer cleanly).

---

## 15. Completed, Partially Completed, and Pending Features

> *Note on Older Documentation:* Some early-phase root files (such as `ARCHITECTURE.md` and `USER_GUIDE.md`) still reference 14 source adapters, Gemini-only extraction, manual approve/reject buttons, or Google Drive archiving. Those mechanisms were subsequently upgraded in the active codebase to **15 adapters**, **Ollama/Groq/Gemini dual-AI routing**, **automatic rule-based evidence evaluation (`410 Gone` on legacy manual review endpoints)**, and **Supabase Storage auto-cleanup**.

### Completed & Tested Capabilities
- Six-layer engineering ontology schemas (`app/models/schemas.py`) and 30-table relational ORM (`SQLAlchemy`, PostgreSQL + SQLite).
- Bidirectional forward impact & backward constraint traversal with alias grouping and structural/causal separation.
- Deterministic `SymPy` + `Pint` quantitative reasoning engine (`T01`–`T32` acceptance suite passing): applicability, bounds, unit conversions, sensitivity, multi-root ambiguity, and infeasibility detection.
- Automated evidence validation engine (`VERIFIED_PASSAGE` checking, ligature/MathML normalization, unit validation, contradiction flagging, legacy quarantine).
- Natural-language **Innovation Analysis** endpoint & editorial report generation (11 sections + HTML download).
- Persistent checkpointed job queue (`DISCOVERY_AND_EXTRACTION`, `DISCOVERY_AND_COLLECTION`, `EXTRACTION`), chunk-level resume, stale job recovery, and standalone `worker.py`.
- Autonomous `MasterOrchestrator` (Modes A–D, 14 seeded engineering domains, scheduler lease).
- Dual-AI Gateway with quota reservation, fail-closed cloud defaults, and circuit breakers.
- Private-team access control (`member` vs. `operator` RBAC, CSRF protection) and input/SSRF security hardening.
- Leakage-isolated benchmark package (`evaluation/` + `datasets/evaluation/`).
- **MONOGRAPH — POLYCHROME EDITION V2** responsive web UI across 15 functional views (`320px` mobile to `1920px` desktop, fixed desktop sidebar, mobile navigation drawer).

### Partially Completed / Environment-Dependent Capabilities
- **External Source Adapters (`15` registered):**
  - *Operational:* `OpenAlex`, `arXiv`, `Crossref`, `Europe PMC`, `NASA NTRS`, `PubChem` (subject to external API rate limits/availability).
  - *Metadata-Only or Cached/Static:* `Crossref`, `NIST Technical Publications`, and `Manufacturer Datasheet Portal` return metadata/verified PDF URL probes without bundling full-text scraping; `NIST Fundamental Physical Constants` uses a static 10-constant reference set; `Materials Project` uses a 7-material cache unless a `MATERIALS_PROJECT_API_KEY` is supplied.
  - *Disabled Automated Search:* `WIPO PATENTSCOPE` returns empty search results because its portal requires interactive browser sessions; `PatentsView`, `Google Patents Public`, and `DOE OSTI` depend on upstream portal availability.
- **Production Quantitative Chain Coverage:** While the mathematical solver is complete, real-world live databases currently contain sparse approved causal chains linked to calculation-ready models—meaning many live queries yield rich qualitative findings, measurements, and reference equations while requiring further reviewed evidence to run end-to-end multi-hop quantitative chains automatically.
- **Local AI & Cloud Storage Connectivity:** Full autonomous extraction and temporary bucket cleanup depend on having local Ollama (`127.0.0.1:11434` with `qwen3:4b` / `qwen2.5:1.5b`) running or opt-in Groq credentials enabled, plus reachable Supabase Storage bucket credentials (`chainreaction-temp-documents`).

### Pending / Planned / Unimplemented Features
- **External Domain-Expert Review & User Study (`PENDING_EXPERT_REVIEW`):** Blinded faculty/expert evaluation of the frozen benchmark snapshot and structured user walkthrough studies have not yet been executed.
- **Multi-Laptop Shared Operations Validation:** End-to-end concurrent testing of two physical developer laptops running workers simultaneously against the shared Supabase deployment remains pending.
- **Production Public HTTPS Deployment & Clean Repository Export:** Full production container/reverse-proxy HTTPS cutover and removal of historical tracked `storage/` / `backups/` artifacts prior to public release remain outstanding.
- **Explicitly Unimplemented Future Enhancements:** Vector/semantic embedding retrieval (currently relies on SQL alias/keyword matching + graph traversal), default active Neo4j graph mirroring (`NEO4J_ENABLED=False`), and physical iOS/Android hardware QA (verified so far via headless Chromium/Edge responsive emulation).

---

## 16. Future Scope and Possibilities

*(Clearly proposed enhancements—not yet implemented)*

1. **Completed Expert Validation & Expanded Benchmarks:** Collect external engineering-faculty scoring on the evaluation snapshot and add larger multi-domain case studies (electrochemistry, fluid mechanics, structural design).
2. **Semantic / Vector Hybrid Retrieval:** Add vector embeddings alongside exact SQL alias and graph traversal once corpus size grows into tens of thousands of passages.
3. **Dense Multi-Hop Quantitative Model Binding:** Expand automated extraction and reviewer tooling to bind extracted literature equations directly to Layer 6 model schemas so multi-hop quantitative chains trigger seamlessly on live topics.
4. **Scaled Neo4j Enterprise Graph & Team Collaboration:** Enable Neo4j synchronization for multi-million-edge deployments along with multi-user workspace annotations and shared review queues.
5. **Cross-Simulator Integration:** Connect verified quantitative models to external FEA/SPICE/CAD parameter workflows using exported constraint JSON envelopes.

---

## 17. Current Limitations and Challenges

1. **Dependence on Free External Portals & Rate Limits:** Several public APIs throttle requests, change endpoints, or expose only abstracts/metadata rather than full-text PDFs—limiting how fast the graph grows automatically without publisher subscriptions.
2. **Local Compute & Free-Tier Cloud Constraints:** Running structured 6-layer extraction cleanly requires either a local machine running Ollama (`8–16 GB` RAM recommended for `qwen3:4b`) or strict pacing within free-tier Groq/Gemini token budgets.
3. **Cold-Start / Sparse Quantitative Graph Density:** Because the system refuses to promote unverified AI guesses into the approved graph, newly explored domains initially surface structural links, reference equations, and explicit knowledge gaps until enough verified passages accumulate.
4. **Small Evaluation Benchmark Sample Size:** The leakage-isolated evaluation dataset (`24` entities, `27` edges, `12` scenarios across `3` domains) demonstrates engine mechanics cleanly but is too small to make broad statistical claims of superiority over commercial tools.
5. **Storage & Deployment Operational Readiness:** Temporary Supabase Storage connectivity must be healthy for remote temp-file lifecycle automation; otherwise `storage/status` telemetry degrades or times out while the rest of the workspace continues functioning.
6. **Physical Mobile Device Testing Outstanding:** Responsive compatibility from `320px` to `1920px` (including landscape and zoom fallback) has been verified through headless browser device emulation, whereas physical touch/keyboard testing on real iOS and Android devices remains a worthwhile final verification step.
