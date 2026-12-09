# ChainReaction of Innovation — Student 2 Final Evaluation Report

**Run ID:** `run-20261209T034932Z-9046ad27`  
**Snapshot ID:** `snap-db12d4609af5b8b6` (`fixture_only: false`, `approved_only: true`)  
**Dataset Package:** `datasets/evaluation/manifest.json` (v1.0.0)  
**Expert Review Status:** `PENDING_EXPERT_REVIEW` (external faculty/domain expert review not yet collected; see `docs/expert_review_summary.md`)

---

## 1. Research Objective & Scope

This evaluation tests whether ChainReaction's six-layer, mechanism-aware, evidence-grounded bidirectional reasoning engine accurately reconstructs and explains engineering technology-impact chains (including the historical Blue LED $\rightarrow$ White Lighting / LED-Backlit Display chain, 1D steady-state Fourier thermal conduction, and resistive Joule heating) compared against three simplified baselines:
1. **Patent / Technical-Document Similarity** (`patent_similarity` — pure-Python deterministic TF-IDF cosine similarity over technical-document/patent-abstract summaries; labeled as technical-document/patent-abstract corpus since full patent claims are not bundled).
2. **Network Search** (`network_search` — NetworkX BFS shortest-path traversal over the same frozen graph snapshot, without quantitative constraint solving).
3. **Link Prediction** (`link_prediction` — NetworkX Jaccard neighborhood heuristic over an undirected graph projection).

All predictions were generated with **label-leakage isolation** (`label_leakage_isolated: true`): reference judgments (`datasets/evaluation/references_dev.jsonl`, `datasets/evaluation/references_test.jsonl`) were never passed to any method during `python -m evaluation run` and were joined only post-hoc during `python -m evaluation score`.

---

## 2. Dataset & Governance Summary

- **Frozen Graph Snapshot (`datasets/evaluation/graph_snapshot/approved_graph_snapshot.json`):**
  - **24 entities** across all 6 layers (preserving the 13 Forger-verified entities from `backups/db/chainreaction_kg_export_forger_verified_20261208_174552.json` plus reviewed Blue LED, thermal conduction, and resistive loss entities).
  - **27 directed relationships** with explicit `semantic_category` (`causal_influence` vs `structural_membership`), `effect_sign`, `evidence_ids`, and `review_ids`.
  - **3 `MathematicalModelSpec` models:**
    - `phys.photon_energy.v1`: $E = h c / \lambda$ (exact SI CODATA constants $h = 6.62607015 \times 10^{-34}\text{ J}\cdot\text{s}$, $c = 299792458\text{ m/s}$)
    - `phys.fourier_conduction_1d.v1`: $\dot{Q} = k A \Delta T / L$
    - `phys.joule_heating.v1`: $P_{\text{loss}} = I^2 R$
- **Provenance & Review:**
  - `datasets/evaluation/sources.jsonl`: 7 primary/authoritative sources (DOIs left `null` where not independently verified; access levels marked honestly as `bibliographic_metadata_only`, `public_exact_standard`, or `full_local_access`).
  - `datasets/evaluation/evidence.jsonl`: 7 evidence records with locators and reviewer-written paraphrases (`excerpt: null` where full text is not bundled).
  - `datasets/evaluation/reviews.jsonl`: 7 student-verified records (`decision: "verified_by_student_pending_expert"`).
- **Scenarios (12 total across `dev` and `test`):**
  - **Blue LED (`LED-F01`, `LED-F02`, `LED-B01`, `LED-B02`, `LED-N01`)**
  - **Thermal Conduction (`THERM-F01`, `THERM-B01`, `THERM-B02-INFEASIBLE`, `THERM-N01`)**
  - **Resistive Loss (`ELEC-F01`, `ELEC-B01`, `ELEC-N01`)**

---

## 3. Measured Comparison Results (`runs/run-001`)

### 3.1 Stratified Retrieval Metrics (Forward, $N = 7$)

| Method | K | P@K | R@K | F1@K | Hit@K | MRR | nDCG@K | Error Rate | Mean ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `chainreaction` | 1 | **0.1429** | **0.0286** | **0.0476** | **0.1429** | **0.1429** | **0.1429** | 0.0000 | 6.803 |
| `chainreaction` | 3 | **0.0952** | **0.0571** | **0.0714** | **0.1429** | **0.1429** | 0.1006 | 0.0000 | 6.803 |
| `chainreaction` | 5 | **0.1143** | **0.1143** | **0.1143** | **0.1429** | **0.1429** | **0.1123** | 0.0000 | 6.803 |
| `link_prediction` | 1 | 0.1429 | 0.0286 | 0.0476 | 0.1429 | 0.1429 | 0.1429 | 0.0000 | 0.157 |
| `link_prediction` | 3 | 0.0952 | 0.0571 | 0.0714 | 0.1429 | 0.1429 | 0.1093 | 0.0000 | 0.157 |
| `link_prediction` | 5 | 0.0857 | 0.0857 | 0.0857 | 0.1429 | 0.1429 | 0.0999 | 0.0000 | 0.157 |
| `network_search` | 1 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0476 | 0.0000 | 0.0000 | 0.117 |
| `network_search` | 3 | 0.0476 | 0.0286 | 0.0357 | 0.1429 | 0.0476 | 0.0335 | 0.0000 | 0.117 |
| `network_search` | 5 | 0.0857 | 0.0857 | 0.0857 | 0.1429 | 0.0476 | 0.0638 | 0.0000 | 0.117 |
| `patent_similarity` | 1 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0714 | 0.0000 | 0.0000 | 0.103 |
| `patent_similarity` | 3 | 0.0952 | 0.0571 | 0.0714 | 0.1429 | 0.0714 | 0.0758 | 0.0000 | 0.103 |
| `patent_similarity` | 5 | 0.0857 | 0.0857 | 0.0857 | 0.1429 | 0.0714 | 0.0735 | 0.0000 | 0.103 |

*(Note: Backward scenarios ($N = 5$) are primarily quantitative constraint/infeasibility and negative tests without entity-list `relevant_ids`, so backward retrieval P@K/R@K is `0.0` across all 4 methods.)*

### 3.2 Coverage, Path & Quantitative Results

- **Coverage:** `chainreaction` produced non-empty ranked outputs on 11/12 scenarios (mean 2.42 candidates, properly abstaining on negative structural-only scenario `LED-N01`); `network_search` 12/12 (mean 7.58 candidates); `link_prediction` 12/12 (mean 23.0 candidates); `patent_similarity` 12/12 (mean 22.0 candidates).
- **Path Assessments:** 2 assessed (`chainreaction` and `network_search` on `LED-F01`), 46 `not_applicable` (`patent_similarity` and `link_prediction` do not produce mechanism paths, and remaining scenarios are quantitative/negative).
- **Quantitative Assessments:** 3/3 assessed forward/numeric scenarios passed within tolerance (`LED-F01`, `THERM-F01`, `ELEC-F01`).

---

## 4. Failure Analysis & Limitations

1. **Honest Failure Cases (`runs/run-001/failure_cases.jsonl`, 5 entries):**
   - `chainreaction` — `LED-F01` (`unresolved`? No, `LED-N01` `unresolved`: **expected abstention** because Sapphire Substrate $\rightarrow$ InGaN/GaN MQW is `structural_membership` (`part_of`), not causal).
   - `chainreaction` — `ELEC-B01` (`unresolved`): backward constraint solver abstained cleanly when required model inputs/bounds were not uniquely invertible under the scenario's context.
   - `network_search` — `THERM-B02-INFEASIBLE`, `LED-F02`, `THERM-B01` (`truncated`): BFS hit `max_paths` budget limit.
2. **Engine Fixes Discovered During Evaluation:**
   - Fixed dimensional-constant handling in `app/reasoning/applicability.py`, `app/reasoning/solver.py`, and `app/reasoning/sensitivity.py` so physical constants (`h`, `c` in `phys.photon_energy.v1`) are included in Pint dimensional consistency checks and SymPy numerical/derivative substitution.
3. **Key Limitations:**
   - Small bounded dataset (12 scenarios, 24 entities, 27 edges, 4 patent-abstract summaries) — results are descriptive rather than statistically generalizable.
   - `expert_review_status` remains `PENDING_EXPERT_REVIEW`.
   - `patent_similarity` uses technical-document/patent-abstract summaries rather than full USPTO/EPO claims.

---

## 5. Reproduction & Verification Commands

```powershell
# 1. Validate manifest, snapshot, and scenarios
.\.venv\Scripts\python.exe -m evaluation validate --manifest datasets/evaluation/manifest.json

# 2. Run all 4 methods with label-leakage isolation
.\.venv\Scripts\python.exe -m evaluation run --manifest datasets/evaluation/manifest.json --methods chainreaction patent_similarity network_search link_prediction --out runs/run-001 --overwrite

# 3. Score against locked dev + test judgments
.\.venv\Scripts\python.exe -m evaluation score --run runs/run-001 --judgments datasets/evaluation/references_dev.jsonl datasets/evaluation/references_test.jsonl

# 4. Generate Markdown report
.\.venv\Scripts\python.exe -m evaluation report --run runs/run-001

# 5. Run automated Student 2 + Student 1 acceptance test suites (50 passed)
.\.venv\Scripts\python.exe -m pytest tests/evaluation tests/test_reasoning_acceptance_t01_t32.py -q
```
