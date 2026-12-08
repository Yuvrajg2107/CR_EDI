# Student 1 — Data Readiness Report (Milestone M6)

**Database Inspected:** `E:\ChainReaction_Innovation_Platform\chainreaction.db` (read-only; zero rows modified or auto-approved)

---

## 1. Current Production Readiness Summary

| Table | Total | `APPROVED` | `NEEDS_REVIEW` | `PENDING` | Readiness Gap |
|---|---:|---:|---:|---:|---|
| `extracted_entities` | 483 | 13 (`BASELINE_SEED`) | 330 | 140 | 0 Layer 6 model entities |
| `extracted_properties` | 137 | **0** | 1 | 136 | Only 2 numeric rows have non-empty units (`9447a508-...`, `98e54a2f-...`, both `PENDING`) |
| `extracted_relationships` | 243 | 13 (`6 contains`, `4 made_of`, `3 governed_by`) | 207 | 23 | **0** approved causal influence edges (`influences`, `depends_on`) |
| `mathematical_models` | 75 | 2 (`Fourier Law`, `Shockley Diode`) | 70 | 3 | **0** models have `validity_range` or `boundary_conditions`; `entity_id=NULL` |
| `evidence_records` | 440 | — | 86 | — | 75 `VERIFIED`, 26 `VERIFIED_PASSAGE`, 252 `UNVERIFIED_HEURISTIC`, 1 `CONFLICTING_EVIDENCE` |

## 2. Exact Candidate Record IDs Requiring Scientific Review

### Causal & Model-Binding Relationships (`PENDING` / `NEEDS_REVIEW`)
- `088787d7-b9be-4cd7-a861-cdc54a1f3fc6`: `Dislocation` --`influences`--> `Thermal Conductivity` (`NEEDS_REVIEW`, `AI_OLLAMA_FORGER`)
- `854066af-5254-401f-a8e5-fec485dcedd5`: `SiC MOSFET` --`influences`--> `Motor` (`PENDING`, `AI_OLLAMA_FORGER`)
- `1e5865c2-1d36-452a-be73-132d84bdfb48`: `Graded Rate (α)` --`depends_on`--> `Interatomic Force Constant` (`NEEDS_REVIEW`, `AI_OLLAMA_FORGER`)
- `97783bf7-be31-4584-84ed-34546711a227`: `Electricity price forecasting` --`depends_on`--> `Variance Stabilizing Transformations (VSTs)` (`NEEDS_REVIEW`, `AI_OLLAMA_FORGER`)
- `ec6d7e82-3d8d-4bab-81a5-5a6537d66985`: `InxGa1-xN` --`is_modelled_by`--> `Gaussian oscillators` (`NEEDS_REVIEW`, `AI_OLLAMA_FORGER`)
- `faa51aef-9396-44bf-bd0c-57be5085da0e`: `InxGa1-xN` --`is_modelled_by`--> `Kramers-Kronig` (`NEEDS_REVIEW`, `AI_OLLAMA_FORGER`)
- `2c8ec822-bb61-443e-babf-6bb6e380cc6a`: `GaN nanowires` --`is_modelled_by`--> `Phonon dispersion relation` (`PENDING`, `AI_OLLAMA_FORGER`)

### Numeric Properties With Units (`PENDING`)
- `9447a508-c270-4f4f-ba57-74c592b014f3`: `Gallium Nitride (wurtzite)` — `Thermal conductivity (room temperature, isotopically pure undoped) = 5.4 W/(cm·K)` (`PENDING`)
- `98e54a2f-a026-430d-a523-fdda68c6a1af`: `Gallium Nitride (wurtzite)` — `Thermal conductivity (room temperature, bulk-shaped single crystal) = 2.79 W/(cm·K)` (`PENDING`)

### Conflicting Evidence Record (Excluded by Policy)
- `da353fc5-7613-4a86-b415-454f634dd375`: `Low lattice thermal conductivity of stanene` (`CONFLICTING_EVIDENCE` — `11.6` vs `1.0`)

## 3. Historical Blue LED Case Study & M6 Status
- **Status:** `BLOCKED` (no reviewed Blue LED reference dataset or Student 2 scenario file exists in `chainreaction.db` or `docs/`).
- **Prepared Artifacts:** Use `tests/fixtures/synthetic_forward_conduction.json` as the JSON schema template, review & approve target entities/properties/causal edges via `POST /api/v1/reviews/{target_type}/{target_id}/action`, and execute `python scripts/run_reasoning_eval.py --direction forward --scenario <reviewed_case.json> --out <export.json>`.

