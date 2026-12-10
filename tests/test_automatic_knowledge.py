from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.agents.db_integrator import DatabaseIntegrationAgent
from app.agents.knowledge_validator import knowledge_validation_agent
from app.core.config import settings
from app.models.database import Base, DocumentRecord, EvidenceRecordModel, ExtractedRelationshipModel, ReviewHistoryModel
from app.models.schemas import DocumentExtractionResult
from app.reasoning.repository_adapter import load_db_snapshot


def test_automatic_graph_growth_requires_a_source_supported_direction(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", False)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    passage = "The variable speed drive controls the irrigation pump during steady operation."
    unrelated = "The irrigation pump and variable speed drive were listed in the inventory."
    result = DocumentExtractionResult(document_title="Water system test", summary_of_findings="",
        entities=[
            {"name": "variable speed drive", "layer": "Layer 2: Subsystem", "description": "Electrical drive", "evidence_passage": passage},
            {"name": "irrigation pump", "layer": "Layer 3: Component", "description": "Fluid pump", "evidence_passage": passage},
        ], relationships=[
            {"source_entity": "variable speed drive", "target_entity": "irrigation pump", "predicate": "controls",
             "explanation": "A controls B", "evidence_passage": passage},
            {"source_entity": "irrigation pump", "target_entity": "variable speed drive", "predicate": "controls",
             "explanation": "B controls A", "evidence_passage": unrelated},
        ])
    validated = knowledge_validation_agent.validate_extraction(result, f"{passage} {unrelated}")
    with Session(engine, autoflush=False) as db:
        document = DocumentRecord(title="Water system test", url="https://example.org/fixture",
            download_status="DOWNLOADED", source_category="category1_papers", source_name="Test fixture")
        db.add(document)
        db.commit()
        agent = DatabaseIntegrationAgent()
        counts = agent.stage_validated_extraction(db, document, validated, "literature_reported_result", "ollama", "test", "TEST")
        assert counts["automatic_entities"] == 2
        assert counts["automatic_relationships"] == 1
        assert counts["automatically_insufficient"] == 1
        assert db.query(ReviewHistoryModel).count() == 3
        relations = db.query(ExtractedRelationshipModel).all()
        assert {item.review_status for item in relations} == {"APPROVED", "INSUFFICIENT_EVIDENCE"}
        assert db.query(EvidenceRecordModel).filter_by(human_review_status="AUTO_VERIFIED").count() == 3
        snapshot = load_db_snapshot(db, scientific_only=True)
        assert len(snapshot.edges) == 1 and snapshot.edges[0].supporting_passages == [passage]
        agent.stage_validated_extraction(db, document, validated, "literature_reported_result", "ollama", "test", "TEST")
        assert db.query(ReviewHistoryModel).count() == 3
        assert db.query(ExtractedRelationshipModel).count() == 2
    engine.dispose()


def test_automatic_graph_growth_handles_plurals_and_paper_abstracts(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", False)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    passage = (
        "Experimental evaluation shows that bismuth telluride thermoelectric coolers significantly reduce "
        "LED junction temperature in high-power solid-state luminaires."
    )
    # Note: abstract text >= 120 chars on METADATA_ONLY category1_papers
    result = DocumentExtractionResult(
        document_title="Thermoelectric cooling for LEDs",
        summary_of_findings="",
        entities=[
            {"name": "thermoelectric cooler", "layer": "Layer 3: Component", "description": "TEC", "evidence_passage": passage},
            {"name": "LED junction temperature", "layer": "Layer 5: Physical/Chemical Principle", "description": "Tj", "evidence_passage": passage},
        ],
        relationships=[
            {"source_entity": "thermoelectric cooler", "target_entity": "LED junction temperature", "predicate": "influences",
             "explanation": "Reduces junction temperature", "evidence_passage": passage},
        ],
    )
    validated = knowledge_validation_agent.validate_extraction(result, passage)
    with Session(engine, autoflush=False) as db:
        document = DocumentRecord(
            title="Thermoelectric cooling for LEDs",
            url="https://example.org/tec-led",
            download_status="METADATA_ONLY",
            extracted_text_preview=passage,
            source_category="category1_papers",
            source_name="OpenAlex",
        )
        db.add(document)
        db.commit()
        agent = DatabaseIntegrationAgent()
        counts = agent.stage_validated_extraction(db, document, validated, "literature_reported_result", "groq", "openai/gpt-oss-20b", "AI_GROQ_FORGER")
        assert counts["automatic_entities"] == 2
        assert counts["automatic_relationships"] == 1
        assert len(load_db_snapshot(db, scientific_only=True).edges) == 1
    engine.dispose()


def test_automatic_graph_growth_promotes_sic_inverter_abstract_and_properties(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", False)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    passage = (
        "Integrating SiC-MOSFET switches inside an EV traction inverter at an operating voltage 800 V reduces "
        "switching loss and increases inverter efficiency."
    )
    result = DocumentExtractionResult(
        document_title="SiC MOSFET Traction Inverter Study",
        summary_of_findings="",
        entities=[
            {
                "name": "SiC MOSFET",
                "layer": "Layer 3: Component",
                "description": "Silicon carbide power switch",
                "evidence_passage": passage,
                "properties": [
                    {"property_name": "operating voltage", "value": "800", "unit": "V", "evidence_passage": passage},
                ],
            },
            {
                "name": "switching loss",
                "layer": "Layer 5: Physical/Chemical Principle",
                "description": "Power loss during switching transients",
                "evidence_passage": passage,
                "properties": [],
            },
        ],
        relationships=[
            {
                "source_entity": "SiC MOSFET",
                "target_entity": "switching loss",
                "predicate": "influences",
                "explanation": "SiC MOSFET switches reduce switching loss in the traction inverter.",
                "evidence_passage": passage,
            }
        ],
    )
    validated = knowledge_validation_agent.validate_extraction(result, passage)
    with Session(engine, autoflush=False) as db:
        document = DocumentRecord(
            title="SiC MOSFET Traction Inverter Study",
            url="https://example.org/sic-traction",
            download_status="METADATA_ONLY",
            extracted_text_preview=passage,
            source_category="category1_papers",
            source_name="OSTI",
        )
        db.add(document)
        db.commit()
        agent = DatabaseIntegrationAgent()
        counts = agent.stage_validated_extraction(db, document, validated, "literature_reported_result", "groq", "openai/gpt-oss-20b", "AI_GROQ_FORGER")
        assert counts["automatic_entities"] == 2
        assert counts["automatic_relationships"] == 1
        assert counts["automatic_properties"] == 1
        assert len(load_db_snapshot(db, scientific_only=True).edges) == 1
    engine.dispose()


def test_automatic_graph_growth_ftw_ligatures_units_clauses_and_unattached_model(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", False)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    source_text = (
        "In the stormwater retention pond, floating treatment wetland bio\ufb01lm attached to plant roots "
        "substantially enhances nitrate removal at a hydraulic loading rate of 0.45 m/day and a "
        "nitrate removal rate of 1.85 g/m2/day, with wetland coverage of 8.2% over 30\u201340 days. "
        "However, hydraulic residence time is constrained by weir height [12]. "
        "The first-order kinetic model C = C0 * exp(-k * t) describes nitrate concentration decay."
    )
    passage_entities = (
        "floating treatment wetland biofilm attached to plant roots substantially enhances nitrate removal "
        "at a hydraulic loading rate of 0.45 m/day and a nitrate removal rate of 1.85 g/m2/day, with wetland coverage of 8.2% over 30-40 days."
    )
    passage_limit = "However, hydraulic residence time is constrained by weir height."
    passage_model = "The first-order kinetic model C = C0 * exp(-k * t) describes nitrate concentration decay."
    result = DocumentExtractionResult(
        document_title="Floating Treatment Wetland Stormwater Kinetics",
        summary_of_findings="",
        entities=[
            {
                "name": "Floating Treatment Wetland",
                "layer": "Layer 1: Product",
                "description": "Vegetated buoyant mat for stormwater treatment",
                "evidence_passage": passage_entities,
                "properties": [
                    {"property_name": "hydraulic loading rate", "value": "0.45", "unit": "m/day", "evidence_passage": passage_entities},
                    {"property_name": "wetland coverage", "value": "8.2%", "unit": "%", "evidence_passage": passage_entities},
                    {"property_name": "monitoring duration", "value": "30-40", "unit": "days", "evidence_passage": passage_entities},
                ],
            },
            {
                "name": "Biofilm",
                "layer": "Layer 4: Material",
                "description": "Microbial community on wetland roots",
                "evidence_passage": passage_entities,
                "properties": [
                    {"property_name": "nitrate removal rate", "value": "1.85", "unit": "g/m2/day", "evidence_passage": passage_entities},
                ],
            },
            {"name": "Nitrate Removal", "layer": "Layer 5: Physical/Chemical Principle", "description": "Denitrification", "evidence_passage": passage_entities},
            {"name": "Hydraulic Residence Time", "layer": "Layer 5: Physical/Chemical Principle", "description": "HRT", "evidence_passage": passage_limit},
            {"name": "Weir Height", "layer": "Layer 3: Component", "description": "Outlet elevation control", "evidence_passage": passage_limit},
        ],
        relationships=[
            {"source_entity": "Biofilm", "target_entity": "Nitrate Removal", "predicate": "influences",
             "explanation": "Biofilm on plant roots enhances nitrate removal.", "evidence_passage": passage_entities},
            {"source_entity": "Hydraulic Residence Time", "target_entity": "Weir Height", "predicate": "constrained_by",
             "explanation": "Hydraulic residence time is constrained by weir height.", "evidence_passage": passage_limit},
        ],
        mathematical_models=[
            {
                "entity_name": "",
                "model_name": "First-order nitrate decay",
                "equation": "C = C0 * exp(-k * t)",
                "variables": {"C0": "Inlet nitrate", "k": "Rate constant", "t": "HRT"},
                "units": {"C0": "mg/L", "k": "1/day", "t": "days"},
                "evidence_passage": passage_model,
            }
        ],
    )
    validated = knowledge_validation_agent.validate_extraction(result, source_text)
    with Session(engine, autoflush=False) as db:
        doc = DocumentRecord(
            title="Floating Treatment Wetland Stormwater Kinetics",
            url="https://example.org/ftw-kinetics",
            download_status="DOWNLOADED",
            extracted_text_preview=source_text,
            source_category="category1_papers",
            source_name="ScienceDirect",
        )
        db.add(doc)
        db.commit()
        agent = DatabaseIntegrationAgent()
        counts = agent.stage_validated_extraction(
            db, doc, validated, "literature_reported_result", "groq", "openai/gpt-oss-120b", "AI_GROQ_FORGER"
        )
        assert counts["automatic_entities"] == 5
        assert counts["automatic_relationships"] == 2
        assert counts["automatic_properties"] == 4
        assert counts["automatic_models"] == 1
        snap = load_db_snapshot(db, scientific_only=True)
        assert len(snap.edges) == 2
    engine.dispose()


def test_relationship_passage_supports_root_zone_model_dev_and_root_surface_area():
    from app.validation.automatic_knowledge import relationship_passage_supports

    assert relationship_passage_supports(
        "contains",
        "Floating Treatment Wetland (FTW)",
        "Root Zone",
        "Its treatment efficiency predominantly depends on the fraction of inflow passing through the FTW root zone.",
    )
    assert relationship_passage_supports(
        "is_modelled_by",
        "Floating Treatment Wetland (FTW)",
        "i-FTW Model",
        "An assessment model, i-FTW model, was developed, and its parameters fitted based on data from 14 published FTW studies.",
    )
    assert relationship_passage_supports(
        "influences",
        "Plant Roots",
        "Root surface area",
        "The extensive root systems provide large surface areas for microbial communities that facilitate nitrification.",
    )
    assert not relationship_passage_supports(
        "influences",
        "Heat Sink",
        "Root surface area",
        "The aluminum fin provides large surface areas for natural convection.",
    )
