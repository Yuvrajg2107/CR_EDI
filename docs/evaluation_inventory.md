# Evaluation Inventory

**Snapshot ID:** `snap-db12d4609af5b8b6` (`fixture_only: false`)  
**Expert Review Status:** `PENDING_EXPERT_REVIEW` (student-curated & verified; external expert review not yet collected)

## 1. Frozen Dataset Package (`datasets/evaluation/`)

| File | Description | Count / Details |
| --- | --- | --- |
| `datasets/evaluation/graph_snapshot/approved_graph_snapshot.json` | Frozen 6-layer KnowledgeSnapshot JSON | 24 entities, 27 edges, 3 mathematical models |
| `datasets/evaluation/sources.jsonl` | Authoritative bibliographic & standard sources | 7 sources (`doi: null` if unverified; honest `access_level`) |
| `datasets/evaluation/evidence.jsonl` | Linked evidence records (paraphrases, locators, units) | 7 evidence records (`ev-led-001..004`, `ev-therm-001`, `ev-elec-001`, `ev-forger-001`) |
| `datasets/evaluation/reviews.jsonl` | Curation review records | 7 records (`decision: "verified_by_student_pending_expert"`) |
| `datasets/evaluation/patent_corpus/corpus.jsonl` | Technical-document / patent-abstract summary corpus | 4 documents (`pat-doc-001..004`) |
| `datasets/evaluation/patent_corpus/candidate_mapping.jsonl` | Document-to-entity candidate mappings | 4 mapping records |
| `datasets/evaluation/scenarios_dev.jsonl` | Dev split scenarios (input-only) | 6 scenarios (`LED-F01`, `LED-B01`, `LED-N01`, `THERM-F01`, `THERM-B02-INFEASIBLE`, `ELEC-F01`) |
| `datasets/evaluation/scenarios_test.jsonl` | Test split scenarios (input-only) | 6 scenarios (`LED-F02`, `LED-B02`, `THERM-B01`, `THERM-N01`, `ELEC-B01`, `ELEC-N01`) |
| `datasets/evaluation/references_dev.jsonl` | Dev split ground-truth references | 6 reference records |
| `datasets/evaluation/references_test.jsonl` | Test split ground-truth references | 6 reference records |
| `datasets/evaluation/splits.json` | Train/dev/test split manifest | Balanced 50/50 dev/test split |
| `datasets/evaluation/manifest.json` | Dataset counts & file index | Links all artifacts & `snapshot_id` |
| `datasets/evaluation/protocol.md` | Dataset integrity & usage protocol | Leakage & provenance rules |

## 2. Mathematical Models Included

1. `phys.photon_energy.v1` — `E = h * c / wavelength` (`h = 6.62607015e-34 J*s`, `c = 299792458 m/s`, visible/near-UV validity `380–780 nm`).
2. `phys.fourier_conduction_1d.v1` — `Q_dot = k * A * delta_T / L` (1D steady-state conduction, constant `k`, negligible contact resistance).
3. `phys.joule_heating.v1` — `P_loss = I**2 * R` (ohmic regime, steady/RMS current `I >= 0`, `R > 0`).

## 3. Separation from Synthetic Fixtures

- **Synthetic software fixtures:** `app/reasoning/fixtures.py` (`fixture_only: true`) and `tests/fixtures/synthetic_*.json` are strictly for unit/regression testing of the reasoning engine.
- **Curated evaluation package:** `datasets/evaluation/` (`fixture_only: false`) preserves all 13 Forger-verified baseline entities/edges from `backups/db/chainreaction_kg_export_forger_verified_20261208_174552.json` and adds evidence-linked Blue LED, Thermal, and Resistive Loss knowledge.
