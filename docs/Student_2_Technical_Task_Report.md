# ChainReaction of Innovation
## Student 1 — Core Reasoning Engine and Quantitative Engineering Implementation

**Document type:** Standalone development specification and technical handover  
**Version:** 1.0 | **Prepared:** 8 December 2026  
**Owner:** Student 1 (name to be assigned)  
**Project:** Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation  
**Institution:** Vishwakarma Institute of Technology (VIT), Computer Engineering  
**Status:** Work assignment, not a claim of completed implementation

---

## 1. Executive task summary

Student 1 must extend the existing ChainReaction knowledge graph and basic forward/backward traversal into a **mechanism-aware, evidence-grounded, mathematically constrained, bidirectional engineering reasoning engine**.

The engine must answer two complementary questions:

- **Forward:** If an engineering property, component, material or technology changes, what downstream effects may occur, through which mechanisms, and under what conditions?
- **Backward:** If a product has a limitation or a performance requirement, which upstream parameters, components, materials or physical principles might address it, subject to engineering constraints?

It must calculate quantitative effects only when sufficient evidence and valid input data are available. Otherwise it must explicitly explain what is unknown, contradictory or outside the model's applicability. The system is a decision-support research prototype, not an autonomous invention generator or a guarantee of engineering feasibility.

**Final deliverable:** Tested backend services that execute both reasoning directions, evaluate supported mathematical models, enforce validity conditions, expose traceable structured results and integrate with the existing application and Student 2's evaluation framework.

## 2. Source basis and boundaries

This assignment operationalizes the following official project documents:

| Source | Relevant content |
|---|---|
| `edi ff180.pdf` (VIT FF No. 180), Objectives | Six-layer graph; forward reasoning; backward bottleneck reasoning; quantitative dependencies; evidence and validation; evaluation. |
| FF180, Proposed evaluation | Selected engineering scenarios, historical technology chain, Precision@K, Recall@K, path accuracy, expert assessment and suitable baseline comparisons. |
| FF180, System Architecture | Engineering dependency attributes, within-layer/cross-layer relationships, applicable mathematical models and conditional calculation. Missing or contradictory knowledge remains unresolved. |
| Research presentation, `ChainReaction_of_Innovation.pdf`, slide 10 (the project presentation previously supplied as `DOC-20261030-WA0021.pdf`) | Existing research demonstrator: 11 entities, 9 relationships, 4 properties, 2 mathematical models, 4 evidence records; JSONL, Python graph services, validation, Streamlit/PyVis, ingestion scripts. Numerical model solving and automated evaluation not established at that stage. |

The original documents require representation of quantitative dependencies wherever evidence permits, with calculations subject to inputs, units, assumptions, operating conditions and validity conditions. They do **not** prescribe the exact solver library, API paths, schemas, ranking formula, test thresholds or repository structure. Those below are proposed implementation choices, adjustable after repository inspection and agreement with Student 2.

The exact uploaded filename of the presentation was not retrievable in the file search during preparation; the matching project presentation under its descriptive title was retrieved. The FF180 architecture and objectives were retrieved from the stored project document. Current repository files, database and runtime were not independently inspected. No code changes or tests have been performed as part of this report.

## 3. Existing implementation and integration strategy

### 3.1 Documented original baseline

- Six-layer schema and curated JSONL datasets for entities, relationships, properties, models and evidence.
- Python-based multi-hop traversal in both directions.
- Structural validation of records, IDs and references.
- Streamlit dashboard, graph visualization, evidence explorer and search.
- Initial PDF text extraction and OpenAlex/Crossref metadata collection.

### 3.2 Subsequently reported development (verify in repository)

The project has reportedly expanded to a SQLite-backed database, dedicated web application, approved/candidate knowledge separation, local Qwen/Ollama inference, Forger research workflows and human approval safeguards. These are reported development context, not independently verified current state. Do not assume a particular database table, module, endpoint, model version or file path exists.

### 3.3 First action: inspect, do not rebuild

1. Obtain the current repository, branch, dependency manifest, database schema/migrations, run instructions and sample approved data.
2. Locate the existing graph traversal, model/property records, evidence validation, API and UI components.
3. Run existing tests and record the baseline, including known failures. Inspect graph edge direction conventions and review states.
4. Identify existing solver functions and reusable code; extend instead of creating duplicate services.
5. Back up the development database before migrations; use isolated test fixtures and a development branch.
6. Agree on a stable scenario/result contract with Student 2 before implementation.
7. Produce a short `implementation_inventory.md` recording actual paths, reusable functions, gaps and changes required.

## 4. Scope and ownership

| Work package | Student 1 responsibility | Completion evidence |
|---|---|---|
| WP1 | Audit graph and quantitative data contracts | Inventory, validated fixtures, migration if necessary |
| WP2 | Model registry and safe mathematical computation | Solver, model validation and numerical tests |
| WP3 | Units, assumptions and validity/constraint checks | Validation service and rejected/unresolved tests |
| WP4 | Forward impact propagation | Traceable qualitative and quantitative paths |
| WP5 | Backward bottleneck and target reasoning | Candidate causes/options, conditional requirements |
| WP6 | Sensitivity, evidence and uncertainty handling | Parameter effects, provenance, unresolved states |
| WP7 | API/UI integration and reproducible output | Existing app integration, machine-readable results |
| WP8 | Technical testing, documentation and handover | Passing tests, demo, developer guide |

**Student 2 owns:** source collection and scientific review, reference datasets, historical blue LED case study, formal experimental scenarios, Precision@K/Recall@K/path accuracy, expert evaluation and baseline comparisons. Student 1 supplies deterministic engine outputs and technical support for these activities. Neither student should silently modify the other's reference dataset or acceptance labels to improve reported performance.

**Out of scope for Student 1:** building new AI agents, retraining foundation models, adding cloud infrastructure, rewriting the entire platform, replacing SQLite with Neo4j merely because it was mentioned in the early presentation, exhaustive multi-physics simulation, and claiming that a candidate path proves a new invention.

## 5. Domain representation: six interconnected layers

Preserve the original six layer definitions and their existing identifiers where possible.

| Layer | Meaning | Illustrative entity |
|---|---|---|
| Product | Final product, application or product feature | LED lighting product |
| Subsystem | Functional assembly | Thermal management subsystem |
| Component | Device or part | Heat spreader |
| Material | Material and relevant properties | Thermally conductive material |
| Physical/Chemical Principle | Scientific mechanism or law | Steady-state heat conduction |
| Mathematical Model | Equation or parameter relationship | Fourier conduction model |

The representation is not a strict tree or linear hierarchy. Within-layer links and non-adjacent cross-layer links are allowed. Traversal direction is based on **dependency semantics**, not layer number alone. A material being used in a component does not, by itself, establish that changing any of its properties improves the product.

## 6. Proposed architecture

```mermaid
flowchart TD
    A[Existing UI or API] --> B[Reasoning request validator]
    B --> C[Reasoning orchestrator]
    C --> D[Approved knowledge repository adapter]
    D --> E[Entities, typed edges, properties, models, evidence]
    C --> F[Forward impact service]
    C --> G[Backward bottleneck service]
    F --> H[Semantic dependency and constraint validator]
    G --> H
    H --> I[Unit and model applicability checks]
    I --> J[Deterministic mathematical solver]
    J --> K[Sensitivity and result aggregation]
    H --> K
    K --> L[Evidence, unresolved reasons, ranked paths]
    L --> M[Structured API result / evaluation export]
```

A language model may interpret a user's natural language request or explain a verified result, but it must not invent equations, input values, relationship directions, evidence IDs or calculated outputs. The core reasoning and calculation must run without a paid or local LLM. Use the application's existing approval boundary; default production analysis is approved-only and read-only.

## 7. WP1 — Data contracts and graph semantics

### 7.1 Logical data model

Map these logical fields to the existing schema; do not automatically create redundant tables. IDs must be stable, unique and referentially valid. Store schema version, units and source provenance.

| Record | Required logical information |
|---|---|
| Entity | ID, name, layer, description, validation state, provenance |
| Parameter/property | Stable parameter ID, owning entity, quantity kind, unit, value/range if known, conditions, evidence IDs |
| Dependency edge | ID, source entity/parameter, target entity/parameter, relationship type, semantic direction, effect sign if known, applicability/conditions, model IDs, evidence IDs, validation state, optional confidence |
| Mathematical model | ID/version, equation representation, input/output symbols and parameter mappings, units, assumptions, validity ranges, evidence IDs, validation state |
| Evidence | Stable ID, source reference, supporting passage/location, validation state, provenance |
| Scenario | Stable ID/version, analysis direction, start entity and parameter, baseline inputs, change or target, bounds, operating context, graph snapshot |
| Reasoning result | Request ID, graph/model versions, paths, step effects, calculations, evidence, limitations, unresolved reasons, ranking metadata |

Parameter IDs must be qualified by entity and context so that two components with a property called `temperature` are not treated as the same parameter. A symbol such as `k` is local to a model and must be mapped explicitly to a parameter ID.

### 7.2 Edge semantics

Establish a registry mapping existing relationship types to permitted reasoning operations. Illustrative categories (not existing database names):

| Type | Meaning | Use in propagation |
|---|---|---|
| `DEPENDS_ON` | A target depends on a source parameter | Permit only in documented influence direction |
| `AFFECTS` | A change can influence another parameter | Require sign/conditions or report unknown effect |
| `CONSTRAINS` | Bounds or limits feasibility | Check requirement; not automatically an impact |
| `MODELED_BY` | Equation represents a relationship | Retrieve the model; do not treat as causal on its own |
| `PART_OF` / `USES_MATERIAL` | Structural or material association | Context only unless a separate supported mechanism is available |
| `GOVERNED_BY` | Principle explains behavior | Retrieve mechanism; require explicit dependency for calculation |

Preserve existing stored direction and use an adapter to normalize causal source and effect target. Never infer causation from semantic similarity, structural adjacency or co-occurrence. Unknown relationship types must not become causal by default. Backward traversal examines incoming causal influences as possible explanations, but is not a claim that a downstream effect causes its upstream contributor.

### 7.3 Validation states and graph policy

Keep source-defined states: `candidate`, `predicted`, `verified`, `expert-approved`, `rejected` (map actual repository values). A verified passage does not necessarily establish the validity of an extracted dependency. Apply the repository's separate approval policy and require approved graph records for default reasoning; never auto-approve candidates. Rejected or conflicting links must not enter supported paths. If exploratory mode already exists, clearly label its output as hypotheses and separate it from approved-only results.

Use a consistent graph snapshot for each request. Where confidence exists, retain its source and semantics; do not invent probability values or assume independent uncertainties.

## 8. WP2 — Mathematical model registry and solver

### 8.1 Required capabilities

- Retrieve an approved model by stable ID/version and resolve its input/output bindings.
- Evaluate explicit algebraic models with numeric input quantities.
- Solve simple algebraic equalities for one designated unknown when supported and physically meaningful.
- Evaluate a baseline and modified scenario independently and compute absolute and relative change where defined.
- Return all feasible roots or report ambiguity; never arbitrarily select a root.
- Report missing inputs, inconsistent units, divide-by-zero, domain failures, no feasible solution, unsupported model types and solver timeouts.
- Record equation, original and normalized input quantities, output, assumptions, validity checks, source evidence and solver method.

Suggested MVP: Python with SymPy for restricted symbolic algebra, Pint for units, standard numeric routines for deterministic calculations and pytest for tests. Reuse installed equivalents if the repository already provides them. Numerical root finding may be added only for well-defined bounded problems with residual checks and explicit limitations. Differential equations, PDEs, arbitrary optimization and unconstrained nonlinear systems are not necessary for the original project milestone.

### 8.2 Safe equation representation

Do not run arbitrary source text, Python `eval`, shell commands, generated code or untrusted LaTeX as executable expressions. Use an allowlisted structured expression tree or vetted model functions. Restrict operators, symbols and functions, input sizes, nesting, exponent ranges, execution time and memory. If using a symbolic library, do not feed arbitrary strings to parsing functions that can evaluate Python; construct expressions from validated tokens/AST nodes and allowlisted symbolic constructors. Check each model at registration and again at execution. AI-extracted equations must be reviewed before use.

### 8.3 Illustrative model contract (not real approved data)

```json
{
  "model_id": "demo.conduction.v1",
  "expression": "Q = k * A * delta_T / L",
  "output": {"symbol": "Q", "parameter_id": "fixture.heat_flow", "unit": "W"},
  "inputs": [
    {"symbol": "k", "parameter_id": "fixture.conductivity", "unit": "W/(m*K)"},
    {"symbol": "A", "parameter_id": "fixture.area", "unit": "m^2"},
    {"symbol": "delta_T", "parameter_id": "fixture.temperature_difference", "unit": "K"},
    {"symbol": "L", "parameter_id": "fixture.thickness", "unit": "m"}
  ],
  "assumptions": ["steady state", "one-dimensional conduction", "constant conductivity", "negligible contact resistance"],
  "constraints": ["k > 0", "A > 0", "L > 0"],
  "evidence_ids": [],
  "fixture_only": true
}
```

The human-readable `expression` and `constraints` above are display fields; compile reviewed equivalents into safe executable representations. Empty evidence IDs are allowed only in isolated synthetic fixtures, never as production scientific evidence.

### 8.4 Calculation example and expected values

For one-dimensional steady conduction under the assumptions above:

\[Q = \frac{k A \Delta T}{L}\]

Use a synthetic fixture with `k = 10 W/(m*K)`, `A = 0.01 m²`, `delta_T = 20 K`, `L = 0.02 m`.

- Baseline heat flow: `100 W`.
- Change only k to `15 W/(m*K)`: `150 W`.
- Absolute change: `+50 W`; relative change: `+50%`.
- Backward target `Q >= 150 W` at the same A, delta_T and L: `k >= 15 W/(m*K)`.

These are synthetic mathematical regression values, not experimentally measured material properties or proof of product performance. Under fixed heat input rather than fixed temperature difference, the appropriate output may be temperature difference instead of heat flow. The engine must distinguish boundary conditions.

## 9. WP3 — Units, assumptions, operating conditions and validity

Implement a centralized applicability validator used by both reasoning directions before every calculation.

1. Confirm model and dependency are authorized by graph policy.
2. Check all required inputs and target parameter mappings; distinguish absent data from numeric zero.
3. Validate numeric values are finite; reject invalid units and incompatible dimensions.
4. Convert compatible inputs to canonical units; retain original units and conversion trace.
5. Verify dimensional consistency of both sides of equations, including addition and function arguments where supported.
6. Handle absolute temperature versus temperature difference correctly (offset units are not interchangeable).
7. Check physical and evidence-supported validity ranges, boundary conditions, assumptions and operating context. Distinguish inclusive/exclusive bounds.
8. Check model domain and singularities; reject unsupported expressions or ambiguous input bindings.
9. Run the solver with bounded resources; validate the output and residual if relevant.
10. Return a structured result with passed/failed/unknown checks and reasons.

A physical domain restriction is not the same as an experimentally supported validity interval. If the applicable range or required context is unknown, do not claim that a numerical prediction is verified. Distinguish an illustrative conditional calculation from an applicable engineering prediction. Never substitute invented constants or automatically extrapolate beyond a supported range.

Suggested result codes: `OK`, `MISSING_INPUT`, `UNKNOWN_ASSUMPTION`, `UNIT_MISMATCH`, `INVALID_DOMAIN`, `OUT_OF_RANGE`, `CONFLICTING_EVIDENCE`, `UNAPPROVED_MODEL`, `UNSUPPORTED_MODEL`, `AMBIGUOUS_SOLUTION`, `NO_FEASIBLE_SOLUTION`, `TIMEOUT`, `UNRESOLVED_DEPENDENCY`.

## 10. WP4 — Forward technology impact reasoning

### 10.1 Inputs and expected behavior

Inputs: start entity/parameter, proposed change (absolute target, delta or relative change), baseline values, operating context, optional target scope, maximum hops and maximum paths. Explicitly define percentage changes relative to a valid nonzero baseline.

Outputs: ordered downstream paths with entity/layer IDs, dependency directions, mechanisms, affected parameters, sign of effect, calculated baseline/changed values where available, evidence IDs, applicability checks, unknowns and ranking metadata.

### 10.2 Algorithm (implementation-independent pseudocode)

```text
validate request; pin approved graph snapshot
normalize requested change and baseline units
initialize frontier with start parameter and scenario state
while frontier nonempty and search budget remains:
    select next path deterministically
    enumerate outgoing semantic influence dependencies
    skip cycles on this path; enforce hop/path limits
    for each dependency:
        check approval, evidence, parameter mapping and conditions
        if unsupported or contradictory:
            record unresolved step; do not propagate a fabricated value
        else if approved model and sufficient applicable inputs:
            compute baseline and changed outputs separately
            record difference, effect direction and sensitivity if valid
            append new parameter state and continue
        else if evidence supports a qualitative dependency:
            record conditional qualitative effect; no numeric magnitude
            continue only as qualitative where semantics permit
        else:
            record unresolved step
rank and return bounded paths, calculations and search truncation metadata
```

Use path-local cycle detection, not a global visited set that removes valid alternate paths. Enforce max hops, frontier size, timeout and max returned paths. When several paths reach the same parameter, do not add their numeric effects unless an approved aggregation model justifies it; retain separate scenarios or mark unresolved convergence. An unknown step must not silently become a supported downstream quantitative claim. A positive sign is an increase in the target parameter, not automatically a desirable product improvement.

### 10.3 Acceptance scenario

Given the synthetic conduction model in Section 8 and a supported link from conductivity to heat flow, the engine must return a traceable `100 W → 150 W` conditional change. If no validated model links heat flow to product performance, it must not invent a percentage efficiency improvement. Report product impact as unresolved or qualitative only if supported by a separate dependency.

## 11. WP5 — Backward bottleneck and constraint reasoning

### 11.1 Inputs and expected behavior

Inputs: product/parameter limitation or requirement, target comparator and value with units, baseline scenario, candidate adjustable parameters, fixed parameters, feasible bounds, operating conditions and search limits.

Outputs: upstream candidate causes or interventions, dependency chains, required parameter values/ranges if solvable, feasibility checks, evidence and unresolved conditions. Distinguish a possible explanation, a conditional target requirement and a proven cause. The engine does not diagnose causality from graph connectivity alone.

### 11.2 Algorithm

```text
validate target, units and graph snapshot
identify constrained target parameter
trace incoming semantic influence dependencies
for each upstream candidate path:
    validate direction, evidence and conditions
    identify controllable versus fixed or unknown parameters
    if approved model can solve for one unknown:
        solve target boundary; determine inequality direction on valid domain
        filter roots by bounds, domain and operating conditions
        verify feasible result by forward substitution
        report candidate value/range and trade-offs if supported
    else if evidence supports qualitative influence:
        report conditional candidate intervention or cause
    else:
        record unresolved requirement and missing inputs
    continue upstream only through supported dependency semantics
return ranked candidates, alternative paths and limitations
```

Do not invert a non-monotonic model globally. Multiple unknowns without enough equations/constraints are underdetermined; return the missing requirements rather than selecting arbitrary values. Treat inequalities correctly when a coefficient changes sign or the function is not monotonic. Distinguish a theoretical required value from a practical material/component option that meets that requirement. Never claim a candidate satisfies all product constraints unless those constraints were represented and checked.

### 11.3 Acceptance scenario

For the synthetic conduction example, target `Q >= 150 W` with A, L and delta_T fixed and positive. The engine should derive `k >= 15 W/(m*K)` and verify the boundary by forward evaluation. If the allowed range is `k <= 12 W/(m*K)`, report no feasible solution within this model and bounds. If delta_T is unknown, return missing input instead of a guessed conductivity.

## 12. WP6 — Sensitivity, evidence, confidence and uncertainty

### 12.1 Sensitivity

For supported differentiable models, compute local sensitivity `dy/dx` symbolically or with a documented finite difference method inside the validity range. Report the operating point and units. If available and meaningful, calculate dimensionless elasticity `(x/y)*(dy/dx)`; do not compute it at zero denominator. Label local derivatives as local effects, not global guarantees.

For the synthetic conduction example, `dQ/dk = A*delta_T/L = 10 W per (W/(m*K))` and elasticity with respect to k is 1 at the baseline. Verify by finite differences. For nondifferentiable or out-of-range perturbations, return a clear unsupported or one-sided result with method disclosure.

### 12.2 Evidence trail

Every supported reasoning step must reference its exact relationship and source evidence IDs. Every quantitative step must also identify model ID/version, assumptions, inputs, output units and validation checks. Preserve source references and passage locations when available. If two evidence records conflict, report both references, mark the dependency unresolved and do not automatically choose a preferred source based on an LLM-generated confidence score.

### 12.3 Ranking and state separation

Suggested transparent MVP ranking: separate supported paths from unresolved candidates; prioritize applicable evidence-supported paths, then number of unresolved steps (ascending), then length (ascending), then stable IDs as tie-breakers. If domain relevance scores already exist, use a documented versioned ranking policy agreed with Student 2. Do not equate rank with scientific truth or present a heuristic as a calibrated probability.

Keep epistemic status distinct from execution status. For example, a calculation may complete successfully in a hypothetical fixture without being a scientifically verified result. Suggested path labels: `supported_conditional`, `qualitative_supported`, `partially_unresolved`, `unresolved`, `infeasible`. Record truncation separately from absence of valid paths.

## 13. WP7 — Service contracts and application integration

The following endpoints and payloads are proposed logical interfaces, not verified existing routes. Adapt existing application endpoints rather than breaking clients. Publish the final API/schema and share with Student 2.

| Operation | Suggested interface |
|---|---|
| Forward analysis | `POST /api/reasoning/forward` |
| Backward analysis | `POST /api/reasoning/backward` |
| Evaluate approved model | `POST /api/reasoning/models/{model_id}/evaluate` |
| Inspect model requirements | `GET /api/reasoning/models/{model_id}` |
| Evaluation export | Existing service or JSON export of deterministic reasoning results |

### Forward request fixture

```json
{
  "scenario_id": "fixture-forward-01",
  "start_parameter_id": "fixture.conductivity",
  "change": {"kind": "absolute_value", "value": 15, "unit": "W/(m*K)"},
  "baseline": {
    "fixture.conductivity": {"value": 10, "unit": "W/(m*K)"},
    "fixture.area": {"value": 0.01, "unit": "m^2"},
    "fixture.temperature_difference": {"value": 20, "unit": "K"},
    "fixture.thickness": {"value": 0.02, "unit": "m"}
  },
  "context": {"steady_state": true, "one_dimensional": true, "constant_conductivity": true, "negligible_contact_resistance": true},
  "max_hops": 6,
  "max_paths": 10
}
```

### Backward request fixture

```json
{
  "scenario_id": "fixture-backward-01",
  "target": {"parameter_id": "fixture.heat_flow", "operator": ">=", "value": 150, "unit": "W"},
  "adjustable_parameters": ["fixture.conductivity"],
  "fixed_values": {
    "fixture.area": {"value": 0.01, "unit": "m^2"},
    "fixture.temperature_difference": {"value": 20, "unit": "K"},
    "fixture.thickness": {"value": 0.02, "unit": "m"}
  },
  "bounds": {"fixture.conductivity": {"min": 1, "max": 20, "unit": "W/(m*K)"}},
  "context": {"steady_state": true, "one_dimensional": true, "constant_conductivity": true, "negligible_contact_resistance": true},
  "max_hops": 6,
  "max_paths": 10
}
```

### Expected common result structure

```json
{
  "schema_version": "1.0",
  "scenario_id": "fixture-forward-01",
  "graph_snapshot_id": "synthetic-fixture-v1",
  "direction": "forward",
  "status": "completed",
  "fixture_only": true,
  "ranking_policy_version": "proposed-v1",
  "paths": [
    {
      "rank": 1,
      "path_id": "fixture-path-01",
      "node_ids": ["fixture.material", "fixture.component"],
      "edge_ids": ["fixture.edge.conduction"],
      "status": "supported_conditional",
      "steps": [
        {
          "edge_id": "fixture.edge.conduction",
          "model_id": "demo.conduction.v1",
          "parameter_id": "fixture.heat_flow",
          "baseline": {"value": 100, "unit": "W"},
          "changed": {"value": 150, "unit": "W"},
          "delta": {"value": 50, "unit": "W"},
          "relative_change": 0.5,
          "evidence_ids": [],
          "checks": [{"name": "fixture_conditions", "status": "passed"}]
        }
      ]
    }
  ],
  "unresolved": [],
  "search_truncated": false
}
```

The synthetic response intentionally has no real evidence IDs. Production results must include verified references and full input/assumption/validity traces. Backward results additionally contain candidate parameter IDs, target comparator, feasible interval/root set, bounds, forward verification and trade-off limitations.

Return consistent validation errors for malformed requests. A valid request that cannot be solved is a normal structured unresolved/infeasible result, not an internal server error. Enforce bounded request sizes and search budgets. Keep reasoning endpoints read-only and honor existing authentication and approval rules. Do not expose secrets or private source contents beyond the application's existing access policy.

### Minimal UI integration

Extend the current Impact & Constraints or equivalent reasoning interface. Display inputs with units, path steps, mechanism, numeric baseline and changed values, candidate backward requirements, evidence links, explicit unresolved reasons and assumptions. Existing graph visualization should highlight returned paths. Provide a JSON export or equivalent backend interface for evaluation. No visual redesign is required. Do not make the conversational AI a dependency for deterministic testing.

## 14. Suggested code organization

Logical module layout only; adapt to the actual repository.

```text
reasoning/
  contracts.py             # typed scenario and result schemas
  repository_adapter.py    # approved graph/model/evidence access
  semantics.py             # edge direction and parameter binding
  model_registry.py        # reviewed models and versioning
  expression_validator.py  # restricted expression representation
  units.py                 # dimensional checks and conversions
  applicability.py         # assumptions, ranges, domain checks
  solver.py                # evaluate / solve one unknown
  sensitivity.py           # local derivatives and differences
  forward.py               # bounded downstream traversal
  backward.py              # upstream bottleneck and target search
  ranking.py               # transparent deterministic path ranking
  service.py               # orchestration and result trace
  errors.py                # typed failure / unresolved codes
  api.py                   # integration with existing backend
 tests/
  fixtures/                # isolated synthetic graph/model/scenarios
  test_units.py
  test_models.py
  test_forward.py
  test_backward.py
  test_evidence_policy.py
  test_api_integration.py
 docs/
  implementation_inventory.md
  reasoning_engine.md
  api_contract.md
  test_report.md
```

Recommended technical choices: Python, the existing graph service or a compatible graph library, existing SQLite repository access if confirmed, typed schemas (existing validation stack or Pydantic), SymPy/Pint or equivalent restricted computation tools, pytest. Pin dependencies according to the project's conventions. Do not make a new technology stack mandatory without confirming compatibility.

## 15. Implementation sequence and milestone gates

Complete these stages in order. Effort estimates and dates should be set after reviewing the repository, not assumed from this specification. Student 2 can build reference cases in parallel from the agreed contract.

| Stage | Main implementation activities | Gate before proceeding |
|---|---|---|
| M1: Baseline and contracts | Repository audit, semantic direction mapping, approval policy, scenario/result schema, synthetic fixtures | Existing application runs; baseline failures recorded; contract agreed with Student 2 |
| M2: Quantitative core | Safe model registry, unit conversions, domain and assumption checks, deterministic evaluation and simple solving | Valid numeric fixture passes; invalid and incomplete inputs return structured failures |
| M3: Forward reasoning | Integrate model computation with causal traversal, qualitative fallback, evidence trace and bounded search | Forward synthetic scenario and multi-hop/branch/cycle tests pass |
| M4: Backward reasoning | Target constraints, candidate interventions, solving, feasible bounds and forward verification | Backward fixture, infeasible and underdetermined tests pass |
| M5: Sensitivity and integration | Sensitivity, rank ordering, APIs, UI, evidence output, evaluation export | Both analysis modes callable from application and independently by Student 2 |
| M6: Real scenario integration | Load Student 2's reviewed reference case, run both directions, inspect errors, fix engine defects without altering labels | Reproducible real scenario outputs and documented limitations |
| M7: Handover | Regression/security checks, code review, documentation, merge and joint demonstration | All agreed acceptance tests pass or exceptions explicitly documented and accepted |

### Minimum viable implementation vs stretch goals

**Required for the first complete milestone:** deterministic algebraic model evaluation; safe one-unknown target solving; units and domain checks; forward and backward dependency traversal; local sensitivity for suitable models; explicit evidence and unresolved outcomes; evaluation-ready output and reproducible tests.

**Only if time and evidence permit:** multi-equation systems, uncertainty interval propagation, more advanced numerical optimization, sophisticated ranking, additional scientific domains. These are possible enhancements, not prerequisites for demonstrating the original research contribution. Do not trade away validation to add them.

## 16. Test plan and acceptance criteria

### 16.1 Testing conventions

- Use isolated, versioned test fixtures; never use or modify the production knowledge database in automated tests.
- Distinguish synthetic mathematical regression from real engineering validation. Synthetic fixtures prove code behavior, not scientific correctness of real records.
- For the simple conduction fixture, use a suggested numerical tolerance of `abs(error) <= 1e-8 + 1e-6 * abs(expected)` in normalized units. Agree domain-specific tolerances separately with Student 2 when evaluating real engineering data.
- Store inputs, expected outputs, actual outputs, graph/model version, method and failure messages. Re-running identical requests on the same snapshot should return the same substantive ordered results (timestamps/request IDs may differ).
- Exercise both success and failure states. No test may pass merely because the server returned HTTP 200.

### 16.2 Minimum test matrix

| ID | Test | Expected result |
|---|---|---|
| T01 | Evaluate baseline conduction fixture | 100 W under stated synthetic assumptions |
| T02 | Change k from 10 to 15 W/(m*K) | 150 W; +50 W; +50% |
| T03 | Enter thickness as 20 mm instead of 0.02 m | Same normalized result as T01 |
| T04 | Supply a mass unit for thickness | `UNIT_MISMATCH`; no numeric output |
| T05 | Omit delta_T | `MISSING_INPUT`; no invented value |
| T06 | Set thickness to zero or negative | `INVALID_DOMAIN`; no division by zero |
| T07 | Exceed a fixture's declared applicability range | `OUT_OF_RANGE`; no unsupported extrapolation |
| T08 | Required assumption missing | `UNKNOWN_ASSUMPTION`; calculation not asserted as applicable |
| T09 | Conflicting evidence or rejected relationship | Excluded from supported paths; explain unresolved/exclusion |
| T10 | Candidate model not approved | No production calculation; approval restriction honored |
| T11 | Malformed/untrusted expression or non-allowlisted operator | Rejected safely without executing code |
| T12 | NaN, infinity, oversized request or runaway expression | Rejected or bounded termination |
| T13 | Forward traversal through several supported dependencies | Correct ordered edge IDs and propagated parameter state |
| T14 | Structural-only relationship | No unsupported causal effect inferred |
| T15 | Graph with cycle | Terminates; no repeated state loop in returned path |
| T16 | Graph with branches and alternate routes | Distinct valid paths retained; deterministic order |
| T17 | Missing quantitative model but supported qualitative effect | Direction/condition recorded; magnitude absent |
| T18 | Unknown intermediate dependency | No supported numeric claim beyond unresolved step |
| T19 | Two paths converge on same target | No unjustified summation or double counting |
| T20 | Backward target Q >= 150 W, other inputs fixed | k >= 15 W/(m*K), verified by substitution |
| T21 | Backward target with k <= 12 W/(m*K) | No feasible solution in stated bounds |
| T22 | Backward target with multiple unknowns | Underdetermined/unresolved, not guessed solution |
| T23 | Multiple real roots with different feasible domains | Return feasible roots or documented ambiguity; no arbitrary choice |
| T24 | Negative coefficient or non-monotonic inequality | Correct domain-specific handling, or unsupported status |
| T25 | Sensitivity at baseline | dQ/dk = 10 W per (W/(m*K)); elasticity = 1 |
| T26 | Relative change with zero baseline | Undefined relative change explicitly marked |
| T27 | Temperature difference conversion | 20 K difference equals 20 °C difference; absolute temperature handled separately |
| T28 | Hop/path budget exceeded | Bounded result with `search_truncated=true` |
| T29 | Stable graph snapshot and repeated query | Same substantive path ordering and numeric results |
| T30 | End-to-end API and UI | Correct input units, paths, evidence, assumptions and unresolved messages |
| T31 | Graph integrity after all reasoning calls | No unintended writes, candidate approvals or evidence changes |
| T32 | Existing application regression suite | No new regressions caused by changes |
| T33 | Real reviewed historical case supplied by Student 2 | Evidence-linked forward/backward output; differences from reference recorded honestly |

### 16.3 Required final demonstration

1. Run the synthetic forward fixture and show baseline, changed value, units and calculation trace.
2. Run the synthetic backward target and show the required parameter bound and forward verification.
3. Demonstrate at least one missing input, invalid unit, infeasible target and unsupported path.
4. Load a Student 2-reviewed scenario and display actual evidence-linked multi-hop reasoning in both directions.
5. Export the result and demonstrate that the evaluation script can consume it without manual reformatting.
6. Show that the approved graph is unchanged by analysis.

## 17. Coordination with Student 2

The scientific evaluation owner needs stable outputs before formal experiments. Agree these interface rules early:

| Artifact | Student 1 supplies | Student 2 supplies |
|---|---|---|
| Graph schema | Entity/edge/parameter/model IDs and allowed semantics | Reviewed records matching schema, sources and validation labels |
| Model applicability | Required fields, unit/condition checks and supported solver types | Scientific assumptions, ranges, input sources and expected applicability |
| Scenario definition | Versioned request format and supported target/change types | Historical and additional engineering scenarios with reference results |
| Ranking | Versioned deterministic ranking and limit handling | Evaluation K values, relevance judgments and baseline protocol |
| Path evaluation | Ordered node/edge IDs, direction, step statuses, evidence and model traces | Reference paths or step judgments, expert feedback |
| Experiment reproduction | Executable command/service, dependency versions, graph snapshot and result files | Frozen evaluation split, metric computation and comparison reports |

### Handover contract

- Student 2 must be able to run an input scenario without the UI or conversational AI, using a documented CLI, Python function or API.
- Export scenario IDs, ranked candidate/target IDs, ordered directed edge IDs, statuses and truncation information to support Precision@K, Recall@K and path accuracy.
- Define whether the unit of ranking is a candidate entity, parameter or path before experiments; do not mix these in the same metric. Student 2 owns the formal metric definitions.
- Record graph snapshot, model versions, ranking policy, settings and source provenance. Freeze them for each comparison run.
- Do not use hidden reference answers to tune the engine during the final evaluation. Separate debugging fixtures/development cases from held-out evaluation cases where feasible.
- If Student 2's historical case has insufficient quantitative evidence, preserve qualitative and unresolved steps. Do not manufacture equations to make a visually complete six-layer chain.

## 18. Risks and mitigation

| Risk | Mitigation |
|---|---|
| Existing schema differs from this document | Inspect actual records; write adapters/migrations; document mapping |
| Approved graph is too small for meaningful paths | Coordinate with Student 2 on a bounded reviewed dataset, not automatic approval |
| AI-extracted equations or directions are incorrect | Quarantine until reviewed; enforce approved model registry |
| Equation solving becomes too broad | Focus on supported algebraic equations and one-unknown bounded targets |
| Units appear compatible but physical assumptions differ | Check quantity type, context, boundary conditions and applicability |
| Path explosion or cycles | Bounded search, path-local cycle detection and explicit truncation |
| Multiple causal effects are double-counted | Avoid aggregation without an approved combination model |
| Student 2 cannot reproduce results | Freeze versions, expose structured exports, document exact commands |
| Changes break existing UI/AI workflows | Reuse interfaces, migrate cautiously, run regression tests |
| Expert evaluation is delayed | Continue synthetic verification and report real-world validation as pending |

## 19. Definition of done — Student 1

Mark an item complete only when implementation and corresponding test evidence are available.

- [ ] Existing repository and schema audited; implementation inventory committed.
- [ ] Six-layer graph and existing validation/approval boundary preserved.
- [ ] Typed dependency semantics distinguish influence from structural associations.
- [ ] Mathematical models have explicit parameter mappings, units, assumptions and provenance.
- [ ] Safe deterministic calculation service implemented.
- [ ] Supported one-unknown backward solving and feasibility checks implemented.
- [ ] Unit conversions, dimensional validation and applicability checks implemented.
- [ ] Forward reasoning supports evidence-linked quantitative and qualitative impacts.
- [ ] Backward reasoning identifies conditional upstream candidates and checks target feasibility.
- [ ] Sensitivity computation available for supported models and labeled with units/context.
- [ ] Missing, contradictory, invalid and out-of-range cases are explicitly unresolved or infeasible.
- [ ] Traversal is bounded, deterministic and handles cycles and alternate paths.
- [ ] Reasoning never inserts unapproved knowledge or silently mutates the graph.
- [ ] API or equivalent integration works independently of AI providers.
- [ ] Existing UI displays reasoning output and important limitations.
- [ ] Versioned result export accepted by Student 2's evaluation workflow.
- [ ] Synthetic tests and application regression tests executed and recorded.
- [ ] At least one reviewed engineering scenario exercised jointly; limitations reported.
- [ ] Code, dependencies, test fixtures, setup instructions and API documentation delivered.
- [ ] Joint demonstration and handover completed.

Passing Student 1's engineering acceptance checks does not by itself establish superiority over the baselines or completion of the overall research evaluation. Student 2's formal experimental and expert assessment is still required.

## 20. Required submission artifacts

Deliver these using the existing team's repository conventions:

1. Source code and reviewed migrations, if needed, on an integration-ready branch or pull request.
2. Dependency manifest/lockfile updates, without credentials or private datasets committed.
3. `implementation_inventory.md` — actual existing modules, identified gaps and changes.
4. `reasoning_engine.md` — architecture, algorithms, model restrictions, graph semantics and known limitations.
5. `api_contract.md` — final input/output schema, examples, statuses and run instructions.
6. Versioned synthetic fixtures and automated tests.
7. `test_report.md` — exact test commands, expected/actual results, failures and regression findings.
8. Machine-readable example forward/backward outputs and real scenario result exports approved for team sharing.
9. A concise handover note to Student 2 documenting snapshot versions, ranking policy and evaluation interface.
10. A final demonstration and contribution summary for the project report.

Use actual filenames/commands from the repository in the final deliverable. Do not claim tests passed until they have run successfully. Where a requirement cannot be met, document the blocker, attempted remedy and resulting limitation.

## 21. Ready-to-use instruction for an AI coding assistant or technical developer

This report is intended to be handed directly to a developer or AI coding tool. Supply the actual repository and, if available, the approved sample dataset along with it. Use the following instruction as the implementation request:

> You are implementing Student 1's assignment for the ChainReaction of Innovation research project. Read this entire specification before modifying code. Inspect the existing repository, database schema, current graph services, model and evidence records, API/UI and tests. Produce an implementation inventory and identify actual gaps; do not recreate functionality that already exists. Extend the current system to implement the deterministic mathematical reasoning service, units and applicability validation, semantic forward impact propagation, constraint-based backward target reasoning, sensitivity analysis, evidence trace and reproducible structured results. Follow work packages WP1–WP8 and milestone gates M1–M7. Preserve approved/candidate separation, existing APIs where feasible, and database integrity. Do not invent data, sources, equations, credentials, file paths or completed test results. Use the synthetic conduction fixture to verify numerical behavior, not as scientific evidence. Coordinate the final scenario/result contract with Student 2. Implement in small tested changes and report actual files modified, test commands/results, limitations and outstanding items. Use the definition of done and acceptance test matrix as completion criteria. If repository access or scientific evidence is missing, state the blocker and develop only what can be verified safely with isolated fixtures. Do not expand the task to new agents, cloud deployment, or unrelated model training.

---

## 22. Final expected outcome

At the end of this assignment, ChainReaction should move from merely discovering connected graph nodes to providing explainable engineering impact paths with controlled quantitative calculations, upstream constraint analysis and traceable evidence. It should explicitly distinguish supported effects from conditional possibilities and unresolved hypotheses. Student 2 should be able to evaluate those outputs without needing to redesign the engine.

**Student 1's success criterion:** a reproducible, integrated, tested and evidence-grounded bidirectional reasoning engine that meets the original proposal's quantitative and constraint-aware objectives within the supported domain and clearly reports its limitations.
