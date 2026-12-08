# Student 1 → Student 2 Evaluation Handover

## 1. AI-Independent Execution Interfaces
Student 2 can run scenarios without the UI, Ollama, Gemini, or Groq:

1. **CLI:**
   ```powershell
   python scripts/run_reasoning_eval.py --direction forward --scenario tests/fixtures/synthetic_forward_conduction.json --fixture --out docs/examples/synthetic_forward_export.json
   python scripts/run_reasoning_eval.py --direction backward --scenario tests/fixtures/synthetic_backward_conduction.json --fixture --out docs/examples/synthetic_backward_export.json
   ```
   Omit `--fixture` to run against the read-only production `chainreaction.db` `APPROVED` snapshot.
2. **Python:** `app.reasoning.service.reasoning_service.run_forward(req, db=db)` / `run_backward(req, db=db)` and `to_evaluation_export(result)`.
3. **HTTP API:** `POST /api/v1/reasoning/v2/forward` and `POST /api/v1/reasoning/v2/backward`.

## 2. Evaluation Export Fields
Every export preserves `schema_version`, `scenario_id`, `graph_snapshot_id` (`sha256` over sorted approved IDs), `ranking_unit` (`"path"`), `ranking_policy_version` (`"provisional-deterministic-v1"`), `paths` (ordered `entity_ids`, `relationship_ids`, `epistemic_status`, `steps` with `calculation`, `sensitivity`, `evidence_ids`, `assumptions`, `checks`), `backward_candidates`, `unresolved`, `search_truncated`, and `execution_budget`.

## 3. Coordination Checklist
- [ ] Student 2 approves `ranking_unit` (`path` vs `entity` vs `parameter`) and `ranking_policy_version`.
- [ ] Student 2 supplies reviewed historical Blue LED entities, properties, causal edges, and equations (`APPROVED` via human review) to unblock `M6` / `T33`.

