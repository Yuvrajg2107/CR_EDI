"""Tests for Innovation Opportunity Discovery Engine."""

import pytest
from app.graph.manager import KnowledgeGraphManager
from app.innovation.opportunity_engine import InnovationDiscoveryEngine


def test_innovation_discovery():
    gm = KnowledgeGraphManager()
    gm.add_entity("e1", "LED Television", "Layer 1: Product")
    gm.add_entity("e2", "Silicon", "Layer 4: Material")
    gm.add_entity("e3", "Gallium Nitride", "Layer 4: Material")
    gm.add_entity("e4", "Thermal Dissipation Subsystem", "Layer 2: Subsystem")
    
    engine = InnovationDiscoveryEngine(gm=gm)
    opportunities = engine.discover_opportunities()

    assert len(opportunities) >= 1
    op = opportunities[0]
    assert op.title is not None
    assert op.problem is not None
    assert op.candidate_intervention is not None
    assert len(op.advantages) >= 1
    assert len(op.trade_offs) >= 1
    assert len(op.supporting_models) >= 1
    assert op.confidence > 0.0
