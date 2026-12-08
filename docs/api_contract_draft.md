# Draft API & Evaluation Contract — Student 1 ↔ Student 2 (v1.0-draft)

**Status:** Draft for Student 2 coordination (Milestone M1)  
**Compatibility:** Preserves existing `/api/v1/reasoning/forward`, `/api/v1/reasoning/backward`, and `/api/v1/math/calculate` endpoints while introducing versioned structured endpoints for quantitative reasoning and reproducible evaluation exports.

---

## 1. Proposed Endpoints

| Operation | Method & Path | Purpose |
|---|---|---|
| Forward quantitative & qualitative analysis | `POST /api/v1/reasoning/v2/forward` | Bounded causal propagation with unit/applicability checks, step calculations, evidence IDs, and ranking |
| Backward bottleneck & target analysis | `POST /api/v1/reasoning/v2/backward` | Target constraint solving (`>=`, `<=`, `=`), feasible bounds, forward verification, and unresolved reasons |
| Inspect approved model requirements | `GET /api/v1/reasoning/models/{model_id}` | Return equation, parameter bindings, canonical units, assumptions, validity bounds, and evidence IDs |
| Evaluate approved model deterministically | `POST /api/v1/reasoning/models/{model_id}/evaluate` | Standalone WP2/WP3 evaluation with conversion trace and applicability report |
| Evaluation-ready export | `POST /api/v1/reasoning/export` (or `?format=evaluation_json`) | Deterministic JSON bundle for Student 2 Precision@K, Recall@K, and Path Accuracy scripts |

---

## 2. Versioned Request Contracts

### 2.1 Forward Request (`ReasoningForwardRequest`)
```json
{
  "schema_version": "1.0",
  "scenario_id": "fixture-forward-01",
  "graph_snapshot_id": "optional-pinned-snapshot-id",
  "start_entity_id": "fixture.material",
  "start_parameter_id": "fixture.conductivity",
  "change": { "kind": "absolute_value", "value": 15.0, "unit": "W/(m*K)" },
  "baseline": {
    "fixture.conductivity": { "value": 10.0, "unit": "W/(m*K)" },
    "fixture.area": { "value": 0.01, "unit": "m^2" },
    "fixture.temperature_difference": { "value": 20.0, "unit": "K" },
    "fixture.thickness": { "value": 0.02, "unit": "m" }
  },
  "context": {
    "steady_state": true,
    "one_dimensional": true,
    "constant_conductivity": true,
    "negligible_contact_resistance": true
  },
  "approved_only": true,
  "max_hops": 6,
  "max_paths": 10
}
```

### 2.2 Backward Request (`ReasoningBackwardRequest`)
```json
{
  "schema_version": "1.0",
  "scenario_id": "fixture-backward-01",
  "graph_snapshot_id": "optional-pinned-snapshot-id",
  "target": {
    "entity_id": "fixture.component",
    "parameter_id": "fixture.heat_flow",
    "operator": ">=",
    "value": 150.0,
    "unit": "W"
  },
  "adjustable_parameters": ["fixture.conductivity"],
  "fixed_values": {
    "fixture.area": { "value": 0.01, "unit": "m^2" },
    "fixture.temperature_difference": { "value": 20.0, "unit": "K" },
    "fixture.thickness": { "value": 0.02, "unit": "m" }
  },
  "bounds": {
    "fixture.conductivity": { "min": 1.0, "max": 20.0, "unit": "W/(m*K)" }
  },
  "context": {
    "steady_state": true,
    "one_dimensional": true
  },
  "approved_only": true,
  "max_hops": 6,
  "max_paths": 10
}
```

---

## 3. Versioned Result & Evaluation Export Contract (`ReasoningResult`)

```json
{
  "schema_version": "1.0",
  "request_id": "uuid",
  "scenario_id": "fixture-forward-01",
  "graph_snapshot_id": "sha256-of-approved-graph-and-models",
  "direction": "forward",
  "status": "completed",
  "approved_only": true,
  "fixture_only": true,
  "ranking_policy_version": "deterministic-v1",
  "ranking_unit": "path",
  "paths": [
    {
      "rank": 1,
      "path_id": "path-01",
      "epistemic_status": "supported_conditional",
      "entity_ids": ["fixture.material", "fixture.component"],
      "relationship_ids": ["fixture.edge.conduction"],
      "steps": [
        {
          "relationship_id": "fixture.edge.conduction",
          "predicate": "influences",
          "direction": "OUTGOING",
          "model_id": "demo.conduction.v1",
          "parameter_id": "fixture.heat_flow",
          "effect_sign": "positive",
          "baseline": { "value": 100.0, "unit": "W" },
          "changed": { "value": 150.0, "unit": "W" },
          "delta": { "value": 50.0, "unit": "W" },
          "relative_change": 0.5,
          "sensitivity": { "dy_dx": 10.0, "unit": "W/(W/(m*K))", "elasticity": 1.0, "method": "symbolic" },
          "evidence_ids": ["ev-001"],
          "assumptions": ["steady state", "one-dimensional conduction"],
          "checks": [{ "code": "OK", "status": "passed", "detail": "All inputs, units, and bounds valid." }]
        }
      ]
    }
  ],
  "backward_candidates": [],
  "unresolved": [
    {
      "step_index": null,
      "entity_id": null,
      "relationship_id": null,
      "code": "UNRESOLVED_DEPENDENCY",
      "reason": "Explicit explanation of missing model, conflicting evidence, or out-of-range condition."
    }
  ],
  "search_truncated": false,
  "truncation_reason": null
}
```

### Standardized Status & Error Codes (WP3)
`OK`, `MISSING_INPUT`, `UNKNOWN_ASSUMPTION`, `UNIT_MISMATCH`, `INVALID_DOMAIN`, `OUT_OF_RANGE`, `CONFLICTING_EVIDENCE`, `UNAPPROVED_MODEL`, `UNSUPPORTED_MODEL`, `AMBIGUOUS_SOLUTION`, `NO_FEASIBLE_SOLUTION`, `TIMEOUT`, `UNRESOLVED_DEPENDENCY`.

### Student 2 Coordination Items
1. Confirm `ranking_unit` (`path` vs `entity` vs `parameter`) for Precision@K / Recall@K so metrics do not mix units.
2. Confirm exact `graph_snapshot_id` hashing rule (SHA-256 over sorted approved entity/relationship/model/property IDs + `updated_at`/`approved_at`).
3. Supply at least one reviewed historical case study (e.g., Blue LED / GaN) with `APPROVED` causal edges, properties, and equations for M6 (T33).

