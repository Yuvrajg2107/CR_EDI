# ChainReaction — Reasoning API Contract (v1.0)

**Base URL:** `http://127.0.0.1:8000/api/v1`  
**CLI Alternative (No UI / No LLM):** `python scripts/run_reasoning_eval.py --direction <forward|backward> --scenario <file.json> [--fixture] [--out <export.json>]`

---

## 1. Endpoints

| Method & Path | Description |
|---|---|
| `POST /api/v1/reasoning/v2/forward` | Mechanism-aware quantitative & qualitative forward propagation against `APPROVED` SQLite snapshot. |
| `POST /api/v1/reasoning/v2/backward` | Constraint-based backward target solving (`>=`, `<=`, `=`) against `APPROVED` SQLite snapshot. |
| `GET /api/v1/reasoning/models` | Lists `APPROVED` models and production `data_readiness` counts. |
| `GET /api/v1/reasoning/models/{model_id}` | Inspects a single `APPROVED` model's inputs, units, assumptions, and evidence IDs. |
| `POST /api/v1/reasoning/models/{model_id}/evaluate` | Evaluates an `APPROVED` model with Pint unit checks and optional sensitivity. |
| `POST /api/v1/reasoning/synthetic-demo/forward` | Isolated synthetic conduction fixture (`fixture_only: true`, never touches DB). |
| `POST /api/v1/reasoning/synthetic-demo/backward` | Isolated synthetic backward conduction fixture (`fixture_only: true`, never touches DB). |
| `POST /api/v1/reasoning/forward` | Legacy qualitative endpoint (preserved for backward compatibility). |
| `POST /api/v1/reasoning/backward` | Legacy qualitative endpoint (preserved for backward compatibility). |
| `POST /api/v1/math/calculate` | Legacy model evaluation endpoint (now backed by safe AST + Pint + Applicability solver). |

## 2. Example Machine-Readable Exports
- Forward synthetic export: [synthetic_forward_export.json](file:///E:/ChainReaction_Innovation_Platform/docs/examples/synthetic_forward_export.json)
- Backward synthetic export: [synthetic_backward_export.json](file:///E:/ChainReaction_Innovation_Platform/docs/examples/synthetic_backward_export.json)

## 3. Standardized Status Codes
`OK`, `MISSING_INPUT`, `UNKNOWN_ASSUMPTION`, `UNIT_MISMATCH`, `INVALID_DOMAIN`, `OUT_OF_RANGE`, `CONFLICTING_EVIDENCE`, `UNAPPROVED_MODEL`, `UNSUPPORTED_MODEL`, `AMBIGUOUS_SOLUTION`, `NO_FEASIBLE_SOLUTION`, `TIMEOUT`, `UNRESOLVED_DEPENDENCY`.

