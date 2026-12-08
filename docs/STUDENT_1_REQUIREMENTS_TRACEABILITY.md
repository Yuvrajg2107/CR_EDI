# Student 1 — Requirements Traceability Matrix (Milestone M1)

**Source Specification:** `docs/Student_2_Technical_Task_Report.md` (Title: *Student 1 — Core Reasoning Engine and Quantitative Engineering Implementation*)  
**Status Legend:** `IMPLEMENTED_AND_TESTED` | `IMPLEMENTED_NOT_VERIFIED` | `PARTIALLY_IMPLEMENTED` | `NOT_IMPLEMENTED` | `BLOCKED`

---

## 1. Work Packages (WP1–WP8)

| WP | Requirement Summary | Status | Existing Code / Test References | Gap / Next Action |
|---|---|---|---|---|
| **WP1** | Graph & quantitative data contracts, typed dependency semantics, approval boundary | `IMPLEMENTED_AND_TESTED` | `app/reasoning/contracts.py`, `semantics.py`, `repository_adapter.py`, `test_reasoning_acceptance_t01_t32.py` | Complete. |
| **WP2** | Mathematical model registry and safe deterministic solver (eval + 1-unknown solve + roots) | `IMPLEMENTED_AND_TESTED` | `app/reasoning/expression_validator.py`, `model_registry.py`, `solver.py`, `math_engine.py`, `T01`–`T02`, `T10`–`T12`, `T23`, `T26` | Complete. |
| **WP3** | Units, conversions, dimensional consistency, assumptions, and validity/domain checks | `IMPLEMENTED_AND_TESTED` | `app/reasoning/units.py`, `applicability.py`, `T03`–`T08`, `T27` | Complete (`pint==0.26.2`). |
| **WP4** | Forward technology impact propagation (quantitative + qualitative + bounded traversal) | `IMPLEMENTED_AND_TESTED` | `app/reasoning/forward_impact.py`, `T13`–`T19`, `T28`, `T29` | Complete. |
| **WP5** | Backward bottleneck & target reasoning (constraints, solving, bounds, forward verification) | `IMPLEMENTED_AND_TESTED` | `app/reasoning/backward_constraint.py`, `T20`–`T24` | Complete. |
| **WP6** | Sensitivity (`dy/dx`, elasticity), evidence trail, ranking policy, and state separation | `IMPLEMENTED_AND_TESTED` | `app/reasoning/sensitivity.py`, `ranking.py`, `T09`, `T25` | Ranking policy awaiting Student 2 sign-off. |
| **WP7** | API/UI integration, machine-readable evaluation export, AI-independent execution | `IMPLEMENTED_AND_TESTED` | `app/api/routes.py`, `app/web/index.html`, `app/reasoning/service.py`, `scripts/run_reasoning_eval.py`, `T30` | Manual browser UI walkthrough documented. |
| **WP8** | Testing (T01–T33), documentation, and handover to Student 2 | `PARTIALLY_IMPLEMENTED` | `T01`–`T32` pass (`89` offline tests); `docs/STUDENT_1_*` reports delivered | `T33` (`BLOCKED` on Student 2 real reviewed dataset). |

---

## 2. Milestones (M1–M7)

| Milestone | Description | Status | Gate Evidence |
|---|---|---|---|
| **M1** | Baseline and contracts (audit, direction mapping, approval policy, schema/API draft) | `IMPLEMENTED_AND_TESTED` (M1 deliverables complete; awaiting Student 2 contract sign-off) | `docs/implementation_inventory.md`, `docs/STUDENT_1_REQUIREMENTS_TRACEABILITY.md`, `docs/STUDENT_1_BASELINE_TEST_REPORT.md`, `docs/api_contract_draft.md` |
| **M2** | Quantitative core (safe registry, units, domain/assumption checks, solver) | `NOT_IMPLEMENTED` | Scheduled after M1 review |
| **M3** | Forward reasoning (quantitative propagation, qualitative fallback, bounded search) | `NOT_IMPLEMENTED` | Scheduled after M2 |
| **M4** | Backward reasoning (target constraints, solving, bounds, forward verification) | `NOT_IMPLEMENTED` | Scheduled after M3 |
| **M5** | Sensitivity, ranking, API/UI integration, evaluation export | `NOT_IMPLEMENTED` | Scheduled after M4 |
| **M6** | Real scenario integration with Student 2 reference case | `BLOCKED` | Blocked on Student 2 reviewed dataset/scenario & curated `APPROVED` models/properties in DB |
| **M7** | Handover, regression/security checks, joint demonstration | `NOT_IMPLEMENTED` | Scheduled after M6 |

---

## 3. Acceptance Tests (T01–T33)

| ID | Test Requirement | Status | Reference / Blocker |
|---|---|---|---|
| **T01** | Evaluate baseline conduction fixture (`100 W`) | `NOT_IMPLEMENTED` | Needs M2 safe model registry + conduction fixture |
| **T02** | Change `k` `10 -> 15`: `150 W`, `+50 W`, `+50%` | `NOT_IMPLEMENTED` | Needs M2 baseline vs changed evaluation |
| **T03** | Unit conversion (`20 mm` == `0.02 m`) | `NOT_IMPLEMENTED` | Needs `pint` unit engine (M2) |
| **T04** | Incompatible unit (`UNIT_MISMATCH`) | `NOT_IMPLEMENTED` | Needs `pint` dimensional check (M2) |
| **T05** | Missing input (`MISSING_INPUT`) | `PARTIALLY_IMPLEMENTED` | `safe_math_engine.evaluate_model` returns `missing_variables`, tested in `test_safe_math_calculation`, but lacks standardized `MISSING_INPUT` code |
| **T06** | Zero/negative thickness (`INVALID_DOMAIN`) | `NOT_IMPLEMENTED` | Needs domain/singularity checks (M2) |
| **T07** | Exceed validity range (`OUT_OF_RANGE`) | `NOT_IMPLEMENTED` | Needs applicability validator (M2) |
| **T08** | Missing assumption (`UNKNOWN_ASSUMPTION`) | `NOT_IMPLEMENTED` | Needs assumption checker (M2) |
| **T09** | Conflicting evidence / rejected link excluded | `PARTIALLY_IMPLEMENTED` | `KnowledgeGraphManager` excludes non-`APPROVED` edges; explicit `CONFLICTING_EVIDENCE` reporting on reasoning paths not yet implemented |
| **T10** | Unapproved model blocked | `IMPLEMENTED_AND_TESTED` | `app/reasoning/math_engine.py:44` (`review_status == "APPROVED"`) |
| **T11** | Malformed/untrusted expression rejected | `PARTIALLY_IMPLEMENTED` | `FORBIDDEN_TOKENS` in `math_engine.py:11`, not yet allowlisted AST |
| **T12** | NaN/Inf/oversized/runaway bounded | `NOT_IMPLEMENTED` | Needs finite check + timeout/resource guard (M2) |
| **T13** | Multi-hop forward traversal | `PARTIALLY_IMPLEMENTED` | `test_forward_impact_reasoning` tests qualitative traversal; quantitative propagation not implemented |
| **T14** | Structural-only link does not infer causal effect | `NOT_IMPLEMENTED` | `ForwardImpactEngine` currently traverses `contains`/`made_of` as upward impact |
| **T15** | Graph with cycle terminates | `PARTIALLY_IMPLEMENTED` | `ForwardImpactEngine` & `BackwardConstraintEngine` guard `seen`; needs path-local vs global visited verification |
| **T16** | Branched graph retains alternate deterministic paths | `NOT_IMPLEMENTED` | Needs deterministic ordering & path-local cycle guard (M3) |
| **T17** | Qualitative-only step (direction, no magnitude) | `NOT_IMPLEMENTED` | Needs M3 qualitative/quantitative separation |
| **T18** | Unknown intermediate dependency halts numeric claim | `NOT_IMPLEMENTED` | Needs M3 unresolved step handling |
| **T19** | Converging paths do not double-count | `NOT_IMPLEMENTED` | Needs M3 convergence handling |
| **T20** | Backward target `Q >= 150 W` -> `k >= 15` | `NOT_IMPLEMENTED` | Needs M4 solver |
| **T21** | Backward target infeasible (`k <= 12`) | `NOT_IMPLEMENTED` | Needs M4 feasibility filter |
| **T22** | Backward underdetermined (multiple unknowns) | `NOT_IMPLEMENTED` | Needs M4 underdetermined check |
| **T23** | Multiple real roots handled without arbitrary choice | `NOT_IMPLEMENTED` | Needs M2/M4 root set handling |
| **T24** | Negative coefficient / non-monotonic inequality | `NOT_IMPLEMENTED` | Needs M4 inequality direction check |
| **T25** | Sensitivity `dQ/dk = 10`, elasticity `= 1` | `NOT_IMPLEMENTED` | Needs M5 sensitivity module |
| **T26** | Relative change with zero baseline marked undefined | `NOT_IMPLEMENTED` | Needs M2 delta/relative helper |
| **T27** | Temperature difference (`20 K` == `20 °C` diff) | `NOT_IMPLEMENTED` | Needs M2 offset-unit handling |
| **T28** | Budget exceeded sets `search_truncated=true` | `NOT_IMPLEMENTED` | Needs M3/M4 truncation metadata |
| **T29** | Deterministic repeatability on pinned snapshot | `NOT_IMPLEMENTED` | Needs M1/M3 snapshot pinning & deterministic sort |
| **T30** | End-to-end API and UI display | `PARTIALLY_IMPLEMENTED` | `test_api_forward_reasoning` & `test_api_backward_reasoning` pass for qualitative endpoints; quantitative UI/API fields pending M5 |
| **T31** | Graph integrity after reasoning calls | `IMPLEMENTED_NOT_VERIFIED` | Reasoning engines are read-only; needs explicit automated assertion in test suite |
| **T32** | Existing application regression suite | `PARTIALLY_IMPLEMENTED` | Baseline recorded in `STUDENT_1_BASELINE_TEST_REPORT.md` (pre-existing `.env` isolation failures & 2 hanging tests documented) |
| **T33** | Real reviewed historical case from Student 2 | `BLOCKED` | Waiting on Student 2's reviewed reference dataset and scenarios |

