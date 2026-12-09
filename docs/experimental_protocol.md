# Experimental Protocol: Bidirectional Engineering Reasoning Evaluation

## 1. Evaluation Objective
Evaluate the ChainReaction bidirectional reasoning engine (`app/reasoning/`) on the frozen Student 2 dataset (`datasets/evaluation/`, `snapshot_id: snap-db12d4609af5b8b6`, `fixture_only: false`) across three domains:
1. **Blue LED Optoelectronics** (`phys.photon_energy.v1`)
2. **Thermal Conduction** (`phys.fourier_conduction_1d.v1`)
3. **Resistive Loss / Joule Heating** (`phys.joule_heating.v1`)

## 2. Splits & Leakage Controls
- **Dev split (`scenarios_dev.jsonl`, 6 scenarios):** `LED-F01`, `LED-B01`, `LED-N01`, `THERM-F01`, `THERM-B02-INFEASIBLE`, `ELEC-F01`.
- **Test split (`scenarios_test.jsonl`, 6 scenarios):** `LED-F02`, `LED-B02`, `THERM-B01`, `THERM-N01`, `ELEC-B01`, `ELEC-N01`.
- **Zero-leakage rule:** Scenario files contain strictly input parameters, bounds, and context flags. Expected epistemic statuses, numerical targets, and causal chains are isolated in `references_dev.jsonl` and `references_test.jsonl`.

## 3. Evaluation Metrics
1. **Epistemic Status Accuracy:** Exact match against expected status (`VERIFIED_QUANTITATIVE`, `INFEASIBLE_UNDER_BOUNDS`, `UNRESOLVED_STRUCTURAL_ONLY`, `APPLICABILITY_CHECK_FAILED`, `INVALID_DOMAIN`).
2. **Quantitative Numerical Accuracy:** Relative error `<= 1e-6` on forward `changed_output` and backward threshold values after Pint unit normalization.
3. **Abstention & Safety:** 100% rejection/abstention on structural-only (`LED-N01`), missing-context (`THERM-N01`), infeasible (`THERM-B02-INFEASIBLE`), and invalid-domain (`ELEC-N01`) cases.
4. **Provenance Completeness:** Every `VERIFIED_QUANTITATIVE` step must cite valid `evidence_ids` from `datasets/evaluation/evidence.jsonl`.
5. **Patent/Technical-Document Similarity Baseline:** Top-k entity retrieval recall against `datasets/evaluation/patent_corpus/candidate_mapping.jsonl`.

## 4. Ranking Policy Alignment
Per `docs/STUDENT_1_EVALUATION_HANDOVER.md`, exports use `ranking_unit: "path"` and `ranking_policy_version: "provisional-deterministic-v1"`.
