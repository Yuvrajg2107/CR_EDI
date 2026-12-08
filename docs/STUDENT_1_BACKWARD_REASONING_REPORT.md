# Student 1 — Backward Reasoning Report (M4)

- **Implementation:** `BackwardConstraintEngine.analyze_quantitative()` in `app/reasoning/backward_constraint.py` + `solve_for_unknown()` in `app/reasoning/solver.py`.
- **Key Guarantees:**
  - Supports comparators `>=`, `<=`, `=` with unit normalization.
  - Solves 1-unknown algebraic models, handles negative coefficients/inequality flips (`T24`), reports multiple real roots as `AMBIGUOUS_SOLUTION` (`T23`), flags multiple unknowns as underdetermined `UNRESOLVED_DEPENDENCY` (`T22`), filters by domain & user bounds (`T21` -> `NO_FEASIBLE_SOLUTION`), and verifies feasible boundaries via forward substitution (`T20`).
- **Verification:** `T20`–`T24` **PASSED** in `tests/test_reasoning_acceptance_t01_t32.py`.

