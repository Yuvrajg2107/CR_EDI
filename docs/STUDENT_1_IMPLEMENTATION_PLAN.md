# Student 1 — Detailed Implementation Plan (M2–M7)

**Assignment:** Student 1 — Core Reasoning Engine and Quantitative Engineering Implementation  
**Prerequisite:** Milestone M1 audit completed; no core source files or `chainreaction.db` modified in M1.

---

## 1. Proposed Reasoning Engine Architecture

All new deterministic reasoning modules will live under `app/reasoning/` (extending existing `app/reasoning/forward_impact.py`, `backward_constraint.py`, `math_engine.py`, `gap_detector.py`) and integrate with `app/api/routes.py` and `app/web/index.html` without breaking existing endpoints or requiring Ollama/Gemini/Groq.

```text
app/reasoning/
  contracts.py              # Pydantic v2 typed Scenario, Step, Path, Applicability, ReasoningResult
  errors.py                 # Standardized result codes (OK, MISSING_INPUT, UNIT_MISMATCH, etc.)
  semantics.py              # ControlledPredicate -> causal/structural/constraint/model registry
  repository_adapter.py     # Read-only pinned snapshot loader (APPROVED-only default)
  units.py                  # Pint unit registry, conversion trace, delta-T vs abs-T, dim checks
  expression_validator.py   # Allowlisted AST / SymPy expression parser & safety bounds
  model_registry.py         # Reviewed model definitions, parameter bindings, constraints
  applicability.py          # Centralized pre-calculation validator (policy, inputs, units, bounds)
  solver.py                 # Deterministic evaluation + 1-unknown symbolic/bounded solving + roots
  sensitivity.py            # Symbolic / finite-difference dy/dx and elasticity
  ranking.py                # Versioned deterministic path ranking (supported -> unresolved -> len -> ID)
  forward_impact.py         # Extended ForwardImpactEngine (quantitative + qualitative + cycles)
  backward_constraint.py    # Extended BackwardConstraintEngine (targets, solving, forward verification)
  service.py                # ReasoningOrchestrator & evaluation-ready JSON export
```

**Dependency Addition (M2):** Add `pint>=0.24.0` to `requirements.txt` (verify Python 3.12 compatibility). Reuse existing `sympy==1.14.0`, `networkx==3.7`, `pydantic==2.14.3`.

---

## 2. Detailed Milestone Sequence (M2–M7)

### M2: Quantitative Core & Validation (WP1, WP2, WP3)
1. **Dependency & Contracts:** Install/pin `pint`, create `app/reasoning/errors.py`, `contracts.py`, `semantics.py`, `repository_adapter.py`.
2. **Unit & Dimensional Engine (`units.py`):**
   - Canonical unit normalization with conversion trace (original -> canonical).
   - Dimensional consistency verification across equation LHS/RHS.
   - Offset-temperature handling (`delta_degC` / `K` difference vs absolute `degC` / `K`).
3. **Safe Expression Validator & Model Registry (`expression_validator.py`, `model_registry.py`):**
   - Replace raw string `sympify()` execution with an allowlisted AST parser (arithmetic `+ - * / **`, safe math functions `exp, log, sqrt, sin, cos`, no arbitrary attributes/calls/dunders) + node/depth/exponent limits.
   - Support structured model specs with explicit `parameter_id`, `unit`, `assumptions`, `validity_range`, and `constraints`.
4. **Centralized Applicability Validator (`applicability.py`) & Deterministic Solver (`solver.py`):**
   - Enforce all 10 WP3 checks (approval policy, missing vs zero, finite values, units, dimensions, assumptions, validity bounds, domain singularities, bounded execution, residual check).
   - Implement baseline vs changed evaluation (absolute delta + relative change with zero-baseline guard) and 1-unknown algebraic solving with multi-root reporting and forward-substitution verification.
5. **Tests:** Isolated synthetic fixtures covering T01–T08, T10–T12, T23, T26, T27.

### M3: Mechanism-Aware Forward Impact Propagation (WP4)
1. **Semantic Dependency Filtering:** Use `semantics.py` so structural predicates (`contains`, `made_of`, `consists_of`) provide structural context without fabricating causal effects unless a supported influence/mechanism link exists (T14).
2. **Quantitative + Qualitative Traversal:** Extend `ForwardImpactEngine` with path-local cycle detection (T15), multi-branch retention (T16), convergence non-double-counting (T19), qualitative-only step recording (T17), unresolved step halting (T18), and `search_truncated` budget tracking (T28).
3. **Tests:** Synthetic forward scenarios covering T13–T19, T28, T29.

### M4: Constraint-Based Backward Bottleneck Reasoning (WP5)
1. **Target Parsing & Incoming Semantic Traversal:** Support comparator targets (`>=`, `<=`, `=`) with units, adjustable vs fixed parameters, and feasible bounds.
2. **Model Inversion & Verification:** Solve 1-unknown models, handle negative coefficients / non-monotonic inequalities (T24), detect underdetermined multi-unknown cases (T22), filter infeasible bounds (T21), and verify boundaries via forward substitution (T20).
3. **Tests:** Synthetic backward scenarios covering T20–T24, T28, T29.

### M5: Sensitivity, Ranking, API & UI Integration (WP6, WP7)
1. **Sensitivity (`sensitivity.py`):** Compute local `dy/dx` (symbolic + finite-difference verification) and dimensionless elasticity `(x/y)*(dy/dx)` inside validity bounds (T25).
2. **Evidence Trail & Ranking (`ranking.py`):** Attach exact relationship IDs, evidence IDs, model IDs, and conflict detection (T09). Implement deterministic ranking (`supported_conditional` > `qualitative_supported` > `partially_unresolved` > `unresolved` > `infeasible`).
3. **API & UI:** Add `/api/v1/reasoning/v2/forward`, `/api/v1/reasoning/v2/backward`, `/api/v1/reasoning/models/{model_id}`, `/api/v1/reasoning/models/{model_id}/evaluate`, and JSON evaluation export while preserving existing `/api/v1/reasoning/forward` and `/backward` compatibility. Update `app/web/index.html` Impact & Constraints tab to display units, calculated steps, assumptions, evidence IDs, unresolved reasons, and JSON export.
4. **Tests:** T09, T25, T29, T30, T31, T32.

### M6: Real Scenario Integration (WP8 / T33)
1. Load Student 2's reviewed/approved reference dataset into an isolated or reviewed DB snapshot (never auto-approving unverified candidates).
2. Execute both forward and backward scenarios, export JSON results, and resolve engine defects without altering reference labels.

### M7: Handover & Joint Demonstration (WP8)
1. Final regression/security checks, update `docs/reasoning_engine.md`, `docs/api_contract.md`, `docs/test_report.md`, and run the 6-point final demonstration (§16.3).

