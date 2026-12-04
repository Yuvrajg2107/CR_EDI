"""Tests for Innovation Opportunity Discovery Engine."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.session import init_db
from app.graph.manager import KnowledgeGraphManager
from app.innovation.opportunity_engine import InnovationDiscoveryEngine


def test_innovation_discovery(tmp_path):
    db_file = tmp_path / "innov_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    gm = KnowledgeGraphManager()
    gm.add_entity("e1", "LED Television", "Layer 1: Product")
    gm.add_entity("e2", "Power Management Subsystem", "Layer 2: Subsystem")
    gm.add_entity("e3", "Power MOSFET Switch", "Layer 3: Component")
    gm.add_entity("e4", "Silicon", "Layer 4: Material")
    gm.add_entity("e5", "Gallium Nitride", "Layer 4: Material")
    gm.add_relationship("r1", "LED Television", "Power Management Subsystem", "contains")
    gm.add_relationship("r2", "Power Management Subsystem", "Power MOSFET Switch", "contains")
    gm.add_relationship("r3", "Power MOSFET Switch", "Silicon", "made_of")
    gm.add_relationship("r4", "Power MOSFET Switch", "Gallium Nitride", "made_of")

    engine = InnovationDiscoveryEngine(gm=gm)
    with Session() as db:
        opportunities = engine.discover_opportunities(db=db)

    assert len(opportunities) >= 1
    op = opportunities[0]
    assert op.hypothesis_status == "HYPOTHESIS_REQUIRING_VERIFICATION"
    assert "Power MOSFET Switch" in op.title
    assert len(op.advantages) >= 1
    assert len(op.trade_offs) >= 1
    assert op.confidence > 0.0
    eng.dispose()
