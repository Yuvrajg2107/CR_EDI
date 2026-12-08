# Student 1 — Forward Reasoning Report (M3)

- **Implementation:** `ForwardImpactEngine.analyze_quantitative()` in `app/reasoning/forward_impact.py` + `app/reasoning/semantics.py`.
- **Key Guarantees:**
  - Structural predicates (`contains`, `made_of`, `consists_of`, `part_of`, `governed_by`) are excluded from causal propagation (`T14`).
  - Path-local cycle detection preserves alternate branches (`T15`, `T16`) and converging paths never double-count numeric deltas (`T19`).
  - Qualitative causal links record mechanism/evidence without fabricating numeric magnitudes (`T17`), and unresolved intermediate steps halt downstream numeric claims (`T18`).
  - Hop, path, frontier, and timeout budgets set `search_truncated=true` (`T28`).
- **Verification:** `T13`–`T19`, `T28`, `T29` **PASSED** in `tests/test_reasoning_acceptance_t01_t32.py`.

