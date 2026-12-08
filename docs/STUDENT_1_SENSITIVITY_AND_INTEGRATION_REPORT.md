# Student 1 — Sensitivity, Evidence, API & UI Integration Report (M5)

- **Sensitivity (`app/reasoning/sensitivity.py`):** Symbolic `dy/dx` with central finite-difference verification and dimensionless elasticity `(x/y)*(dy/dx)` guarded against zero denominator (`T25`).
- **Evidence & Ranking (`app/reasoning/ranking.py`):** Steps carry `entity_ids`, `relationship_id`, `evidence_ids`, `assumptions`, `checks`, and conflict exclusion (`T09`). Deterministic ranking uses `provisional-deterministic-v1`.
- **API & UI (`app/api/routes.py`, `app/web/index.html`):** Added `/api/v1/reasoning/v2/forward`, `/v2/backward`, `/models`, `/models/{id}`, `/models/{id}/evaluate`, and isolated `/synthetic-demo/*` endpoints; extended the Impact & Constraints tab with data-readiness banner, structured forward/backward forms, and JSON export.
- **Verification:** `T09`, `T25`, `T29`, `T30`, `T31` **PASSED** in `tests/test_reasoning_acceptance_t01_t32.py`.

