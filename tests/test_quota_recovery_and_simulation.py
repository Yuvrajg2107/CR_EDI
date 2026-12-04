"""TASK 11: Isolated tests for quota recovery, chunk resume, caching, backpressure, and 24h simulated scheduler."""

import datetime
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.document_collector import document_collection_agent
from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.agents.master_orchestrator import MasterOrchestrator
from app.ai.adapters.mock_adapter import MockAIProviderAdapter
from app.ai.gateway import CentralAIGateway
from app.ai.quota_manager import PersistentQuotaManager
from app.ai.schemas import AIErrorCategory, AIRequest, AIResponse, AITaskType
from app.core import config
from app.database.session import init_db
from app.jobs.queue import JobDeferError, PersistentJobQueue
from app.jobs.workers import _extract_validate_stage
from app.models.database import (
    DocumentRecord,
    ExtractionCacheModel,
    ProcessingJobModel,
    QuotaReservationModel,
    ResearchHistoryModel,
)
from app.models.schemas import EngineeringLayer
from app.storage.archive_manager import archive_manager


class SimClock:
    def __init__(self, start: datetime.datetime):
        self.now = start

    def __call__(self) -> datetime.datetime:
        return self.now

    def advance(self, **kwargs) -> datetime.datetime:
        self.now = self.now + datetime.timedelta(**kwargs)
        return self.now


@pytest.fixture
def sim_db(tmp_path):
    db_path = tmp_path / "sim_quota.db"
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    yield Session
    eng.dispose()


def _sample_extraction_json(title: str, entity_name: str, passage: str):
    return {
        "document_title": title,
        "entities": [
            {
                "name": entity_name,
                "layer": EngineeringLayer.LAYER_4_MATERIAL.value,
                "description": "Wide bandgap semiconductor material.",
                "properties": [
                    {
                        "property_name": "Bandgap",
                        "value": "3.4",
                        "unit": "eV",
                        "evidence_passage": passage,
                    }
                ],
            }
        ],
        "relationships": [],
        "mathematical_models": [],
        "summary_of_findings": f"Extracted {entity_name}.",
    }


def test_minute_and_daily_quota_recovery_with_simulated_clock(sim_db, monkeypatch):
    clock = SimClock(datetime.datetime(2026, 12, 3, 8, 0, 0))
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_REQUESTS_PER_MINUTE", 5)
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_REQUESTS_PER_DAY", 10)
    monkeypatch.setattr(config.settings, "API_QUOTA_SAFETY_RESERVE_PERCENT", 20)
    # Effective: 4 RPM, 8 RPD (with 1 retry reserve -> 7 non-retry RPD)

    qm = PersistentQuotaManager(session_factory=sim_db, now_fn=clock)

    # Consume 4 RPM slots
    for i in range(4):
        ok, rid, _ = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER")
        assert ok is True
        qm.reconcile(rid, "RECONCILED", actual_input_tokens=400, actual_output_tokens=200)

    # 5th request in same minute must hit RPM_LIMIT
    ok, _, info = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER")
    assert ok is False
    assert info["reason"] == "RPM_LIMIT"
    assert info["retry_after_seconds"] >= 1.0

    # Advance 61 seconds -> minute quota recovers!
    clock.advance(seconds=61)
    for i in range(3):
        ok, rid, _ = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER")
        assert ok is True
        qm.reconcile(rid, "RECONCILED", actual_input_tokens=400, actual_output_tokens=200)

    # 8th non-retry request hits RPD_RETRY_RESERVE (7/7 non-retry used, 1 reserved for retry)
    ok, _, info = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER", is_retry=False)
    assert ok is False
    assert info["reason"] == "RPD_RETRY_RESERVE"

    # Essential retry IS allowed from the retry reserve
    ok_retry, rid_retry, _ = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER", is_retry=True)
    assert ok_retry is True
    qm.reconcile(rid_retry, "RECONCILED", actual_input_tokens=400, actual_output_tokens=200)

    # Advance 61s so RPM window clears, then next request hits RPD_LIMIT (8/8)
    clock.advance(seconds=61)
    ok_over, _, info_over = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER", is_retry=True)
    assert ok_over is False
    assert info_over["reason"] == "RPD_LIMIT"

    # Advance 24 hours + 1 second -> daily quota recovers automatically!
    clock.advance(hours=24, seconds=1)
    ok_next, rid_next, _ = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 500, 500, workload="FORGER")
    assert ok_next is True
    qm.reconcile(rid_next, "RECONCILED", actual_input_tokens=400, actual_output_tokens=200)


def test_gemini_input_only_tpm_vs_groq_combined_tpm(sim_db, monkeypatch):
    clock = SimClock(datetime.datetime(2026, 12, 3, 9, 0, 0))
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_TOKENS_PER_MINUTE", 10000)
    monkeypatch.setattr(config.settings, "API_QUOTA_SAFETY_RESERVE_PERCENT", 20)  # 8000 effective

    qm = PersistentQuotaManager(session_factory=sim_db, now_fn=clock)
    # 7000 input + 3000 output = 10000 total, but Gemini TPM checks input only (7000 <= 8000)!
    ok, _, _ = qm.check_and_reserve("gemini", "gemini-4-hydrogen", "extractor", "EXTRACTION", 7000, 3000, workload="FORGER")
    assert ok is True


def test_chunk_resume_and_extraction_cache_prevents_duplicates(sim_db, monkeypatch):
    # Create a 2-chunk document (>12000 chars)
    chunk0_text = "Gallium Nitride exhibits a wide bandgap of 3.4 eV. " + ("A" * 12200)
    chunk1_text = "\n--- PAGE 2 ---\nGallium Nitride exhibits a wide bandgap of 3.4 eV in high-voltage switches."
    full_text = chunk0_text + chunk1_text

    with sim_db() as db:
        doc = DocumentRecord(
            id="doc-chunk-1",
            title="GaN Two-Chunk Paper",
            source_category="category1_papers",
            source_name="arXiv",
            checksum="abc123hash",
            download_status="DOWNLOADED",
            processing_status="PROCESSED",
            extraction_status="PENDING",
            extracted_text_preview=full_text,
        )
        db.add(doc)
        job = ProcessingJobModel(
            id="job-chunk-1",
            job_type="EXTRACTION",
            query="GaN",
            status="RUNNING",
            document_id="doc-chunk-1",
            checkpoint_json=json.dumps({"collected_doc_ids": ["doc-chunk-1"], "extracted_doc_ids": [], "chunk_state": {}}),
        )
        db.add(job)
        db.commit()

    calls = {"n": 0}

    def defer_on_second_chunk(req, structured, with_tools):
        calls["n"] += 1
        if calls["n"] == 2:
            return AIResponse(
                provider="mock",
                workload="FORGER",
                model="gemini-4-hydrogen",
                agent_role=req.agent_role,
                request_id=req.request_id,
                task_type=req.task_type,
                status="DEFERRED_QUOTA",
                error_category=AIErrorCategory.RATE_LIMITED,
                error_message="Simulated minute quota on chunk 1",
                retry_after_seconds=60.0,
            )
        return AIResponse(
            provider="mock",
            workload="FORGER",
            model="gemini-4-hydrogen",
            agent_role=req.agent_role,
            request_id=req.request_id,
            task_type=req.task_type,
            status="OK",
            parsed_json=_sample_extraction_json("GaN Two-Chunk Paper", "Gallium Nitride", "Gallium Nitride exhibits a wide bandgap of 3.4 eV"),
        )

    clock = SimClock(datetime.datetime(2026, 12, 3, 9, 30, 0))
    qm = PersistentQuotaManager(session_factory=sim_db, now_fn=clock)
    gw = CentralAIGateway(quota=qm, adapters={"mock": MockAIProviderAdapter(handler=defer_on_second_chunk)}, bypass_live_guard_for_mock=True)
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_MAX_RETRIES", 0)

    # Run 1: Chunk 0 succeeds and is cached; Chunk 1 defers with JobDeferError!
    with sim_db() as db:
        job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == "job-chunk-1").first()
        ck = json.loads(job.checkpoint_json)
        with pytest.raises(JobDeferError) as exc_info:
            _extract_validate_stage("job-chunk-1", job, db, lambda *a, **kw: None, ["doc-chunk-1"], ck, gateway=gw)
        assert exc_info.value.target_status == "WAITING_FOR_QUOTA"
        assert exc_info.value.checkpoint["chunk_state"]["doc-chunk-1"]["current_chunk"] == 1
        assert exc_info.value.checkpoint["chunk_state"]["doc-chunk-1"]["completed_chunks"] == [0]
        assert exc_info.value.checkpoint["chunk_state"]["doc-chunk-1"]["pending_chunks"] == [1]
        job.checkpoint_json = json.dumps(exc_info.value.checkpoint)
        db.commit()

    assert calls["n"] == 2  # Chunk 0 succeeded, Chunk 1 deferred

    # Advance simulated clock past cooldown & Run 2: Chunk 0 MUST NOT be re-called; only Chunk 1 runs!
    clock.advance(seconds=65)
    with sim_db() as db:
        assert db.query(ExtractionCacheModel).count() == 1
        job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == "job-chunk-1").first()
        ck = json.loads(job.checkpoint_json)
        _extract_validate_stage("job-chunk-1", job, db, lambda *a, **kw: None, ["doc-chunk-1"], ck, gateway=gw)
        assert db.query(ExtractionCacheModel).count() == 2
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == "doc-chunk-1").first()
        assert doc.extraction_status == "EXTRACTED"

    assert calls["n"] == 3  # Only 1 additional AI call on resume!


def test_user_job_priority_and_queue_backpressure(sim_db, monkeypatch):
    clock = SimClock(datetime.datetime(2026, 12, 3, 10, 0, 0))
    q = PersistentJobQueue(max_workers=1, session_factory=sim_db, now_fn=clock)

    order = []
    q.register_handler("TEST_JOB", lambda jid, db, prog: order.append(jid))

    # Submit autonomous (priority 5) then user-directed (priority 1)
    with sim_db() as db:
        db.add(ProcessingJobModel(id="auto-job", job_type="TEST_JOB", query="auto", status="PENDING", priority=5))
        db.add(ProcessingJobModel(id="user-job", job_type="TEST_JOB", query="user", status="PENDING", priority=1))
        db.commit()

    dispatched = q.dispatch_eligible_jobs(limit=1)
    assert dispatched == 1
    q.shutdown(wait=True)
    assert order[0] == "user-job"

    # Backpressure check when pending docs >= MAX_PENDING_DOCUMENTS
    monkeypatch.setattr(config.settings, "MAX_PENDING_DOCUMENTS", 1)
    with sim_db() as db:
        db.add(DocumentRecord(title="Pending Doc", source_category="category1_papers", source_name="arXiv", extraction_status="PENDING"))
        db.commit()
        bp = document_collection_agent.check_backpressure(db)
        assert bp["allowed"] is False
        assert any("Pending extraction queue full" in r for r in bp["reasons"])


def test_no_duplicate_scheduler_lease(sim_db):
    orch1 = MasterOrchestrator(session_factory=sim_db)
    orch2 = MasterOrchestrator(session_factory=sim_db)
    assert orch1.acquire_scheduler_lease("web_server") is True
    assert orch2.acquire_scheduler_lease("standalone_worker") is False
    orch1.release_scheduler_lease("web_server")
    assert orch2.acquire_scheduler_lease("standalone_worker") is True
    orch2.release_scheduler_lease("standalone_worker")


def test_simulated_24h_continuous_scheduler(sim_db, tmp_path, monkeypatch):
    """Simulate 24 hours (48 x 30-minute cycles) under 16 effective RPD + Google Drive archiving."""
    clock = SimClock(datetime.datetime(2026, 12, 3, 0, 0, 0))
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_REQUESTS_PER_MINUTE", 5)
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_REQUESTS_PER_DAY", 20)
    monkeypatch.setattr(config.settings, "API_QUOTA_SAFETY_RESERVE_PERCENT", 20)  # 16 effective RPD
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "gemini")

    # Configure isolated Google Drive sync folder for archiving during quota exhaustion
    drive_dir = tmp_path / "gdrive_sim"
    drive_dir.mkdir()
    monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_ENABLED", True)
    monkeypatch.setattr(config.settings, "GOOGLE_DRIVE_ARCHIVE_PATH", str(drive_dir))

    # Seed one local PDF/text document ready for archiving + extraction
    local_doc = tmp_path / "gan_sim.txt"
    local_doc.write_text("Gallium Nitride exhibits a wide bandgap of 3.4 eV.", encoding="utf-8")
    with sim_db() as db:
        db.add(
            DocumentRecord(
                id="sim-doc-1",
                title="GaN Sim Paper",
                source_category="category1_papers",
                source_name="arXiv",
                file_path=str(local_doc),
                checksum="simhash1",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="PENDING",
                archive_status="LOCAL_ONLY",
                extracted_text_preview="Gallium Nitride exhibits a wide bandgap of 3.4 eV.",
            )
        )
        db.commit()

    qm = PersistentQuotaManager(session_factory=sim_db, now_fn=clock)
    gw = CentralAIGateway(
        quota=qm,
        adapters={
            "gemini_forger": MockAIProviderAdapter(
                handler=lambda req, s, t: AIResponse(
                    provider="gemini",
                    workload="FORGER",
                    model="gemini-4-hydrogen",
                    agent_role=req.agent_role,
                    request_id=req.request_id,
                    task_type=req.task_type,
                    status="OK",
                    parsed_json=_sample_extraction_json("GaN Sim Paper", "Gallium Nitride", "Gallium Nitride exhibits a wide bandgap of 3.4 eV")
                    if "DocumentExtractionResult" in str(req.response_schema)
                    else {
                        "search_queries": ["GaN"],
                        "engineering_terminology": ["GaN"],
                        "target_categories": ["category1_papers"],
                        "expected_document_types": ["paper"],
                        "required_evidence": "Bandgap",
                        "stopping_criteria": "1 doc",
                        "max_documents": 1,
                    },
                )
            )
        },
        bypass_live_guard_for_mock=True,
    )
    orch = MasterOrchestrator(session_factory=sim_db, now_fn=clock)

    cycles_run = 0
    for _ in range(48):
        summary = orch.run_one_cycle(gateway=gw, collect_online=False)
        assert summary["status"] in ("COMPLETED", "DEFERRED")
        cycles_run += 1
        clock.advance(minutes=30)

    assert cycles_run == 48
    with sim_db() as db:
        # Google Drive archiving succeeded independently of AI quota
        doc = db.query(DocumentRecord).filter(DocumentRecord.id == "sim-doc-1").first()
        assert doc.archive_status == "STAGED_IN_SYNC_FOLDER"
        # Daily FORGER reservations never exceeded 16 effective RPD
        assert db.query(QuotaReservationModel).count() <= 16
        assert db.query(ResearchHistoryModel).count() == 48
