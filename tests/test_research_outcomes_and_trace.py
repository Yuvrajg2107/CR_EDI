"""Focused tests for per-document outcomes, idempotent retry, job-to-review trace, and diagnostics."""

import json
import uuid
from pathlib import Path
from unittest.mock import PropertyMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.schemas import AIErrorCategory, AIResponse, AITaskType
from app.core.development_status import development_status
from app.database.session import Base, get_db
from app.jobs.queue import PersistentJobQueue
from app.jobs.workers import _extract_validate_stage, _research_source_matches
from app.main import app
from app.models.database import (
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    ProcessingJobModel,
)
from app.reasoning.repository_adapter import load_db_snapshot


def test_research_filter_uses_subject_terms_beyond_a_shared_technique():
    query = "real-time control stormwater detention basin peak flow"
    assert _research_source_matches(query, "Stormwater basin performance under real-time control retrofits", "")
    assert _research_source_matches(query, "Real-Time Control for Stormwater Networks", "Controls peak flow in detention infrastructure.")
    assert not _research_source_matches(query, "Real-Time Service Subscription and Adaptive Offloading Control in Vehicular Edge Computing", "")
    assert not _research_source_matches(query, "Real time state monitoring and fault diagnosis system for motor based on LabVIEW", "")
    assert _research_source_matches("real-time control", "Techniques for real-time control", "")


def _make_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


class _FakeGateway:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def generate_structured(self, request):
        self.calls += 1
        return self.responses.pop(0)


def _ok_response(entities, relationships, model="qwen2.5:1.5b"):
    return AIResponse(
        provider="ollama",
        workload="FORGER",
        quota_scope="local_ollama",
        model=model,
        agent_role="knowledge_extraction_agent",
        request_id=str(uuid.uuid4()),
        task_type=AITaskType.EXTRACTION,
        text="{}",
        parsed_json={
            "entities": entities,
            "relationships": relationships,
            "mathematical_models": [],
        },
        status="OK",
    )


def _invalid_response(model="qwen2.5:1.5b"):
    return AIResponse(
        provider="ollama",
        workload="FORGER",
        quota_scope="local_ollama",
        model=model,
        agent_role="knowledge_extraction_agent",
        request_id=str(uuid.uuid4()),
        task_type=AITaskType.EXTRACTION,
        text="{bad json",
        parsed_json=None,
        status="ERROR",
        error_category=AIErrorCategory.INVALID_RESPONSE,
        error_message="Ollama returned non-JSON for structured request.",
    )


def test_per_document_outcomes_partial_and_idempotent_retry(tmp_path):
    SessionLocal = _make_session()
    db = SessionLocal()
    try:
        full_file = tmp_path / "doc1.txt"
        passage1 = "Sapphire substrate thermal mismatch induces threading dislocations in GaN epilayers."
        full_file.write_text(passage1, encoding="utf-8")

        doc1 = DocumentRecord(
            id=str(uuid.uuid4()),
            title="GaN on Sapphire Dislocations",
            source_category="category1_papers",
            source_name="OpenAlex",
            download_status="DOWNLOADED",
            file_path=str(full_file),
            full_text_path=str(full_file),
            temp_storage_key="research/doc1/abc.pdf",
            extracted_text_preview=passage1,
        )
        doc2 = DocumentRecord(
            id=str(uuid.uuid4()),
            title="Empty Metadata Doc",
            source_category="category1_papers",
            source_name="Crossref",
            download_status="METADATA_ONLY",
            extracted_text_preview="No claims here.",
        )
        doc3 = DocumentRecord(
            id=str(uuid.uuid4()),
            title="Malformed Output Doc",
            source_category="category2_patents",
            source_name="Google Patents Public",
            download_status="METADATA_ONLY",
            extracted_text_preview="Silicon carbide substrate reduces thermal resistance in blue LEDs.",
        )
        db.add_all([doc1, doc2, doc3])

        job = ProcessingJobModel(
            id=str(uuid.uuid4()),
            job_type="DISCOVERY_AND_EXTRACTION",
            query="sapphire substrate blue LED",
            status="RUNNING",
            total_items=3,
        )
        db.add(job)
        db.commit()

        checkpoint = {
            "collected_doc_ids": [doc1.id, doc2.id, doc3.id],
            "extracted_doc_ids": [],
            "temp_upload_summary": {"uploaded": 0, "already_uploaded": 1, "failed": 0, "not_applicable": 2},
            "stage_states": {"discovery": "COMPLETED", "collection": "COMPLETED", "temp_storage_upload": "COMPLETED"},
        }

        gw = _FakeGateway([
            # doc1: grounded causal claim
            _ok_response(
                entities=[
                    {"name": "Sapphire Substrate", "layer": "Layer 4: Material", "description": "Substrate", "confidence": 0.9, "evidence_passage": passage1, "properties": []},
                    {"name": "Threading Dislocations", "layer": "Layer 5: Physical/Chemical Principle", "description": "Defects", "confidence": 0.9, "evidence_passage": passage1, "properties": []},
                ],
                relationships=[
                    {"source_entity": "Sapphire Substrate", "predicate": "drives", "target_entity": "Threading Dislocations", "explanation": "Thermal mismatch", "confidence": 0.9, "evidence_passage": passage1},
                ],
            ),
            # doc2: empty claims
            _ok_response(entities=[], relationships=[]),
            # doc3: malformed output on initial + bounded retry
            _invalid_response(),
            _invalid_response(),
        ])

        def noop_progress(pct, msg="", stage=None, checkpoint=None):
            if checkpoint is not None:
                job.checkpoint_json = json.dumps(checkpoint)

        with patch("app.agents.knowledge_extractor.settings.OLLAMA_PRIMARY_MODEL", "qwen3:4b"), \
             patch("app.jobs.workers.settings.BACKGROUND_AGENT_PROVIDER", "ollama"), \
             patch("app.jobs.workers.settings.OLLAMA_PRIMARY_MODEL", "qwen3:4b"):
            _extract_validate_stage(job.id, job, db, noop_progress, [doc1.id, doc2.id, doc3.id], checkpoint, gateway=gw)

        assert checkpoint["stage_states"]["extraction"] == "PARTIAL"
        assert checkpoint["outcome_status"] == "COMPLETED_WITH_ISSUES"
        assert checkpoint["failed_extraction_document_ids"] == [doc3.id]
        assert checkpoint["outcome_summary"]["full_text"] == 1
        assert checkpoint["outcome_summary"]["metadata_only"] == 2
        assert checkpoint["outcome_summary"]["storage_already_uploaded"] == 1
        assert checkpoint["outcome_summary"]["no_usable_claims"] == 1
        assert checkpoint["document_outcomes"][doc1.id]["candidates_committed"] == 3
        assert checkpoint["document_outcomes"][doc2.id]["no_usable_claims"] is True
        assert checkpoint["document_outcomes"][doc3.id]["extraction_status"] == "FAILED"

        # Mark job COMPLETED as queue wrapper does, then verify retry_job(failed_only=True)
        job.status = "COMPLETED"
        job.checkpoint_json = json.dumps(checkpoint)
        db.commit()

        serialized = PersistentJobQueue._serialize_job(job)
        assert serialized["outcome_status"] == "COMPLETED_WITH_ISSUES"
        assert serialized["display_status"] == "Completed with issues"

        q = PersistentJobQueue(session_factory=SessionLocal)
        assert q.retry_job(job.id, failed_only=True) is True
        db.refresh(job)
        assert job.status == "PENDING"
        reloaded_ck = json.loads(job.checkpoint_json)
        assert reloaded_ck["retry_failed_only"] is True

        # Retry extraction with doc3 now returning 1 unresolved relationship (and doc1/doc2 skipped without duplication)
        gw_retry = _FakeGateway([
            _ok_response(
                entities=[
                    {"name": "Silicon Carbide Substrate", "layer": "Layer 4: Material", "description": "SiC", "confidence": 0.9, "evidence_passage": doc3.extracted_text_preview, "properties": []},
                    {"name": "Thermal Resistance", "layer": "Layer 5: Physical/Chemical Principle", "description": "Rth", "confidence": 0.9, "evidence_passage": doc3.extracted_text_preview, "properties": []},
                ],
                relationships=[
                    {"source_entity": "Silicon Carbide Substrate", "predicate": "influences", "target_entity": "Missing Endpoint", "explanation": "Unresolved", "confidence": 0.9, "evidence_passage": doc3.extracted_text_preview},
                ],
            )
        ])
        with patch("app.agents.knowledge_extractor.settings.OLLAMA_PRIMARY_MODEL", "qwen3:4b"), \
             patch("app.jobs.workers.settings.BACKGROUND_AGENT_PROVIDER", "ollama"), \
             patch("app.jobs.workers.settings.OLLAMA_PRIMARY_MODEL", "qwen3:4b"):
            _extract_validate_stage(job.id, job, db, noop_progress, [doc1.id, doc2.id, doc3.id], reloaded_ck, gateway=gw_retry)

        assert gw_retry.calls == 1  # Only doc3 was retried
        assert reloaded_ck["outcome_status"] == "COMPLETED"
        assert reloaded_ck["failed_extraction_document_ids"] == []
        assert reloaded_ck["outcome_summary"]["unresolved_relationship_endpoints"] == 1
        # Ensure doc1's relationship wasn't duplicated
        assert db.query(ExtractedRelationshipModel).filter_by(document_id=doc1.id).count() == 1
    finally:
        db.close()


def test_operator_trace_and_staging_review_workflow():
    SessionLocal = _make_session()
    db = SessionLocal()

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    try:
        doc = DocumentRecord(
            id=str(uuid.uuid4()),
            title="SiC Substrate Thermal Study",
            source_category="category1_papers",
            source_name="OpenAlex",
            url="https://example.org/sic-led",
            download_status="METADATA_ONLY",
            extraction_status="EXTRACTED",
            extracted_text_preview="SiC substrate increases thermal conductivity in blue LEDs.",
        )
        e1 = ExtractedEntityModel(
            id=str(uuid.uuid4()), document_id=doc.id, layer="Layer 4: Material", name="SiC Substrate",
            normalized_name="Sic Substrate", description="SiC", confidence=0.9, review_status="PENDING",
        )
        e2 = ExtractedEntityModel(
            id=str(uuid.uuid4()), document_id=doc.id, layer="Layer 5: Physical/Chemical Principle", name="Thermal Conductivity",
            normalized_name="Thermal Conductivity", description="k", confidence=0.9, review_status="PENDING",
        )
        rel_causal = ExtractedRelationshipModel(
            id=str(uuid.uuid4()), document_id=doc.id, source_entity_id=e1.id, target_entity_id=e2.id,
            predicate="influences", explanation="Higher k", relationship_type="CAUSAL", confidence=0.9, review_status="PENDING",
        )
        rel_model = ExtractedRelationshipModel(
            id=str(uuid.uuid4()), document_id=doc.id, source_entity_id=e1.id, target_entity_id=e2.id,
            predicate="is_modelled_by", explanation="Fourier model", relationship_type="EMPIRICAL", confidence=0.9, review_status="PENDING",
        )
        ev_e1 = EvidenceRecordModel(
            id=str(uuid.uuid4()), entity_id=e1.id, document_id=doc.id, source_title=doc.title,
            supporting_passage=doc.extracted_text_preview, validation_status="VERIFIED_PASSAGE",
            human_review_status="PENDING", is_heuristic_generated=False,
        )
        ev_e2 = EvidenceRecordModel(
            id=str(uuid.uuid4()), entity_id=e2.id, document_id=doc.id, source_title=doc.title,
            supporting_passage=doc.extracted_text_preview, validation_status="VERIFIED_PASSAGE",
            human_review_status="PENDING", is_heuristic_generated=False,
        )
        ev_causal = EvidenceRecordModel(
            id=str(uuid.uuid4()), relationship_id=rel_causal.id, document_id=doc.id, source_title=doc.title,
            supporting_passage=doc.extracted_text_preview, validation_status="VERIFIED_PASSAGE",
            human_review_status="PENDING", is_heuristic_generated=False,
        )
        ev_model = EvidenceRecordModel(
            id=str(uuid.uuid4()), relationship_id=rel_model.id, document_id=doc.id, source_title=doc.title,
            supporting_passage=doc.extracted_text_preview, validation_status="VERIFIED_PASSAGE",
            human_review_status="PENDING", is_heuristic_generated=False,
        )
        job = ProcessingJobModel(
            id=str(uuid.uuid4()), job_type="DISCOVERY_AND_EXTRACTION", query="SiC LED",
            status="COMPLETED", progress_pct=100, total_items=1, processed_items=1,
            checkpoint_json=json.dumps({
                "collected_doc_ids": [doc.id],
                "extracted_doc_ids": [doc.id],
                "stage_states": {"extraction": "COMPLETED"},
                "outcome_status": "COMPLETED",
            }),
        )
        db.add_all([doc, e1, e2, rel_causal, rel_model, ev_e1, ev_e2, ev_causal, ev_model, job])
        db.commit()

        client = TestClient(app)
        # Before approval, reviewed graph and /graph/coverage must report 0 edges
        assert len(load_db_snapshot(db, scientific_only=True).edges) == 0
        cov_before = client.get("/api/v1/graph/coverage")
        assert cov_before.status_code == 200
        assert cov_before.json()["knowledge_graph"] == {"total_nodes": 0, "total_edges": 0}

        # Operator trace endpoint returns job -> doc -> entities & relationships -> passages -> eligibility
        trace = client.get(f"/api/v1/jobs/{job.id}/candidates")
        assert trace.status_code == 200
        body = trace.json()
        assert len(body["documents"]) == 1
        assert len(body["entities"]) == 2
        assert len(body["relationships"]) == 2
        by_pred = {r["predicate"]: r for r in body["relationships"]}
        assert by_pred["influences"]["graph_eligible"] is False
        assert by_pred["influences"]["predicate_semantics"]["forward_allowed"] is True
        assert by_pred["is_modelled_by"]["predicate_semantics"]["category"] == "model_binding"
        assert by_pred["is_modelled_by"]["predicate_semantics"]["forward_allowed"] is False

        # Pending reviews filterable by job_id and approvable_only
        pending = client.get(f"/api/v1/reviews/pending?job_id={job.id}&approvable_only=true")
        assert pending.status_code == 200
        assert len(pending.json()["pending_relationships"]) == 2
        rel_pending = next(r for r in pending.json()["pending_relationships"] if r["id"] == rel_causal.id)
        assert rel_pending["source_approvable_evidence_id"] == ev_e1.id
        assert rel_pending["target_approvable_evidence_id"] == ev_e2.id

        # Manual review endpoints are retired (410); automatic rule-based evaluation promotes directly grounded candidates
        assert client.post(
            f"/api/v1/reviews/RELATIONSHIP/{rel_causal.id}/action?action=APPROVE&evidence_id={ev_causal.id}&approve_verified_endpoints=true"
        ).status_code == 410
        from app.validation.automatic_knowledge import evaluate_document_candidates
        evaluate_document_candidates(db, doc, doc.extracted_text_preview, close_candidates=True)
        db.commit()

        # Now reviewed graph & /graph/coverage have 2 nodes and 1 edge, yielding the directional forward path!
        rg = load_db_snapshot(db, scientific_only=True)
        assert len(rg.edges) == 1
        cov_after = client.get("/api/v1/graph/coverage")
        assert cov_after.status_code == 200
        assert cov_after.json()["knowledge_graph"] == {"total_nodes": 2, "total_edges": 1}
        analysis = client.post("/api/v1/innovation/analyze", json={"description": "SiC Substrate"})
        assert analysis.status_code == 200
        a_data = analysis.json()
        assert any(
            "Thermal Conductivity" in (p.get("target") or "") or any(
                s.get("target") == "Thermal Conductivity" for s in (p.get("steps") or [])
            )
            for p in (a_data.get("forward_paths") or [])
        ) or any(m.get("name") == "SiC Substrate" for m in (a_data.get("matches") or []))

        # Read-only development diagnostics reports persistence, reviewed graph, and jobs
        with patch("app.core.development_status.settings.OLLAMA_ENABLED", False), \
             patch("app.storage.temp_storage.TempStorageService.is_configured", new_callable=PropertyMock, return_value=False):
            diag = development_status(db)
        areas = {c["area"]: c for c in diag["checks"]}
        assert "1 documents, 2 entities, 2 relationships" in areas["Database persistence"]["message"]
        assert "1 relationships are visible in the evidence-backed graph" in areas["Knowledge graph"]["message"]
    finally:
        app.dependency_overrides.clear()
        db.close()
