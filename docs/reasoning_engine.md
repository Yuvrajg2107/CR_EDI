# ChainReaction — Mechanism-Aware Bidirectional Reasoning Engine (`app/reasoning/`)

**Status:** Implemented (M2–M5, M7 verified; M6/T33 blocked on Student 2 reviewed dataset)  
**AI Independence:** Runs 100% deterministically without Ollama, Gemini, Groq, or any LLM.

---

## 1. Architecture & Modules

| Module | Responsibility |
|---|---|
| `app/reasoning/errors.py` | Standardized `ReasoningStatusCode` (13 codes) and `EpistemicStatus` (`supported_conditional`, `qualitative_supported`, `partially_unresolved`, `unresolved`, `infeasible`). |
| `app/reasoning/contracts.py` | Pydantic v2 typed schemas (`QuantityValue`, `MathematicalModelSpec`, `CalculationTrace`, `SensitivityResult`, `ReasoningForwardRequest`, `ReasoningBackwardRequest`, `ReasoningResult`, etc.). |
| `app/reasoning/units.py` | Pint (`pint==0.26.2`) unit normalization, conversion traces, dimensional consistency, and distinct `temperature_difference` vs `temperature` offset handling. |
| `app/reasoning/expression_validator.py` | Strict allowlisted Python `ast.parse(mode='eval')` compiler to SymPy (`sympy==1.14.0`) with depth (`<=12`), node (`<=80`), length (`<=500`), and exponent (`<=100`) bounds. Never uses `eval`, `exec`, or raw `sympify`. |
| `app/reasoning/model_registry.py` | Validates models at registration and safely adapts `APPROVED` SQLite `MathematicalModelModel` rows without mutating DB state. |
| `app/reasoning/applicability.py` | Centralized WP3 validator checking approval policy, evidence, required context/assumptions, finite inputs, unit conversion, equation dimensional consistency, domain bounds, and validity intervals. |
| `app/reasoning/solver.py` | Deterministic baseline/changed evaluation (`evaluate_model_spec`) and 1-unknown algebraic solving (`solve_for_unknown`) with root filtering, inequality direction handling, and forward-substitution verification. |
| `app/reasoning/semantics.py` | `PREDICATE_SEMANTICS_REGISTRY` separating `causal_influence` and `parameter_dependency` from `structural` (`contains`, `made_of`, `consists_of`), `principle`, and `model_binding` links. |
| `app/reasoning/repository_adapter.py` | Read-only `KnowledgeSnapshot` loader with deterministic SHA-256 `graph_snapshot_id`. |
| `app/reasoning/sensitivity.py` | Symbolic `dy/dx`, central finite-difference verification, and dimensionless elasticity `(x/y)*(dy/dx)` with zero-denominator guard. |
| `app/reasoning/ranking.py` | Transparent deterministic path ranking (`provisional-deterministic-v1`). |
| `app/reasoning/forward_impact.py` | Extended `ForwardImpactEngine` with path-local cycle detection, branch preservation, convergence non-double-counting, and budget truncation. |
| `app/reasoning/backward_constraint.py` | Extended `BackwardConstraintEngine` with comparator solving (`>=`, `<=`, `=`), underdetermined detection, and infeasibility reporting. |
| `app/reasoning/service.py` | `ReasoningService` orchestrator and JSON evaluation exporter. |
| `app/reasoning/fixtures.py` | Isolated synthetic conduction fixture (`demo.conduction.v1`, `fixture_only=true`). |

## 2. Known Limitations
1. Production `chainreaction.db` currently lacks `APPROVED` causal influence edges, `APPROVED` entity properties, and populated `validity_range`/`boundary_conditions` on models.
2. Solver supports explicit algebraic equations and 1-unknown symbolic inversion; coupled multi-equation systems and PDEs are out of scope.
3. Ranking policy (`provisional-deterministic-v1`) awaits Student 2 sign-off for formal evaluation.

