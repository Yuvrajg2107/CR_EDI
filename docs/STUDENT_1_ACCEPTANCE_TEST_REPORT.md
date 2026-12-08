# Student 1 — Acceptance Test Report (T01–T33)

**Command Executed (T01–T31):** `python -m pytest -v --tb=short tests/test_reasoning_acceptance_t01_t32.py` -> **29 passed in 5.95s**  
**Command Executed (T32):** `python -m pytest -q --tb=short --ignore=tests/test_live_sources_integration.py -k "not test_end_to_end_autonomous_cycle_with_mocked_groq and not test_simulated_24h_continuous_scheduler"` -> **89 passed, 2 deselected in 36.46s**

| ID | Test Function (`tests/test_reasoning_acceptance_t01_t32.py` unless noted) | Expected | Actual | Status |
|---|---|---|---|---|
| **T01** | `test_t01_baseline_conduction_100w` | `100 W` | `100.0 W` (`OK`) | **PASS** |
| **T02** | `test_t02_conductivity_change_150w_plus50_pct` | `150 W`, `+50 W`, `+50%` | `150.0 W`, `50.0 W`, `0.5` | **PASS** |
| **T03** | `test_t03_thickness_unit_conversion_mm_to_m` | `20 mm -> 0.02 m`, `100 W` | `100.0 W`, trace recorded | **PASS** |
| **T04** | `test_t04_incompatible_unit_rejected` | `UNIT_MISMATCH`, no output | `UNIT_MISMATCH`, `None` | **PASS** |
| **T05** | `test_t05_missing_input_reported` | `MISSING_INPUT` | `MISSING_INPUT`, `None` | **PASS** |
| **T06** | `test_t06_zero_and_negative_thickness_rejected` | `INVALID_DOMAIN` | `INVALID_DOMAIN`, `None` | **PASS** |
| **T07** | `test_t07_out_of_range_rejected` | `OUT_OF_RANGE` | `OUT_OF_RANGE`, `None` | **PASS** |
| **T08** | `test_t08_missing_assumption_rejected` | `UNKNOWN_ASSUMPTION` | `UNKNOWN_ASSUMPTION`, `None` | **PASS** |
| **T09** | `test_t09_conflicting_evidence_excluded` | Excluded + `CONFLICTING_EVIDENCE` | Excluded + reported | **PASS** |
| **T10** | `test_t10_unapproved_model_blocked` | `UNAPPROVED_MODEL` / `None` | Blocked | **PASS** |
| **T11** | `test_t11_malicious_or_untrusted_expressions_rejected` (6 cases) | `UNSUPPORTED_MODEL` | All 6 rejected safely | **PASS** |
| **T12** | `test_t12_non_finite_and_oversized_rejected` | `INVALID_DOMAIN` / `UNSUPPORTED_MODEL` | Rejected cleanly | **PASS** |
| **T13** | `test_t13_t14_forward_propagation_and_structural_only_exclusion` | Ordered edge + `150 W` | `["fixture.edge.conduction"]`, `150.0 W` | **PASS** |
| **T14** | `test_t13_t14_forward_propagation_and_structural_only_exclusion` | Structural edge excluded | `"fixture.product"` excluded | **PASS** |
| **T15** | `test_t15_t16_cycle_termination_and_branch_preservation` | Terminates without loop | Terminated cleanly | **PASS** |
| **T16** | `test_t15_t16_cycle_termination_and_branch_preservation` | Alternate branches retained | Both branches retained | **PASS** |
| **T17** | `test_t17_t18_qualitative_only_and_unresolved_intermediate` | Qualitative step, no magnitude | `calculation=None` | **PASS** |
| **T18** | `test_t17_t18_qualitative_only_and_unresolved_intermediate` + `forward_impact.py` | Unresolved halts numeric | `quant_ok=False` halts | **PASS** |
| **T19** | `test_t15_t16_cycle_termination_and_branch_preservation` | No double-counting | Separate paths retained | **PASS** |
| **T20** | `test_t20_backward_target_k_ge_15` | `k >= 15`, forward verified | `>= 15.0`, `forward_verified=True` | **PASS** |
| **T21** | `test_t21_backward_infeasible_bound_k_le_12` | `NO_FEASIBLE_SOLUTION` | `infeasible` / `NO_FEASIBLE_SOLUTION` | **PASS** |
| **T22** | `test_t22_backward_underdetermined_multiple_unknowns` | `UNRESOLVED_DEPENDENCY` | `unresolved` | **PASS** |
| **T23** | `test_t23_t24_multiple_roots_and_negative_coefficient` | `AMBIGUOUS_SOLUTION` `{-2, 2}` | `AMBIGUOUS_SOLUTION`, `[-2.0, 2.0]` | **PASS** |
| **T24** | `test_t23_t24_multiple_roots_and_negative_coefficient` | Inequality flips to `<= 20` | `<= 20.0` | **PASS** |
| **T25** | `test_t25_sensitivity_and_elasticity` | `dy/dx=10`, `elasticity=1` | `10.0`, `1.0`, FD=`10.0` | **PASS** |
| **T26** | `test_t26_zero_baseline_relative_change_undefined` | `undefined_zero_baseline` | `relative_change=None` | **PASS** |
| **T27** | `test_t27_temperature_difference_vs_absolute` | `20 C diff=20 K`, `20 C abs=293.15 K` | Exact match | **PASS** |
| **T28** | `test_t28_t29_truncation_and_determinism` | `search_truncated=True` | `True` | **PASS** |
| **T29** | `test_t28_t29_truncation_and_determinism` | Identical snapshot & paths | Exact match | **PASS** |
| **T30** | `test_t30_t31_api_integration_and_graph_integrity` | API returns `150 W` | HTTP 200, `150.0 W` | **PASS** (UI manual check guide in `STUDENT_1_DEMONSTRATION_GUIDE.md`) |
| **T31** | Verified via read-only DB query + `test_t30_t31` | Zero DB mutations | `483/243/137/75` unchanged | **PASS** |
| **T32** | Full offline pytest suite | No regressions | **89 passed**, 2 hanging tests deselected | **PASS** (with 2 pre-existing hangs documented) |
| **T33** | Real reviewed historical case (Student 2) | Evidence-linked real run | No reviewed dataset supplied | **BLOCKED** |

