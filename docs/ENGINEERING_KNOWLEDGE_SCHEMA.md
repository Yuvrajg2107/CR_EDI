# Six-Layer Engineering Knowledge Schema

**Definitions:** `app/models/schemas.py`, `app/validation/evidence_validator.py`

## 1. Exact Six Engineering Layers

1. `Layer 1: Product` — Complete engineered system (e.g., `LED Television`).
2. `Layer 2: Subsystem` — Functional assembly (e.g., `Power Management Subsystem`).
3. `Layer 3: Component` — Discrete physical/circuit element (e.g., `Power MOSFET Switch`).
4. `Layer 4: Material` — Constituent substance/compound (e.g., `Gallium Nitride`).
5. `Layer 5: Physical/Chemical Principle` — Governing physical phenomenon (e.g., `Joule Heating`, `Electroluminescence`).
6. `Layer 6: Mathematical Model` — Formal equation, variables, units, assumptions, and validity bounds.

## 2. Controlled Relationship Predicates (23)

`contains`, `consists_of`, `part_of`, `made_of`, `fabricated_from`, `emits`, `absorbs`, `converts`, `transmits`, `conducts`, `dissipates_heat`, `drives`, `controls`, `influences`, `governed_by`, `constrained_by`, `characterized_by`, `is_modelled_by`, `interacts_with`, `depends_on`, `produces`, `enables`, `connected_to`.

## 3. Scientific Validation & Evidence Categories

- Distinguishes `manufacturer_specification`, `experimental_measurement`, `literature_reported_result`, `patent_claim`, `theoretical_derivation`, `simulation`, `government_technical_report`, `database_reported_property`, `calculated_value`, and `ai_inferred_hypothesis`.
- `EvidenceValidationEngine` enforces layer hierarchy direction (rejecting/flagging lower layers `contains` higher layers), unit whitelists, balanced equation structure, >20% contradiction detection, and verbatim passage matching against source text.
- Unverified candidates (`PENDING`, `NEEDS_REVIEW`) are excluded from `KnowledgeGraphManager.get_subgraph(approved_only=True)` and reasoning engines.

