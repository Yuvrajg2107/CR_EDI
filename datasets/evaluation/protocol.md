# Evaluation Dataset Protocol (`datasets/evaluation/`)

## 1. Purpose & Scope
This directory contains the Student 2 curated, versioned, and frozen evaluation package for **ChainReaction of Innovation** (`snapshot_id`: `snap-db12d4609af5b8b6`, `fixture_only: false`).

It is strictly separated from synthetic software regression fixtures in `app/reasoning/fixtures.py` (`fixture_only: true`) and from `docs/blue_led_scenario_template.json`.

## 2. File Inventory
- `graph_snapshot/approved_graph_snapshot.json`: Frozen 6-layer knowledge graph snapshot combining the 13 Forger-verified baseline entities/edges, the Blue LED -> White Lighting & LED-Backlit Display causal/structural hierarchy, and the Thermal Conduction & Resistive Loss models.
- `sources.jsonl`: Authoritative bibliographic metadata (`doi: null` where not independently verified; `access_level` explicitly recorded).
- `evidence.jsonl`: Evidence records with locators, reviewer-written paraphrases (`excerpt: null` under `bibliographic_metadata_only`), units, conditions, and rationale.
- `reviews.jsonl`: Student 2 curation/verification records (`decision: "verified_by_student_pending_expert"`, `expert_review_status: "PENDING_EXPERT_REVIEW"`).
- `patent_corpus/corpus.jsonl` & `candidate_mapping.jsonl`: Technical-document / patent-abstract summary corpus mapped to candidate entity IDs for the similarity baseline.
- `scenarios_dev.jsonl` & `scenarios_test.jsonl`: Input-only evaluation scenarios (6 dev, 6 test; zero reference fields).
- `references_dev.jsonl` & `references_test.jsonl`: Independent evidence-grounded expected outputs and epistemic statuses.
- `splits.json` & `manifest.json`: Split definitions and integrity counts.

## 3. Scientific Integrity & Review Gate
- **No invented DOIs or fake quotes**: All bibliographic entries omit unverified DOIs and use reviewer-written paraphrases.
- **No fake expert reviews**: External domain-expert review is **PENDING** and has not yet been collected.
- **Leakage prevention**: `scenarios_*.jsonl` contain zero reference/ground-truth fields; all expected values live exclusively in `references_*.jsonl`.
