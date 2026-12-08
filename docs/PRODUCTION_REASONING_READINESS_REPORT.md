# Production Reasoning Readiness Report (I03, I13–I18)

**Database:** `E:\ChainReaction_Innovation_Platform\chainreaction.db` (`PRAGMA integrity_check = ok`)

---

## 1. Exact Production Counts vs Calculation Readiness

| Metric | Count | Notes |
|---|---:|---|
| Total Entities | 483 | 13 `APPROVED` (`BASELINE_SEED`: 1 Product, 3 Subsystems, 3 Components, 3 Materials, 3 Principles) |
| Approved Layer 6 Entities | **0** | Why: `sync_approved_to_graph()` only syncs `ExtractedEntityModel`; the 2 `APPROVED` `MathematicalModelModel` rows have `entity_id=NULL` and no Layer 6 `ExtractedEntityModel` rows. |
| Total Relationships | 243 | 13 `APPROVED` (`6 contains`, `4 made_of`, `3 governed_by`) |
| Approved Causal Dependencies | **0** | 0 `influences`/`depends_on`/`drives` edges are `APPROVED` |
| Total Properties | 137 | **0** `APPROVED` (`136 PENDING`, `1 NEEDS_REVIEW`) |
| Total Mathematical Models | 75 | **2** `APPROVED`, `70 NEEDS_REVIEW`, `3 PENDING` |
| Calculation-Ready Approved Models | **0** | Both `APPROVED` models lack `entity_id`, `validity_range`, `boundary_conditions`, and linked `evidence_records`. |
| Quantitatively Evaluable Chains | **0** | Requires approved causal edges + calculation-ready bound models + approved properties. |

## 2. Historical Blue LED Evaluation Readiness (I17, I18)
- **Repository Search:** No reviewed Blue LED reference dataset or approved scenario file exists in the repository or `chainreaction.db`.
- **Prepared Template:** [blue_led_scenario_template.json](file:///E:/ChainReaction_Innovation_Platform/docs/blue_led_scenario_template.json) (clearly marked as unapproved template; no fabricated evidence).
- **M6 / T33 Status:** `BLOCKED_EXTERNAL` until Student 2 supplies the reviewed Blue LED dataset and human review approves the candidate records in [SCIENTIFIC_KNOWLEDGE_REVIEW_QUEUE.md](file:///E:/ChainReaction_Innovation_Platform/docs/SCIENTIFIC_KNOWLEDGE_REVIEW_QUEUE.md).

