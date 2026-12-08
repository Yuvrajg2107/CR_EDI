"""Isolated synthetic engineering fixtures for mathematical software regression tests (WP2/WP8).
Never written to or confused with production scientific knowledge.
"""

from app.reasoning.contracts import MathematicalModelSpec, ModelVariableSpec
from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge, compute_snapshot_id


def build_conduction_model_spec() -> MathematicalModelSpec:
    return MathematicalModelSpec(
        model_id="demo.conduction.v1",
        version="1.0",
        model_name="Synthetic 1D Steady Thermal Conduction",
        expression="Q = k * A * delta_T / L",
        lhs_symbol="Q",
        rhs_expression="k * A * delta_T / L",
        output=ModelVariableSpec(
            symbol="Q",
            parameter_id="fixture.heat_flow",
            unit="W",
            quantity_kind="power",
            description="Heat transfer rate",
        ),
        inputs=[
            ModelVariableSpec(
                symbol="k",
                parameter_id="fixture.conductivity",
                unit="W/(m*K)",
                quantity_kind="thermal_conductivity",
                description="Thermal conductivity",
                domain_min=0.0,
                domain_min_inclusive=False,
                validity_min=0.1,
                validity_max=500.0,
            ),
            ModelVariableSpec(
                symbol="A",
                parameter_id="fixture.area",
                unit="m^2",
                quantity_kind="area",
                description="Cross-sectional area",
                domain_min=0.0,
                domain_min_inclusive=False,
            ),
            ModelVariableSpec(
                symbol="delta_T",
                parameter_id="fixture.temperature_difference",
                unit="K",
                quantity_kind="temperature_difference",
                description="Temperature difference",
            ),
            ModelVariableSpec(
                symbol="L",
                parameter_id="fixture.thickness",
                unit="m",
                quantity_kind="length",
                description="Conduction path thickness",
                domain_min=0.0,
                domain_min_inclusive=False,
            ),
        ],
        assumptions=[
            "steady state",
            "one-dimensional conduction",
            "constant conductivity",
            "negligible contact resistance",
        ],
        required_context={
            "steady_state": True,
            "one_dimensional": True,
            "constant_conductivity": True,
            "negligible_contact_resistance": True,
        },
        constraints=["k > 0", "A > 0", "L > 0"],
        evidence_ids=[],
        review_status="APPROVED",
        fixture_only=True,
    )


def build_synthetic_conduction_snapshot() -> KnowledgeSnapshot:
    model = build_conduction_model_spec()
    entities = {
        "fixture.material": {"id": "fixture.material", "name": "Synthetic Conductive Material", "layer": "Layer 4: Material", "review_status": "APPROVED"},
        "fixture.component": {"id": "fixture.component", "name": "Synthetic Heat Spreader", "layer": "Layer 3: Component", "review_status": "APPROVED"},
        "fixture.product": {"id": "fixture.product", "name": "Synthetic Thermal Assembly", "layer": "Layer 1: Product", "review_status": "APPROVED"},
    }
    edges = [
        SnapshotEdge(
            id="fixture.edge.conduction",
            source_id="fixture.material",
            source_name="Synthetic Conductive Material",
            target_id="fixture.component",
            target_name="Synthetic Heat Spreader",
            predicate="influences",
            explanation="1D steady conduction links conductivity k to heat flow Q.",
            relationship_type="CAUSAL",
            review_status="APPROVED",
            model_id=model.model_id,
            input_parameter_id="fixture.conductivity",
            output_parameter_id="fixture.heat_flow",
            evidence_ids=["fixture.ev.1"],
        ),
        SnapshotEdge(
            id="fixture.edge.structural_only",
            source_id="fixture.product",
            source_name="Synthetic Thermal Assembly",
            target_id="fixture.component",
            target_name="Synthetic Heat Spreader",
            predicate="contains",
            explanation="Structural containment only; no quantitative product-efficiency model.",
            relationship_type="STRUCTURAL",
            review_status="APPROVED",
        ),
    ]
    snap_id = compute_snapshot_id(list(entities.keys()), [e.id for e in edges], [model.model_id], ["fixture.ev.1"])
    return KnowledgeSnapshot(
        snapshot_id=snap_id,
        approved_only=True,
        fixture_only=True,
        entities_by_id=entities,
        entity_id_by_name={v["name"]: k for k, v in entities.items()},
        edges=edges,
        models={model.model_id: model},
    )

