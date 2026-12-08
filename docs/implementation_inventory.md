# ChainReaction of Innovation — Implementation Inventory (Milestone M1)

**Prepared:** 2026-12-08  
**Assignment:** Student 1 — Core Reasoning Engine and Quantitative Engineering Implementation (`docs/Student_2_Technical_Task_Report.md`)  
**Scope:** Read-only audit of existing repository, database, and runtime configuration. No production DB rows or core engine modules were modified.

---

## 1. Runtime & Dependency Inventory

| Component | Status | Actual Version / Detail |
|---|---|---|
| Python Runtime | Installed | Python 3.12.10 (`D:\Python\Python312\python.exe`) |
| FastAPI / Pydantic / SQLAlchemy | Installed | `fastapi==0.163.1`, `pydantic==2.14.3`, `sqlalchemy==2.1.8` |
| Graph Library (`networkx`) | Installed | `networkx==3.7` (`nx.DiGraph` in `KnowledgeGraphManager`) |
| Symbolic Math (`sympy`) | Installed | `sympy==1.14.0` (`SafeMathReasoningEngine`) |
| Scientific Arrays (`numpy`) | Installed | `numpy==2.5.4` |
| Unit Engine (`pint`) | **NOT INSTALLED** | Must be added to `requirements.txt` (or implemented via Pint/equivalent) in M2 |
| Numerical SciPy (`scipy`) | **NOT INSTALLED** | Optional; not required for MVP algebraic solver |
| Testing (`pytest`) | Installed | `pytest==9.2.0` |
| Web Application | Running | `http://127.0.0.1:8000` (`\api\v1\overview` healthy) |
| Local AI (Ollama) | Running | `http://127.0.0.1:11434`, `qwen3:4b` (Chat & Forger), `qwen2.5:1.5b` (lightweight) |

---

## 2. Existing Source Modules & Reusable Components

### 2.1 Six-Layer Knowledge Graph & Synchronization
- **File:** `app/graph/manager.py`
  - **Class:** `KnowledgeGraphManager` (singleton `graph_manager`)
  - **Storage:** In-memory `nx.DiGraph` (with optional Neo4j driver if `NEO4J_ENABLED=True`).
  - **Approval Gate:** `add_entity()` and `add_relationship()` enforce `review_status == "APPROVED"` unless `settings.ALLOW_UNVERIFIED_GRAPH_WRITES` is enabled. `get_subgraph(..., approved_only=True)` filters to `APPROVED` nodes/edges.
  - **Reusable:** `get_subgraph()`, `find_all_paths()`.
  - **Gap:** Nodes are keyed by `entity.name` rather than stable `entity.id`; edge attributes store `predicate`, `explanation`, `evidence_passage`, `review_status`, but lack `relationship_type` semantics (`CAUSAL` vs `STRUCTURAL`), `effect_sign`, `conditions`, `model_ids`, or `evidence_ids`.
- **File:** `app/agents/db_integrator.py`
  - **Class:** `DatabaseIntegrationAgent` (singleton `database_integration_agent`)
  - **Method:** `sync_approved_to_graph(db)` loads `APPROVED` entities and relationships from SQLite into `graph_manager`.

### 2.2 Reasoning Engines
- **File:** `app/reasoning/forward_impact.py`
  - **Class:** `ForwardImpactEngine` (singleton `forward_impact_engine`)
  - **Method:** `analyze_impact(starting_entity, property_change_description, db=None) -> ForwardImpactResult`
  - **Behavior:** Cycle-safe BFS (`max_hops=5`, `max_paths=10`) over `UPWARD_OUTGOING_PREDICATES` and `UPWARD_INCOMING_PREDICATES`, checking `review_status == "APPROVED"`. Fetches `APPROVED` mathematical models by `entity_id` or keyword overlap on `model_name`/`assumptions`.
  - **Gaps:**
    - Treats structural predicates (`contains`, `consists_of`, `made_of`, `governed_by`) as causal propagation edges.
    - `property_change_description` is free-text only; no numeric baseline, target delta, unit normalization, or quantitative propagation across steps.
    - No parameter-level qualification (`entity.parameter`), no `CONFLICTS` / `UNRESOLVED` step reporting, no ranking policy versioning, and no search truncation metadata.
- **File:** `app/reasoning/backward_constraint.py`
  - **Class:** `BackwardConstraintEngine` (singleton `backward_constraint_engine`)
  - **Method:** `analyze_bottleneck(product_name, limitation_description, db=None) -> BackwardConstraintResult`
  - **Behavior:** Downward BFS from `product_name` across `DOWNWARD_OUTGOING_PREDICATES` (`contains`, `made_of`, `governed_by`, etc.) and `DOWNWARD_INCOMING_PREDICATES`, collecting `APPROVED` entities, `APPROVED` properties, and `APPROVED` mathematical model variable definitions.
  - **Gaps:**
    - Qualitative tree traversal only; does not parse target comparators (`>=`, `<=`, `=`), solve mathematical models for an unknown parameter, check feasible bounds, filter roots, or verify solutions by forward substitution.
    - Treats structural containment (`contains`, `made_of`) as sufficient to assert subsystem/component/material constraints.
- **File:** `app/reasoning/math_engine.py`
  - **Class:** `SafeMathReasoningEngine` (singleton `safe_math_engine`)
  - **Method:** `evaluate_model(model_name, variable_values, db) -> Dict[str, Any]`
  - **Behavior:** Queries `MathematicalModelModel` where `review_status == "APPROVED"`, checks `FORBIDDEN_TOKENS`, strips LHS before `=`, sanitizes simple LaTeX (`\cdot`, `\times`, `\frac`, `\nabla` -> `grad_`), calls `sympy.sympify()`, and evaluates with `.evalf(subs=subs)`.
  - **Gaps:**
    - Uses `sympy.sympify()` on regex-transformed LaTeX strings rather than a strict allowlisted AST/expression registry (though `FORBIDDEN_TOKENS` blocks obvious builtins, `sympify` is discouraged for untrusted strings per WP2 §8.2).
    - Cannot solve for a designated unknown (backward solving), handle multiple roots, check domain singularities (`L == 0`, negative roots), convert or validate units, check dimensional consistency, or validate `assumptions`/`validity_range`/`boundary_conditions`.
    - Fails on `Fourier Law of Thermal Conduction` (`q = -k * \nabla T`) because `\nabla T` becomes `grad_T` (an unbound symbol) and on `Shockley Diode` because `e^{\frac{...}}` produces `e**(...)` where `e` is treated as a free symbol instead of `sympy.E`.
- **File:** `app/reasoning/gap_detector.py`
  - **Class:** `KnowledgeGapDetector` (singleton `gap_detector`)
  - **Method:** `detect_gaps() -> List[KnowledgeGap]` — identifies missing layers and ungrounded relationships. Reusable for gap reporting.

### 2.3 Validation, Approval & Data Quality
- **File:** `app/validation/evidence_validator.py` (`EvidenceValidationEngine`) — validates verbatim passage grounding, controlled predicates (`ControlledPredicate`), layer hierarchy direction, and property contradictions. Contains `VALID_UNITS` set (string membership only; no dimensional algebra).
- **File:** `app/validation/data_quality.py` (`generate_data_quality_report`, `quarantine_unverified_legacy_records`) — audits missing provenance and isolates legacy heuristic records to `NEEDS_REVIEW`.
- **File:** `app/api/routes.py` (`submit_review_decision` at `POST /api/v1/reviews/{target_type}/{target_id}/action`) — human approval workflow for `ENTITY`, `RELATIONSHIP`, `MODEL`, `PROPERTY` with `ReviewHistoryModel` audit trail.

### 2.4 Database Schema (`app/models/database.py` & `chainreaction.db`)
- **26 SQLite tables** in `E:\ChainReaction_Innovation_Platform\chainreaction.db`.
- Key knowledge tables:
  - `extracted_entities` (**483** rows: **13** `APPROVED`, **330** `NEEDS_REVIEW`, **140** `PENDING`)
  - `extracted_properties` (**137** rows: **0** `APPROVED`, **1** `NEEDS_REVIEW`, **136** `PENDING`)
  - `extracted_relationships` (**243** rows: **13** `APPROVED`, **207** `NEEDS_REVIEW`, **23** `PENDING`)
  - `mathematical_models` (**75** rows: **2** `APPROVED`, **70** `NEEDS_REVIEW`, **3** `PENDING`)
  - `evidence_records` (**440** rows: **75** `VERIFIED`, **26** `VERIFIED_PASSAGE`, **86** `NEEDS_REVIEW`, **252** `UNVERIFIED_HEURISTIC`, **1** `CONFLICTING_EVIDENCE`)
- **Critical DB Finding:** All 13 `APPROVED` entities are `BASELINE_SEED` (Layers 1–5; 0 Layer 6 entities). All 13 `APPROVED` relationships are structural/governing (`6 contains`, `4 made_of`, `3 governed_by`); **0** causal/quantitative influence edges (`influences`, `depends_on`, `is_modelled_by`) are `APPROVED`. **0** properties are `APPROVED`. Both `APPROVED` mathematical models (`Fourier Law of Thermal Conduction`, `Shockley Diode Characteristic Equation`) have `entity_id = NULL`, `parameters_json = NULL`, `validity_range = NULL`, and `boundary_conditions = NULL`.

### 2.5 API, Frontend & AI Integration
- **File:** `app/main.py` — FastAPI app mounting `api_router` under `/api/v1`. Seeds 13 baseline entities if DB is empty.
- **File:** `app/api/routes.py` — Existing endpoints:
  - `POST /api/v1/reasoning/forward` (query params `starting_entity`, `property_change`)
  - `POST /api/v1/reasoning/backward` (query params `product_name`, `limitation`)
  - `GET /api/v1/reasoning/gaps`
  - `POST /api/v1/math/calculate` (body `MathCalcPayload`)
  - `GET /api/v1/graph/subgraph`
- **File:** `app/web/index.html` — Single-page Tailwind/JS dashboard with **Impact & Constraints** tab (`runForwardReasoning()`, `runBackwardReasoning()`).
- **File:** `app/agents/conversational_agent.py` — Calls `forward_impact_engine`, `backward_constraint_engine`, `safe_math_engine` as tools. Must remain decoupled from deterministic core reasoning tests.
- **File:** `app/storage/` — Google Drive Desktop sync (`G:\My Drive\ChainReaction_Innovation_Storage`), `archive_manager.py`, `backup_service.py`. Preserve untouched.

