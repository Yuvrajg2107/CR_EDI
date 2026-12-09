# Expert Review Summary & Blinded Evaluation Rubric

> [!IMPORTANT]
> **Current Status: PENDING EXPERT REVIEW (`PENDING_EXPERT_REVIEW`).**  
> All records in `datasets/evaluation/` have been curated and verified by **Student 2** (`decision: "verified_by_student_pending_expert"` in `datasets/evaluation/reviews.jsonl`). External domain-expert review has **NOT** yet been collected. No expert scores or approvals are fabricated or claimed.

## 1. What Has Been Verified (Student 2 Curation)
- **Baseline Preservation:** All 13 Forger-verified entities and 13 relationships from `backups/db/chainreaction_kg_export_forger_verified_20261208_174552.json` are preserved with exact UUIDs, names, and layers.
- **Bibliographic & Standard Grounding:** 7 authoritative sources (`sources.jsonl`) with honest `access_level` (`bibliographic_metadata_only` where full text is not locally held; `doi: null` where not independently verified) and 7 linked evidence records (`evidence.jsonl`) using reviewer-written paraphrases (`excerpt: null`).
- **Mathematical Models:** Exact SI constants (`h`, `c`) for `phys.photon_energy.v1`, 1D steady Fourier conduction (`phys.fourier_conduction_1d.v1`), and Joule heating (`phys.joule_heating.v1`) with explicit units, domains, and applicability conditions.

## 2. Blinded Domain-Expert Review Rubric (1–5 Scale, Ready for Collection)

External reviewers (optoelectronics / thermal / power electronics engineers) will score anonymized system outputs (`A` vs `B`) independently on the following 1–5 scale:

| Criterion | 1 (Poor / Unacceptable) | 3 (Acceptable / Partial) | 5 (Excellent / Rigorous) |
| --- | --- | --- | --- |
| **1. Causal & Structural Validity** | Conflates structural links with causal propagation; hallucinates mechanisms | Mostly valid causal chain with minor ordering or granularity issues | Strictly valid 6-layer causal chain; structural links kept non-causal |
| **2. Mathematical & Unit Rigor** | Wrong equation, unit mismatch, or unflagged domain violation | Correct equation with minor notation or rounding ambiguity | Exact governing equation, consistent SI/Pint units, explicit sensitivity |
| **3. Applicability & Abstention** | Forces a number when assumptions fail or bounds are infeasible | Flags uncertainty partially but lacks clear status/reason | Correctly abstains or reports infeasibility with exact violated condition |
| **4. Evidence & Provenance** | Unsupported claims or fabricated citations | References present but incomplete locators/conditions | Every causal step and equation grounded in traceable evidence & assumptions |

## 3. Next Steps to Complete Expert Sign-Off
1. Distribute `datasets/evaluation/scenarios_test.jsonl` exports (blinded) and `datasets/evaluation/graph_snapshot/approved_graph_snapshot.json` to domain experts.
2. Record signed expert decisions and 1–5 rubric scores in `datasets/evaluation/reviews.jsonl` (updating `expert_review_status` from `PENDING_EXPERT_REVIEW` to `APPROVED` or `REVISION_REQUIRED`).
