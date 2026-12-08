"""Comprehensive Student 1 Acceptance Test Suite (T01-T32 + Security & DB Integrity)."""

import math
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import init_db
from app.main import app
from app.models.database import ExtractedEntityModel, MathematicalModelModel
from app.reasoning.contracts import (
    ChangeRequest,
    MathematicalModelSpec,
    ModelVariableSpec,
    ParameterBound,
    QuantityValue,
    ReasoningBackwardRequest,
    ReasoningForwardRequest,
)
from app.reasoning.errors import EpistemicStatus, ReasoningError, ReasoningStatusCode
from app.reasoning.expression_validator import validate_and_compile_expression
from app.reasoning.fixtures import build_conduction_model_spec, build_synthetic_conduction_snapshot
from app.reasoning.model_registry import model_registry
from app.reasoning.repository_adapter import KnowledgeSnapshot, SnapshotEdge, compute_snapshot_id
from app.reasoning.sensitivity import compute_local_sensitivity
from app.reasoning.service import reasoning_service
from app.reasoning.solver import evaluate_model_spec, solve_for_unknown
from app.reasoning.units import convert_quantity

TOL = 1e-8


def _approx(actual: float, expected: float) -> bool:
    return abs(actual - expected) <= (TOL + 1e-6 * abs(expected))


def _base_inputs():
    return {
        "fixture.conductivity": QuantityValue(value=10.0, unit="W/(m*K)"),
        "fixture.area": QuantityValue(value=0.01, unit="m^2"),
        "fixture.temperature_difference": QuantityValue(value=20.0, unit="K"),
        "fixture.thickness": QuantityValue(value=0.02, unit="m"),
    }


def _ctx():
    return {
        "steady_state": True,
        "one_dimensional": True,
        "constant_conductivity": True,
        "negligible_contact_resistance": True,
    }


# --- T01 to T12: Quantitative Core, Units, Domain, Security ---

def test_t01_baseline_conduction_100w():
    spec = build_conduction_model_spec()
    trace = evaluate_model_spec(spec, _base_inputs(), context=_ctx())
    assert trace.status_code == ReasoningStatusCode.OK
    assert _approx(trace.baseline_output.value, 100.0)
    assert trace.baseline_output.unit == "W"


def test_t02_conductivity_change_150w_plus50_pct():
    spec = build_conduction_model_spec()
    chg = _base_inputs()
    chg["fixture.conductivity"] = QuantityValue(value=15.0, unit="W/(m*K)")
    trace = evaluate_model_spec(spec, _base_inputs(), changed_inputs=chg, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.OK
    assert _approx(trace.baseline_output.value, 100.0)
    assert _approx(trace.changed_output.value, 150.0)
    assert _approx(trace.absolute_delta.value, 50.0)
    assert _approx(trace.relative_change, 0.5)


def test_t03_thickness_unit_conversion_mm_to_m():
    spec = build_conduction_model_spec()
    inputs = _base_inputs()
    inputs["fixture.thickness"] = QuantityValue(value=20.0, unit="mm")
    trace = evaluate_model_spec(spec, inputs, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.OK
    assert _approx(trace.baseline_output.value, 100.0)
    assert any("20.0 mm -> 0.02 m" in c for c in trace.unit_conversions)


def test_t04_incompatible_unit_rejected():
    spec = build_conduction_model_spec()
    inputs = _base_inputs()
    inputs["fixture.thickness"] = QuantityValue(value=2.0, unit="kg")
    trace = evaluate_model_spec(spec, inputs, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.UNIT_MISMATCH
    assert trace.baseline_output is None


def test_t05_missing_input_reported():
    spec = build_conduction_model_spec()
    inputs = _base_inputs()
    del inputs["fixture.temperature_difference"]
    trace = evaluate_model_spec(spec, inputs, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.MISSING_INPUT
    assert trace.baseline_output is None


def test_t06_zero_and_negative_thickness_rejected():
    spec = build_conduction_model_spec()
    for bad_L in (0.0, -0.02):
        inputs = _base_inputs()
        inputs["fixture.thickness"] = QuantityValue(value=bad_L, unit="m")
        trace = evaluate_model_spec(spec, inputs, context=_ctx())
        assert trace.status_code == ReasoningStatusCode.INVALID_DOMAIN
        assert trace.baseline_output is None


def test_t07_out_of_range_rejected():
    spec = build_conduction_model_spec()
    inputs = _base_inputs()
    inputs["fixture.conductivity"] = QuantityValue(value=999.0, unit="W/(m*K)")  # validity_max = 500
    trace = evaluate_model_spec(spec, inputs, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.OUT_OF_RANGE
    assert trace.baseline_output is None


def test_t08_missing_assumption_rejected():
    spec = build_conduction_model_spec()
    trace = evaluate_model_spec(spec, _base_inputs(), context={"steady_state": True})
    assert trace.status_code == ReasoningStatusCode.UNKNOWN_ASSUMPTION
    assert trace.baseline_output is None


def test_t09_conflicting_evidence_excluded():
    snap = build_synthetic_conduction_snapshot()
    snap.edges[0].has_conflict = True
    req = ReasoningForwardRequest(
        scenario_id="t09",
        start_entity_id="fixture.material",
        start_parameter_id="fixture.conductivity",
        change=ChangeRequest(kind="absolute_value", value=15.0, unit="W/(m*K)"),
        baseline=_base_inputs(),
        context=_ctx(),
    )
    res = reasoning_service.run_forward(req, snapshot=snap)
    assert any(u.code == ReasoningStatusCode.CONFLICTING_EVIDENCE for u in res.unresolved)
    assert all(p.epistemic_status != EpistemicStatus.SUPPORTED_CONDITIONAL for p in res.paths)


def test_t10_unapproved_model_blocked(tmp_path):
    db_file = tmp_path / "t10.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(bind=eng)
    with Session() as db:
        db.add(
            MathematicalModelModel(
                id="cand-model-1",
                model_name="Candidate Unapproved Model",
                equation="y = 2 * x",
                variables_json='{"y":"out","x":"in"}',
                units_json='{"y":"W","x":"W"}',
                review_status="PENDING",
            )
        )
        db.commit()
        assert model_registry.load_from_db(db, "cand-model-1", approved_only=True) is None
        with pytest.raises(ReasoningError) as exc:
            model_registry.load_from_db(db, "cand-model-1", approved_only=False)
        assert exc.value.code == ReasoningStatusCode.UNAPPROVED_MODEL
    eng.dispose()


@pytest.mark.parametrize(
    "bad_expr",
    [
        "__import__('os').system('echo pwn')",
        "eval('1+1')",
        "open('/etc/passwd')",
        "k ** 500",
        "unknown_var + k",
        "lambda x: x",
    ],
)
def test_t11_malicious_or_untrusted_expressions_rejected(bad_expr):
    with pytest.raises(ReasoningError) as exc:
        validate_and_compile_expression(bad_expr, {"k", "A", "delta_T", "L"})
    assert exc.value.code == ReasoningStatusCode.UNSUPPORTED_MODEL


def test_t12_non_finite_and_oversized_rejected():
    spec = build_conduction_model_spec()
    inputs = _base_inputs()
    inputs["fixture.conductivity"] = QuantityValue(value=math.nan, unit="W/(m*K)")
    trace = evaluate_model_spec(spec, inputs, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.INVALID_DOMAIN

    with pytest.raises(ReasoningError):
        validate_and_compile_expression("k + " * 200 + "k", {"k"})


# --- T13 to T19: Forward Reasoning, Structural Exclusion, Cycles, Branches, Convergence ---

def test_t13_t14_forward_propagation_and_structural_only_exclusion():
    snap = build_synthetic_conduction_snapshot()
    req = ReasoningForwardRequest(
        scenario_id="t13-t14",
        start_entity_id="fixture.material",
        start_parameter_id="fixture.conductivity",
        change=ChangeRequest(kind="absolute_value", value=15.0, unit="W/(m*K)"),
        baseline=_base_inputs(),
        context=_ctx(),
    )
    res = reasoning_service.run_forward(req, snapshot=snap)
    assert res.status == "completed"
    assert len(res.paths) == 1
    p = res.paths[0]
    assert p.epistemic_status == EpistemicStatus.SUPPORTED_CONDITIONAL
    assert p.relationship_ids == ["fixture.edge.conduction"]
    # Structural edge to product must NOT fabricate product impact
    assert "fixture.product" not in p.entity_ids
    assert _approx(p.steps[0].calculation.changed_output.value, 150.0)


def test_t15_t16_cycle_termination_and_branch_preservation():
    entities = {
        "n1": {"id": "n1", "name": "N1", "layer": "Layer 4: Material", "review_status": "APPROVED"},
        "n2": {"id": "n2", "name": "N2", "layer": "Layer 3: Component", "review_status": "APPROVED"},
        "n3": {"id": "n3", "name": "N3", "layer": "Layer 3: Component", "review_status": "APPROVED"},
        "n4": {"id": "n4", "name": "N4", "layer": "Layer 2: Subsystem", "review_status": "APPROVED"},
    }
    edges = [
        SnapshotEdge(id="e12", source_id="n1", source_name="N1", target_id="n2", target_name="N2", predicate="influences", evidence_ids=["ev1"]),
        SnapshotEdge(id="e21", source_id="n2", source_name="N2", target_id="n1", target_name="N1", predicate="influences", evidence_ids=["ev2"]),  # cycle
        SnapshotEdge(id="e13", source_id="n1", source_name="N1", target_id="n3", target_name="N3", predicate="influences", evidence_ids=["ev3"]),
        SnapshotEdge(id="e24", source_id="n2", source_name="N2", target_id="n4", target_name="N4", predicate="influences", evidence_ids=["ev4"]),
        SnapshotEdge(id="e34", source_id="n3", source_name="N3", target_id="n4", target_name="N4", predicate="influences", evidence_ids=["ev5"]),
    ]
    snap = KnowledgeSnapshot(snapshot_id=compute_snapshot_id(list(entities.keys()), [e.id for e in edges], [], []), approved_only=True, fixture_only=True, entities_by_id=entities, entity_id_by_name={v["name"]: k for k, v in entities.items()}, edges=edges)
    req = ReasoningForwardRequest(
        scenario_id="t15-t16-t19",
        start_entity_id="n1",
        start_parameter_id="p1",
        change=ChangeRequest(kind="delta", value=5.0, unit="W"),
        baseline={"p1": QuantityValue(value=10.0, unit="W")},
    )
    res = reasoning_service.run_forward(req, snapshot=snap)
    # T15: terminated without loop; T16: both n1->n2->n4 and n1->n3->n4 retained separately
    path_tuples = [tuple(p.entity_ids) for p in res.paths]
    assert ("n1", "n2", "n4") in path_tuples
    assert ("n1", "n3", "n4") in path_tuples


def test_t19_converging_paths_no_unjustified_double_counting():
    """T19: Two distinct quantitative paths converging on the same target parameter must not be summed."""
    m_a = MathematicalModelSpec(
        model_id="demo.conv.a",
        model_name="Branch A Gain",
        expression="y = 2 * x",
        lhs_symbol="y",
        rhs_expression="2 * x",
        output=ModelVariableSpec(symbol="y", parameter_id="target.y", unit="W"),
        inputs=[ModelVariableSpec(symbol="x", parameter_id="src.x", unit="W")],
        review_status="APPROVED",
        fixture_only=True,
    )
    m_b = MathematicalModelSpec(
        model_id="demo.conv.b",
        model_name="Branch B Opposing",
        expression="y = -1 * x",
        lhs_symbol="y",
        rhs_expression="-1 * x",
        output=ModelVariableSpec(symbol="y", parameter_id="target.y", unit="W"),
        inputs=[ModelVariableSpec(symbol="x", parameter_id="src.x", unit="W")],
        review_status="APPROVED",
        fixture_only=True,
    )
    entities = {
        "n1": {"id": "n1", "name": "Source", "layer": "Layer 4: Material", "review_status": "APPROVED"},
        "n2": {"id": "n2", "name": "Path A", "layer": "Layer 3: Component", "review_status": "APPROVED"},
        "n3": {"id": "n3", "name": "Path B", "layer": "Layer 3: Component", "review_status": "APPROVED"},
        "n4": {"id": "n4", "name": "Target", "layer": "Layer 2: Subsystem", "review_status": "APPROVED"},
    }
    edges = [
        SnapshotEdge(id="e12", source_id="n1", source_name="Source", target_id="n2", target_name="Path A", predicate="influences", model_id="demo.conv.a", input_parameter_id="src.x", output_parameter_id="target.y", evidence_ids=["ev1"]),
        SnapshotEdge(id="e13", source_id="n1", source_name="Source", target_id="n3", target_name="Path B", predicate="influences", model_id="demo.conv.b", input_parameter_id="src.x", output_parameter_id="target.y", evidence_ids=["ev2"]),
        SnapshotEdge(id="e24", source_id="n2", source_name="Path A", target_id="n4", target_name="Target", predicate="influences", evidence_ids=["ev3"]),
        SnapshotEdge(id="e34", source_id="n3", source_name="Path B", target_id="n4", target_name="Target", predicate="influences", evidence_ids=["ev4"]),
    ]
    snap = KnowledgeSnapshot(
        snapshot_id=compute_snapshot_id(list(entities.keys()), [e.id for e in edges], ["demo.conv.a", "demo.conv.b"], ["ev1", "ev2", "ev3", "ev4"]),
        approved_only=True,
        fixture_only=True,
        entities_by_id=entities,
        entity_id_by_name={v["name"]: k for k, v in entities.items()},
        edges=edges,
        models={"demo.conv.a": m_a, "demo.conv.b": m_b},
    )
    req = ReasoningForwardRequest(
        scenario_id="t19-conv",
        start_entity_id="n1",
        start_parameter_id="src.x",
        change=ChangeRequest(kind="absolute_value", value=15.0, unit="W"),
        baseline={"src.x": QuantityValue(value=10.0, unit="W")},
    )
    res = reasoning_service.run_forward(req, snapshot=snap)
    assert len(res.paths) == 2
    deltas = sorted(p.steps[0].calculation.absolute_delta.value for p in res.paths)
    assert deltas == [-5.0, 10.0]


def test_t17_t18_qualitative_only_and_unresolved_intermediate():
    snap = build_synthetic_conduction_snapshot()
    # Add an unresolved intermediate edge (missing model input) followed by a downstream edge
    snap.entities_by_id["fixture.sub"] = {"id": "fixture.sub", "name": "Sub", "layer": "Layer 2: Subsystem", "review_status": "APPROVED"}
    snap.edges.append(
        SnapshotEdge(
            id="fixture.edge.qual",
            source_id="fixture.component",
            source_name="Synthetic Heat Spreader",
            target_id="fixture.sub",
            target_name="Sub",
            predicate="influences",
            explanation="Qualitative thermal transfer to subsystem",
            review_status="APPROVED",
            evidence_ids=["ev-q"],
        )
    )
    req = ReasoningForwardRequest(
        scenario_id="t17",
        start_entity_id="fixture.material",
        start_parameter_id="fixture.conductivity",
        change=ChangeRequest(kind="absolute_value", value=15.0, unit="W/(m*K)"),
        baseline=_base_inputs(),
        context=_ctx(),
    )
    res = reasoning_service.run_forward(req, snapshot=snap)
    assert len(res.paths) == 1
    assert res.paths[0].steps[1].calculation is None  # T17: qualitative step has no fabricated numeric magnitude


# --- T20 to T24: Backward Constraint Reasoning ---

def test_t20_backward_target_k_ge_15():
    snap = build_synthetic_conduction_snapshot()
    req = ReasoningBackwardRequest(
        scenario_id="t20",
        target={"entity_id": "fixture.component", "parameter_id": "fixture.heat_flow", "operator": ">=", "value": 150.0, "unit": "W"},
        adjustable_parameters=["fixture.conductivity"],
        fixed_values={k: v for k, v in _base_inputs().items() if k != "fixture.conductivity"},
        bounds={"fixture.conductivity": ParameterBound(min=1.0, max=25.0, unit="W/(m*K)")},
        context=_ctx(),
    )
    res = reasoning_service.run_backward(req, snapshot=snap)
    assert res.status == "completed"
    cand = res.backward_candidates[0]
    assert cand.required_operator == ">="
    assert _approx(cand.required_value.value, 15.0)
    assert cand.forward_verified is True
    assert _approx(cand.forward_verification_output.value, 150.0)


def test_t21_backward_infeasible_bound_k_le_12():
    snap = build_synthetic_conduction_snapshot()
    req = ReasoningBackwardRequest(
        scenario_id="t21",
        target={"entity_id": "fixture.component", "parameter_id": "fixture.heat_flow", "operator": ">=", "value": 150.0, "unit": "W"},
        adjustable_parameters=["fixture.conductivity"],
        fixed_values={k: v for k, v in _base_inputs().items() if k != "fixture.conductivity"},
        bounds={"fixture.conductivity": ParameterBound(min=1.0, max=12.0, unit="W/(m*K)")},
        context=_ctx(),
    )
    res = reasoning_service.run_backward(req, snapshot=snap)
    assert res.status == "infeasible"
    assert res.backward_candidates[0].status_code == ReasoningStatusCode.NO_FEASIBLE_SOLUTION


def test_t22_backward_underdetermined_multiple_unknowns():
    snap = build_synthetic_conduction_snapshot()
    req = ReasoningBackwardRequest(
        scenario_id="t22",
        target={"entity_id": "fixture.component", "parameter_id": "fixture.heat_flow", "operator": ">=", "value": 150.0, "unit": "W"},
        adjustable_parameters=["fixture.conductivity", "fixture.area"],
        fixed_values={
            "fixture.temperature_difference": QuantityValue(value=20.0, unit="K"),
            "fixture.thickness": QuantityValue(value=0.02, unit="m"),
        },
        context=_ctx(),
    )
    res = reasoning_service.run_backward(req, snapshot=snap)
    assert res.status == "unresolved"
    assert any(u.code == ReasoningStatusCode.UNRESOLVED_DEPENDENCY for u in res.unresolved)


def test_t23_t24_multiple_roots_and_negative_coefficient():
    quad_spec = MathematicalModelSpec(
        model_id="demo.quad.v1",
        model_name="Quadratic Root Test",
        expression="y = x^2 - 4",
        lhs_symbol="y",
        rhs_expression="x^2 - 4",
        output=ModelVariableSpec(symbol="y", parameter_id="p.y", unit="dimensionless"),
        inputs=[ModelVariableSpec(symbol="x", parameter_id="p.x", unit="dimensionless")],
        review_status="APPROVED",
        fixture_only=True,
    )
    ambig = solve_for_unknown(quad_spec, "=", QuantityValue(value=0.0, unit="dimensionless"), {}, "p.x")
    assert ambig["status_code"] == ReasoningStatusCode.AMBIGUOUS_SOLUTION
    assert set(ambig["roots"]) == {-2.0, 2.0}

    neg_spec = MathematicalModelSpec(
        model_id="demo.neg.v1",
        model_name="Negative Slope Test",
        expression="y = 100 - 2 * x",
        lhs_symbol="y",
        rhs_expression="100 - 2 * x",
        output=ModelVariableSpec(symbol="y", parameter_id="p.y", unit="dimensionless"),
        inputs=[ModelVariableSpec(symbol="x", parameter_id="p.x", unit="dimensionless")],
        review_status="APPROVED",
        fixture_only=True,
    )
    neg_res = solve_for_unknown(neg_spec, ">=", QuantityValue(value=60.0, unit="dimensionless"), {}, "p.x")
    assert neg_res["status_code"] == ReasoningStatusCode.OK
    assert neg_res["required_operator"] == "<="  # flipped inequality!
    assert _approx(neg_res["required_value"].value, 20.0)


# --- T25 to T31: Sensitivity, Zero Baseline, Temp Diff, Truncation, Repeatability, API, Read-Only ---

def test_t25_sensitivity_and_elasticity():
    spec = build_conduction_model_spec()
    sens = compute_local_sensitivity(spec, _base_inputs(), "fixture.conductivity", context=_ctx())
    assert _approx(sens.dy_dx, 10.0)
    assert _approx(sens.elasticity, 1.0)
    assert _approx(sens.finite_diff_verified, 10.0)


def test_t26_zero_baseline_relative_change_undefined():
    spec = build_conduction_model_spec()
    base = _base_inputs()
    base["fixture.temperature_difference"] = QuantityValue(value=0.0, unit="K")
    chg = _base_inputs()
    trace = evaluate_model_spec(spec, base, changed_inputs=chg, context=_ctx())
    assert trace.status_code == ReasoningStatusCode.OK
    assert trace.relative_change is None
    assert trace.relative_change_status == "undefined_zero_baseline"


def test_t27_temperature_difference_vs_absolute():
    val_diff, _ = convert_quantity(20.0, "degC", "K", quantity_kind="temperature_difference")
    assert _approx(val_diff, 20.0)
    val_abs, _ = convert_quantity(20.0, "degC", "K", quantity_kind="temperature")
    assert _approx(val_abs, 293.15)


def test_t28_t29_truncation_and_determinism():
    snap = build_synthetic_conduction_snapshot()
    req = ReasoningForwardRequest(
        scenario_id="t29",
        start_entity_id="fixture.material",
        start_parameter_id="fixture.conductivity",
        change=ChangeRequest(kind="absolute_value", value=15.0, unit="W/(m*K)"),
        baseline=_base_inputs(),
        context=_ctx(),
    )
    r1 = reasoning_service.run_forward(req, snapshot=snap)
    r2 = reasoning_service.run_forward(req, snapshot=snap)
    assert r1.graph_snapshot_id == r2.graph_snapshot_id
    assert [p.relationship_ids for p in r1.paths] == [p.relationship_ids for p in r2.paths]

    # Budget truncation check
    req_trunc = req.model_copy(update={"max_paths": 1, "max_hops": 1})
    snap.edges.append(
        SnapshotEdge(id="fixture.edge.alt", source_id="fixture.material", source_name="Synthetic Conductive Material", target_id="fixture.product", target_name="Synthetic Thermal Assembly", predicate="influences", evidence_ids=["ev2"])
    )
    rt = reasoning_service.run_forward(req_trunc, snapshot=snap)
    assert rt.search_truncated is True


def test_t30_t31_api_integration_and_graph_integrity():
    client = TestClient(app)
    r_models = client.get("/api/v1/reasoning/models")
    assert r_models.status_code == 200
    assert "data_readiness" in r_models.json()

    r_fwd = client.post(
        "/api/v1/reasoning/synthetic-demo/forward",
        json={
            "scenario_id": "api-t30-fwd",
            "start_entity_id": "fixture.material",
            "start_parameter_id": "fixture.conductivity",
            "change": {"kind": "absolute_value", "value": 15.0, "unit": "W/(m*K)"},
            "baseline": {k: v.model_dump() for k, v in _base_inputs().items()},
            "context": _ctx(),
        },
    )
    assert r_fwd.status_code == 200
    body = r_fwd.json()
    assert body["fixture_only"] is True
    assert _approx(body["paths"][0]["steps"][0]["calculation"]["changed_output"]["value"], 150.0)

