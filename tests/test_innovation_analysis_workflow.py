from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes import router
from app.core.config import settings
from app.database.session import get_db
from app.models.database import Base, DocumentRecord, EvidenceRecordModel, ExtractedEntityModel, ExtractedPropertyModel, ExtractedRelationshipModel, MathematicalModelModel, utcnow


@pytest.fixture
def workspace(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "APP_ENV", "development")
    app = FastAPI()
    app.include_router(router)

    def db_session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = db_session
    with TestClient(app) as client, Session(engine) as db:
        yield client, db
    engine.dispose()


def add_entity(db, entity_id, name, layer, **extra):
    status = extra.pop("review_status", "APPROVED")
    db.add(ExtractedEntityModel(id=entity_id, name=name, normalized_name=name, layer=layer, review_status=status, **extra))


def test_owner_approval_and_access_pages_stay_out_of_evidence_graph(workspace):
    client, db = workspace
    add_entity(db, "pump", "Centrifugal pump", "Layer 1: Product")
    add_entity(db, "drive", "Speed controller", "Layer 3: Component", review_status="APPROVED_BY_OWNER")
    add_entity(db, "bot", "Bot detection service", "Layer 1: Product")
    db.add(ExtractedRelationshipModel(id="owner-edge", source_entity_id="drive", target_entity_id="pump",
        predicate="controls", explanation="Controls pump operation", review_status="APPROVED_BY_OWNER"))
    db.commit()

    coverage = client.get("/graph/coverage?include_inventory=true").json()
    assert coverage["knowledge_graph"] == {"total_nodes": 1, "total_edges": 0}
    assert coverage["inventory"]["relationships"] == 1
    assert coverage["review"]["owner_approved"] == 2
    stored = client.get("/graph/subgraph?inventory=true&center=Speed%20controller").json()
    assert stored["mode"] == "stored" and stored["edges"][0]["id"] == "owner-edge"
    assert client.get("/graph/subgraph?reviewed_evidence_only=true").json()["stats"] == coverage["knowledge_graph"]
    assert client.post("/innovation/analyze", json={"description": "Bot detection service"}).json()["matches"] == []


def test_analysis_matches_aliases_and_requires_reviewed_causal_evidence(workspace):
    client, db = workspace
    add_entity(db, "control", "Variable-speed controller", "Layer 3: Component", aliases_json='["VSC"]')
    add_entity(db, "flow", "Fluid circulation", "Layer 2: Subsystem")
    add_entity(db, "housing", "Housing", "Layer 3: Component")
    add_entity(db, "proposal", "Untested controller", "Layer 3: Component", review_status="PENDING")
    db.add_all([
        ExtractedRelationshipModel(id="causal", source_entity_id="flow", target_entity_id="control",
            predicate="depends_on", explanation="The controller sets circulation speed.", review_status="APPROVED"),
        ExtractedRelationshipModel(id="structural", source_entity_id="flow", target_entity_id="housing",
            predicate="contains", explanation="The enclosure contains the assembly.", review_status="APPROVED"),
        EvidenceRecordModel(id="source", relationship_id="causal", source_title="Verification fixture",
            original_url="https://example.org/fixture", supporting_passage="Fluid circulation rate depends on the variable-speed controller speed.",
            validation_status="VERIFIED_PASSAGE", human_review_status="PENDING"),
    ])
    db.commit()

    result = client.post("/innovation/analyze", json={"description": "Increase VSC set point"}).json()
    assert result["selected_entity_id"] == "control"
    assert result["analysis"]["paths"] == []
    assert result["research_query"]
    assert client.get("/graph/coverage").json() == {"knowledge_graph": {"total_nodes": 3, "total_edges": 0}}
    assert client.post("/innovation/analyze", json={"description": "Untested controller"}).json()["matches"] == []
    assert client.post("/reviews/RELATIONSHIP/causal/action", params={"action": "APPROVE"}).status_code == 410
    assert client.post("/reviews/RELATIONSHIP/causal/action", params={"action": "APPROVE", "evidence_id": "source"}).status_code == 410
    from app.models.database import EvidenceRecordModel as _EvidenceRecordModel
    ev_row = db.get(_EvidenceRecordModel, "source")
    ev_row.human_review_status = "AUTO_VERIFIED"
    db.commit()

    response = client.post("/innovation/analyze", json={"description": "Increase VSC set point"})
    assert response.status_code == 200
    result = response.json()
    assert result["research_query"] is None
    assert [p["entity_ids"] for p in result["analysis"]["paths"]] == [["control", "flow"]]
    assert result["analysis"]["paths"][0]["steps"][0]["evidence_ids"] == ["source"]
    assert client.get("/graph/coverage").json()["knowledge_graph"]["total_edges"] == 1
    result = client.post("/innovation/analyze", json={"description": "Fluid circulation", "direction": "backward"}).json()
    assert [p["entity_ids"] for p in result["analysis"]["paths"]] == [["flow", "control"]]


def test_ambiguous_names_and_development_status(workspace, monkeypatch):
    client, db = workspace
    add_entity(db, "process", "Compressor", "Layer 2: Subsystem")
    add_entity(db, "part", "Compressor", "Layer 3: Component")
    db.commit()
    result = client.post("/innovation/analyze", json={"description": "Compressor"}).json()
    assert len(result["matches"]) == 2
    assert result["selected_entity_id"] is None
    assert result["analysis"] is None
    assert result["research_query"] == "Compressor"
    assert "research_job" not in result
    submissions = []
    monkeypatch.setattr("app.api.routes.job_queue.submit_job", lambda **kw: submissions.append(kw) or "ambiguity-research")
    requested = client.post("/innovation/analyze", json={
        "description": "Compressor", "research_if_missing": True,
    }).json()
    assert requested["research_job"]["job_id"] == "ambiguity-research"
    assert [job["query"] for job in submissions] == ["Compressor"]
    assert client.post("/innovation/analyze", json={"description": "   "}).status_code == 422

    status = client.get("/development/status").json()
    assert any(check["area"] == "Database" and check["status"] == "warning" for check in status["checks"])
    assert any(check["area"] == "Knowledge graph" and check["status"] == "warning" for check in status["checks"])
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.get("/development/status").status_code == 404


def test_one_analyze_returns_paths_and_solves_a_reviewed_linked_model(workspace, monkeypatch):
    client, db = workspace
    add_entity(db, "drive", "Drive motor", "Layer 3: Component")
    add_entity(db, "pump", "Centrifugal pump", "Layer 1: Product")
    db.add_all([
        ExtractedRelationshipModel(id="drive-edge", source_entity_id="drive", target_entity_id="pump",
            predicate="drives", explanation="The drive motor drives the centrifugal pump.", review_status="APPROVED"),
        EvidenceRecordModel(relationship_id="drive-edge", source_title="Test source", original_url="https://example.org/source",
            supporting_passage="The drive motor drives the centrifugal pump.", validation_status="VERIFIED_PASSAGE",
            human_review_status="AUTO_VERIFIED"),
        MathematicalModelModel(id="speed", entity_id="pump", model_name="Pump speed test model", equation="y = 2*x",
            variables_json='{"x":"Drive speed","y":"Pump speed"}', units_json='{"x":"rpm","y":"rpm"}', review_status="APPROVED"),
        EvidenceRecordModel(model_id="speed", source_title="Test source", original_url="https://example.org/source",
            supporting_passage="For this configured drive the pump speed is y = 2*x, with both speeds in rpm.",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED"),
    ])
    db.commit()
    result = client.post("/innovation/analyze", json={
        "description": "Drive motor x from 100 rpm to 150 rpm, target y >= 300 rpm", "direction": "both",
    }).json()
    assert result["analyses"]["forward"]["paths"][0]["entity_ids"] == ["drive", "pump"]
    assert result["analyses"]["backward"]["paths"] == []
    assert result["related_products"][0]["entity_id"] == "pump"
    assert result["quantitative"]["comparison"]["baseline_output"] == {"value": 200.0, "unit": "rpm"}
    assert result["quantitative"]["comparison"]["absolute_delta"] == {"value": 100.0, "unit": "rpm"}
    assert result["quantitative"]["requirement"]["required_value"] == {"value": 150.0, "unit": "rpm"}
    assert result["research_query"] is None

    submissions = []
    monkeypatch.setattr("app.api.routes.job_queue.submit_job", lambda **kwargs: submissions.append(kwargs) or "gap-job")
    query = {"description": "What limits the drive motor design?", "direction": "both", "research_if_missing": True}
    result = client.post("/innovation/analyze", json=query).json()
    assert result["summary"]["downstream_count"] == 1
    assert result["summary"]["models_count"] == 1
    assert result["summary"]["upstream_count"] == 0
    assert result["research_job"]["job_id"] == "gap-job"
    assert submissions[0]["query"].startswith("Drive motor design constraints and operating limits.")
    assert "research_job" not in client.post("/innovation/analyze", json={**query, "research_if_missing": False}).json()

    from app.agents.db_integrator import database_integration_agent
    from app.agents.knowledge_validator import knowledge_validation_agent
    from app.models.schemas import DocumentExtractionResult
    passage = "The drive motor design is constrained by coolant pressures during operation."
    doc = DocumentRecord(title="Operating limits", url="https://example.org/limits",
                         source_name="Engineering source", source_category="category1_papers", download_status="DOWNLOADED")
    db.add(doc)
    db.flush()
    candidate = DocumentExtractionResult(
        document_title=doc.title, summary_of_findings=passage,
        entities=[
            {"name": "Drive motor", "layer": "Layer 3: Component", "description": "Drives the pump.", "evidence_passage": passage},
            {"name": "Coolant pressures", "layer": "Layer 5: Physical/Chemical Principle", "description": "Design constraint.", "evidence_passage": passage},
        ],
        relationships=[{"source_entity": "Drive motor", "target_entity": "Coolant pressures", "predicate": "constrained_by",
                        "explanation": passage, "evidence_passage": passage}],
    )
    counts = database_integration_agent.stage_validated_extraction(
        db, doc, knowledge_validation_agent.validate_extraction(candidate, passage),
        "literature_reported_result", "test", "test", "test",
    )
    assert counts["automatic_relationships"] == 1
    result = client.post("/innovation/analyze", json=query).json()
    assert result["analyses"]["backward"]["paths"][0]["entity_names"] == ["Drive motor", "Coolant pressures"]
    assert result["research_query"] is None
    assert len(submissions) == 1


def test_unknown_innovation_can_queue_one_owned_research_job(workspace, monkeypatch):
    client, _ = workspace
    submissions = []

    def submit(**kwargs):
        submissions.append(kwargs)
        return "job-1"

    monkeypatch.setattr("app.api.routes.job_queue.submit_job", submit)
    payload = {"description": "Variable pressure textile loom", "direction": "both"}
    assert "research_job" not in client.post("/innovation/analyze", json=payload).json()
    payload["research_if_missing"] = True
    result = client.post("/innovation/analyze", json=payload).json()
    assert result["research_job"]["job_id"] == "job-1"
    assert len(submissions) == 1
    assert submissions[0]["input_refs"]["requested_by"] == "local_operator"


def test_source_release_requires_persisted_evidence_for_each_claim(workspace, monkeypatch):
    client, db = workspace
    doc = DocumentRecord(id="source-doc", title="Source review fixture", source_name="Fixture",
        source_category="category1_papers", download_status="DOWNLOADED", processing_status="PROCESSED",
        extraction_status="EXTRACTED", checksum="fixture-checksum", temp_uploaded_at=utcnow(),
        temp_storage_bucket="private", temp_storage_key="research/source-doc/checksum.txt")
    db.add(doc)
    add_entity(db, "one", "Controller", "Layer 3: Component", document_id=doc.id)
    add_entity(db, "two", "Actuator", "Layer 3: Component", document_id=doc.id)
    db.add(EvidenceRecordModel(document_id=doc.id, entity_id="one", source_title=doc.title,
        supporting_passage="The controller sets the input voltage."))
    db.commit()
    result = client.post("/documents/source-doc/release-source")
    assert result.status_code == 409
    assert "1 of 2 entities" in result.json()["detail"]
    db.refresh(doc)
    assert not doc.source_review_released

    db.add(EvidenceRecordModel(document_id=doc.id, entity_id="two", source_title=doc.title,
        supporting_passage="The actuator moves the adjustable linkage."))
    db.commit()
    monkeypatch.setattr("app.storage.cleanup_manager.temp_storage.delete_temp_document",
        lambda bucket, key: {"deleted": True, "verified_absent": True})
    result = client.post("/documents/source-doc/release-source")
    assert result.status_code == 200
    assert result.json()["cleanup_result"]["status"] == "COMPLETED"
    db.refresh(doc)
    assert doc.temp_deleted_at is not None


def test_single_partial_match_and_subgraph_summary(workspace):
    client, db = workspace
    add_entity(db, "sic", "Silicon Carbide (SiC)", "Layer 4: Material")
    add_entity(db, "mosfet", "SiC MOSFET", "Layer 3: Component")
    add_entity(db, "loss", "Switching Loss", "Layer 5: Physical/Chemical Principle")
    add_entity(db, "inv", "EV Traction Inverter", "Layer 1: Product")
    db.add_all([
        ExtractedRelationshipModel(
            id="r1", source_entity_id="inv", target_entity_id="mosfet",
            predicate="contains", explanation="The EV traction inverter contains the SiC MOSFET.",
            review_status="APPROVED",
        ),
        EvidenceRecordModel(
            relationship_id="r1", source_title="SiC paper", original_url="https://example.org/sic",
            supporting_passage="The EV traction inverter contains the SiC MOSFET.",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r2", source_entity_id="mosfet", target_entity_id="sic",
            predicate="made_of", explanation="SiC MOSFET is fabricated from Silicon Carbide (SiC).",
            review_status="APPROVED",
        ),
        EvidenceRecordModel(
            relationship_id="r2", source_title="SiC paper", original_url="https://example.org/sic",
            supporting_passage="SiC MOSFET is fabricated from Silicon Carbide (SiC).",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r3", source_entity_id="mosfet", target_entity_id="loss",
            predicate="influences", explanation="SiC MOSFET reduces switching loss in traction inverters.",
            review_status="APPROVED",
        ),
        EvidenceRecordModel(
            relationship_id="r3", source_title="SiC paper", original_url="https://example.org/sic",
            supporting_passage="SiC MOSFET reduces switching loss in traction inverters.",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r4", source_entity_id="loss", target_entity_id="inv",
            predicate="influences", explanation="Lower switching loss increases EV traction inverter efficiency.",
            review_status="APPROVED",
        ),
        EvidenceRecordModel(
            relationship_id="r4", source_title="SiC paper", original_url="https://example.org/sic",
            supporting_passage="Lower switching loss increases EV traction inverter efficiency.",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
    ])
    db.commit()

    res = client.post("/innovation/analyze", json={
        "description": "Silicon carbide MOSFET switching loss in electric vehicle traction inverters",
        "direction": "both",
    }).json()
    assert res["selected_entity_id"] in {"sic", "mosfet", "inv", "loss"}
    assert res["summary"] is not None
    assert len(res["subgraph"]["nodes"]) >= 3
    assert len(res["subgraph"]["edges"]) >= 2


def test_analysis_merges_equivalent_aliases_structural_architecture_reference_equations_and_scope(workspace):
    client, db = workspace
    add_entity(db, "ftw_abbr", "Floating Treatment Wetland (FTW)", "Layer 1: Product")
    add_entity(db, "ftw_plain", "Floating Treatment Wetland", "Layer 1: Product")
    add_entity(db, "root_area", "Root Surface Area", "Layer 5: Physical/Chemical Principle")
    add_entity(db, "hrt", "Hydraulic Residence Time", "Layer 5: Physical/Chemical Principle")
    add_entity(db, "weir", "Weir Height", "Layer 3: Component")
    add_entity(db, "biofilm", "Biofilm", "Layer 4: Material")
    add_entity(db, "nitrate", "Removal of NO 3 -N", "Layer 5: Physical/Chemical Principle")
    pond_passage = "Floating treatment wetlands removed 64% nitrate in stormwater retention ponds."
    root_passage = "Greater root surface area increases nitrate removal via attached biofilm uptake."
    limit_passage = "Hydraulic residence time in the stormwater retention pond is constrained by weir height."
    arch_passage = "The floating treatment wetland contains dense biofilm along submerged plant roots."
    prop_passage = "Biofilm achieved a nitrate removal rate of 1.8 g/m2/day in stormwater retention ponds."
    model_passage = "First-order nitrate removal follows C = C0 * exp(-k * t) across the wetland."
    db.add_all([
        ExtractedRelationshipModel(
            id="r_ftw", source_entity_id="ftw_abbr", target_entity_id="nitrate",
            predicate="influences", explanation=pond_passage, review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_ftw", relationship_id="r_ftw", source_title="Pond FTW Study",
            original_url="https://example.org/pond", supporting_passage=pond_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r_root", source_entity_id="root_area", target_entity_id="nitrate",
            predicate="influences", explanation=root_passage, review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_root", relationship_id="r_root", source_title="Root Area Paper",
            original_url="https://example.org/roots", supporting_passage=root_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r_limit", source_entity_id="hrt", target_entity_id="weir",
            predicate="constrained_by", explanation=limit_passage, review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_limit", relationship_id="r_limit", source_title="Hydraulics Note",
            original_url="https://example.org/hrt", supporting_passage=limit_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedRelationshipModel(
            id="r_arch", source_entity_id="ftw_plain", target_entity_id="biofilm",
            predicate="contains", explanation=arch_passage, review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_arch", relationship_id="r_arch", source_title="Pond FTW Study",
            original_url="https://example.org/pond", supporting_passage=arch_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedPropertyModel(
            id="p_bio", entity_id="biofilm", property_name="nitrate removal rate",
            value="1.8", unit="g/m2/day", review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_p_bio", property_id="p_bio", source_title="Pond FTW Study",
            original_url="https://example.org/pond", supporting_passage=prop_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        ExtractedPropertyModel(
            id="p_bio_dup", entity_id="ftw_plain", property_name="Rate",
            value="1.8", unit="g/m²/day", review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_p_bio_dup", property_id="p_bio_dup", source_title="Pond FTW Study",
            original_url="https://example.org/pond", supporting_passage=prop_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        EvidenceRecordModel(
            id="ev_root_ent", entity_id="weir", source_title="Hydraulics Note",
            original_url="https://example.org/hrt", supporting_passage="Weir height restricts pond drawdown.",
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
        MathematicalModelModel(
            id="m_ref", entity_id="ftw_plain", model_name="First-order nitrate decay",
            equation="C = C0 * exp(-k * t)", variables_json='{"C0":"Inlet","k":"Decay"}',
            units_json='{"C0":"mg/L","k":"1/day"}', review_status="APPROVED",
        ),
        EvidenceRecordModel(
            id="ev_m_ref", model_id="m_ref", source_title="Pond FTW Study",
            original_url="https://example.org/pond", supporting_passage=model_passage,
            validation_status="VERIFIED_PASSAGE", human_review_status="AUTO_VERIFIED",
        ),
    ])
    db.commit()

    res = client.post("/innovation/analyze", json={
        "description": (
            "Install a floating treatment wetland in a stormwater retention pond. "
            "How do root surface area and hydraulic residence time affect nitrate removal, and what limits the design?"
        ),
        "direction": "both",
    }).json()
    assert res["summary"]["downstream_count"] >= 2
    assert res["summary"]["upstream_count"] >= 1
    assert len(res["architecture_links"]) == 1
    assert res["architecture_links"][0]["target_entity_name"] == "Biofilm"
    assert len(res["reported_values"]) == 1
    assert res["reported_values"][0]["value"] == "1.8"
    assert res["reported_values"][0]["name"] == "nitrate removal rate"
    assert len(res["topic_findings"]) >= 1
    assert any(f["entity_name"] == "Weir Height" for f in res["topic_findings"])
    assert len(res["reference_models"]) == 1
    assert res["reference_models"][0]["equation"] == "C = C0 * exp(-k * t)"
    assert res["application_supported"] is True
    assert not any("does not establish an impact" in g["message"] for g in res["gaps"])
    assert not any("No applicable equation" in g["message"] for g in res["gaps"])
    assert res["research_query"] is None

def test_saved_research_loads_without_starting_job(workspace, monkeypatch):
    from app.models.database import ProcessingJobModel
    client, db = workspace
    topic = "Variable pressure textile loom"
    db.add(ProcessingJobModel(id="saved-loom", job_type="DISCOVERY_AND_EXTRACTION",
        query="Textile loom design constraints and operating limits. " + topic,
        status="COMPLETED", input_refs_json='{"requested_by":"local_operator"}'))
    db.commit()

    def unexpected(**kwargs):
        pytest.fail("Read-only Analyze must not start research")

    monkeypatch.setattr("app.api.routes.job_queue.submit_job", unexpected)
    result = client.post("/innovation/analyze", json={
        "description": topic, "direction": "both", "include_research_details": True,
    }).json()
    assert result["research_query"]
    assert result["research_details"]["job"]["id"] == "saved-loom"
    assert "research_job" not in result
