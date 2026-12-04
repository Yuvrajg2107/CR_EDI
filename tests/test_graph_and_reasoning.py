"""Tests for Knowledge Graph construction, Forward Impact, Backward Constraint, Gap Detection, and Math Engine."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.session import init_db
from app.graph.manager import KnowledgeGraphManager
from app.models.database import ExtractedEntityModel, MathematicalModelModel
from app.reasoning.backward_constraint import BackwardConstraintEngine
from app.reasoning.forward_impact import ForwardImpactEngine
from app.reasoning.gap_detector import KnowledgeGapDetector
from app.reasoning.math_engine import safe_math_engine


@pytest.fixture
def isolated_db(tmp_path):
    db_file = tmp_path / "reasoning_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with Session() as db:
        ent = ExtractedEntityModel(
            id="ent-mosfet",
            name="Power MOSFET",
            normalized_name="Power Mosfet",
            layer="Layer 3: Component",
            review_status="APPROVED",
            approved_by="test",
        )
        db.add(ent)
        db.flush()
        mod = MathematicalModelModel(
            entity_id=ent.id,
            model_name="MOSFET Conduction Loss",
            equation="P = I^2 * R",
            variables_json='{"P": "Power loss", "I": "Drain current", "R": "On-resistance"}',
            units_json='{"P": "W", "I": "A", "R": "Ohm"}',
            assumptions="Steady-state ohmic conduction.",
            review_status="APPROVED",
            approved_by="test",
        )
        db.add(mod)
        db.commit()
    yield Session
    eng.dispose()


@pytest.fixture
def populated_graph():
    gm = KnowledgeGraphManager()
    gm.add_entity("id1", "LED Television", "Layer 1: Product")
    gm.add_entity("id2", "Power Management Subsystem", "Layer 2: Subsystem")
    gm.add_entity("id3", "Power MOSFET", "Layer 3: Component")
    gm.add_entity("id4", "Gallium Nitride", "Layer 4: Material")
    gm.add_entity("id5", "Joule Heating", "Layer 5: Physical/Chemical Principle")

    gm.add_relationship("r1", "LED Television", "Power Management Subsystem", "contains")
    gm.add_relationship("r2", "Power Management Subsystem", "Power MOSFET", "contains")
    gm.add_relationship("r3", "Power MOSFET", "Gallium Nitride", "made_of")
    gm.add_relationship("r4", "Power MOSFET", "Joule Heating", "governed_by")
    return gm


def test_graph_manager_subgraph(populated_graph):
    subgraph = populated_graph.get_subgraph()
    assert subgraph["stats"]["total_nodes"] == 5
    assert subgraph["stats"]["total_edges"] == 4


def test_forward_impact_reasoning(populated_graph, isolated_db):
    engine = ForwardImpactEngine(gm=populated_graph)
    with isolated_db() as db:
        result = engine.analyze_impact(
            starting_entity="Gallium Nitride",
            property_change_description="10x higher breakdown electric field",
            db=db,
        )
    assert result.starting_entity == "Gallium Nitride"
    assert len(result.product_performance_impacts) >= 1
    assert any("LED Television" in p["product"] for p in result.product_performance_impacts)
    assert len(result.supporting_equations) >= 1
    assert any("MOSFET Conduction Loss" in eq for eq in result.supporting_equations)


def test_backward_constraint_reasoning(populated_graph, isolated_db):
    engine = BackwardConstraintEngine(gm=populated_graph)
    with isolated_db() as db:
        result = engine.analyze_bottleneck(
            product_name="LED Television",
            limitation_description="High switching losses at 100 kHz",
            db=db,
        )
    assert "LED Television" in result.target_product_limitation
    assert len(result.subsystem_bottlenecks) >= 1
    assert len(result.component_constraints) >= 1
    assert len(result.material_property_limits) >= 1


def test_backward_missing_product_returns_empty_not_hardcoded(populated_graph, isolated_db):
    engine = BackwardConstraintEngine(gm=populated_graph)
    with isolated_db() as db:
        result = engine.analyze_bottleneck("Nonexistent Product", "Unknown issue", db=db)
    assert result.subsystem_bottlenecks == []
    assert result.component_constraints == []
    assert result.material_property_limits == []


def test_safe_math_calculation(isolated_db):
    with isolated_db() as db:
        ok = safe_math_engine.evaluate_model("MOSFET Conduction Loss", {"I": 2.0, "R": 0.5}, db)
        assert ok["success"] is True
        assert abs(ok["result"] - 2.0) < 1e-6

        missing = safe_math_engine.evaluate_model("MOSFET Conduction Loss", {"I": 2.0}, db)
        assert missing["success"] is False
        assert "R" in missing["missing_variables"]


def test_gap_detector(populated_graph):
    populated_graph.add_entity("id_orphan", "Solar Inverter", "Layer 1: Product")
    detector = KnowledgeGapDetector(gm=populated_graph)
    gaps = detector.detect_gaps()
    assert len(gaps) >= 1
    assert any(g.entity_name == "Solar Inverter" for g in gaps)
    assert any(g.gap_type == "MISSING_SUBSYSTEM_STRUCTURE" for g in gaps)
