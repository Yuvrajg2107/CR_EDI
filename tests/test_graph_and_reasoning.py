"""Tests for Knowledge Graph construction, Forward Impact, Backward Constraint, and Gap Detection."""

import pytest
from app.graph.manager import KnowledgeGraphManager
from app.reasoning.forward_impact import ForwardImpactEngine
from app.reasoning.backward_constraint import BackwardConstraintEngine
from app.reasoning.gap_detector import KnowledgeGapDetector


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


def test_forward_impact_reasoning(populated_graph):
    engine = ForwardImpactEngine(gm=populated_graph)
    result = engine.analyze_impact(
        starting_entity="Gallium Nitride",
        property_change_description="10x higher breakdown electric field"
    )
    assert result.starting_entity == "Gallium Nitride"
    assert len(result.product_performance_impacts) >= 1
    assert any("LED Television" in p["product"] for p in result.product_performance_impacts)
    assert len(result.supporting_equations) >= 1


def test_backward_constraint_reasoning(populated_graph):
    engine = BackwardConstraintEngine(gm=populated_graph)
    result = engine.analyze_bottleneck(
        product_name="LED Television",
        limitation_description="High switching losses at 100 kHz"
    )
    assert "LED Television" in result.target_product_limitation
    assert len(result.subsystem_bottlenecks) >= 1
    assert len(result.component_constraints) >= 1
    assert len(result.material_property_limits) >= 1


def test_gap_detector(populated_graph):
    # Add an orphaned product with no subsystems
    populated_graph.add_entity("id_orphan", "Solar Inverter", "Layer 1: Product")
    detector = KnowledgeGapDetector(gm=populated_graph)
    gaps = detector.detect_gaps()
    assert len(gaps) >= 1
    assert any(g.entity_name == "Solar Inverter" for g in gaps)
    assert any(g.gap_type == "MISSING_SUBSYSTEM_STRUCTURE" for g in gaps)
