"""Phase 16 Autonomous Multi-Agent, Orchestrator, Validation & End-to-End Pipeline Tests."""

import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.agents.db_integrator import database_integration_agent
from app.agents.gap_discovery import gap_discovery_agent
from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.agents.knowledge_validator import knowledge_validation_agent
from app.agents.master_orchestrator import MasterOrchestrator
from app.ai.adapters.mock_adapter import MockAIProviderAdapter
from app.ai.gateway import CentralAIGateway
from app.ai.quota_manager import PersistentQuotaManager
from app.ai.schemas import AIResponse
from app.core.security import validate_public_http_url
from app.database.session import init_db
from app.jobs.queue import PersistentJobQueue
from app.models.database import DocumentRecord, ExtractedEntityModel, ProcessingJobModel
from app.models.schemas import EngineeringLayer


@pytest.fixture
def isolated_env(tmp_path):
    db_file = tmp_path / "agents_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with Session() as db:
        # Seed 1 approved Product with no subsystems (creates a real gap) + 1 pending document
        db.add(
            ExtractedEntityModel(
                id="prod-1",
                name="Solar Microinverter",
                normalized_name="Solar Microinverter",
                layer="Layer 1: Product",
                description="DC-to-AC photovoltaic microinverter.",
                review_status="APPROVED",
                approved_by="test",
            )
        )
        db.add(
            DocumentRecord(
                id="doc-1",
                title="GaN Microinverter Efficiency Study",
                source_category="category1_papers",
                source_name="arXiv",
                url="https://arxiv.org/abs/2401.00001",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="PENDING",
                extracted_text_preview=(
                    "The Solar Microinverter uses a Power Stage Subsystem containing a GaN HEMT switch. "
                    "Gallium Nitride exhibits a wide bandgap of 3.4 eV enabling high switching frequency."
                ),
            )
        )
        db.commit()
    yield Session
    eng.dispose()


def test_ssrf_url_blocking():
    assert validate_public_http_url("https://arxiv.org/pdf/2401.00001.pdf").startswith("https://")
    with pytest.raises(ValueError):
        validate_public_http_url("http://127.0.0.1:8000/secret")
    with pytest.raises(ValueError):
        validate_public_http_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(ValueError):
        validate_public_http_url("file:///etc/passwd")


def test_stale_job_recovery_on_restart(isolated_env):
    with isolated_env() as db:
        db.add(
            ProcessingJobModel(
                id="stale-job-1",
                job_type="DISCOVERY_AND_EXTRACTION",
                query="GaN thermal",
                status="RUNNING",
                attempt_count=1,
                max_attempts=3,
                checkpoint_json=json.dumps({"collected_doc_ids": ["doc-1"]}),
            )
        )
        db.commit()

    q = PersistentJobQueue(max_workers=1, session_factory=isolated_env)
    recovered = q.recover_stale_jobs()
    assert recovered == 1
    st = q.get_job_status("stale-job-1")
    assert st["status"] == "PENDING"
    q.shutdown(wait=False)


def test_end_to_end_autonomous_cycle_with_mocked_groq(isolated_env, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "REQUIRE_HUMAN_APPROVAL", True)
    monkeypatch.setattr(config.settings, "ALLOW_UNVERIFIED_GRAPH_WRITES", False)

    qm = PersistentQuotaManager(session_factory=isolated_env)

    def mock_handler(req, structured, with_tools):
        if "BoundedResearchPlan" in str(req.response_schema):
            return AIResponse(
                provider="mock",
                model="openai/gpt-oss-20b",
                agent_role=req.agent_role,
                request_id=req.request_id,
                task_type=req.task_type,
                parsed_json={
                    "search_queries": ["Solar Microinverter subsystem architecture"],
                    "engineering_terminology": ["Power Stage Subsystem", "GaN HEMT"],
                    "target_categories": ["category1_papers"],
                    "expected_document_types": ["paper"],
                    "required_evidence": "Subsystem decomposition",
                    "stopping_criteria": "Stop after 3 docs",
                    "max_documents": 3,
                },
                status="OK",
            )
        return AIResponse(
            provider="mock",
            model="openai/gpt-oss-120b",
            agent_role=req.agent_role,
            request_id=req.request_id,
            task_type=req.task_type,
            parsed_json={
                "document_title": "GaN Microinverter Efficiency Study",
                "entities": [
                    {
                        "name": "Power Stage Subsystem",
                        "layer": EngineeringLayer.LAYER_2_SUBSYSTEM.value,
                        "description": "High-frequency inverter stage.",
                        "properties": [],
                    },
                    {
                        "name": "Unverified Cooler",
                        "layer": EngineeringLayer.LAYER_3_COMPONENT.value,
                        "description": "Unsupported extraction result.",
                        "evidence_passage": "The inverter contains an unverified cooler.",
                        "properties": [],
                    },
                    {
                        "name": "Gallium Nitride",
                        "layer": EngineeringLayer.LAYER_4_MATERIAL.value,
                        "description": "Wide bandgap semiconductor.",
                        "properties": [
                            {
                                "property_name": "Bandgap",
                                "value": "3.4",
                                "unit": "eV",
                                "evidence_passage": "Gallium Nitride exhibits a wide bandgap of 3.4 eV",
                            }
                        ],
                    },
                ],
                "relationships": [
                    {
                        "source_entity": "Solar Microinverter",
                        "predicate": "contains",
                        "target_entity": "Power Stage Subsystem",
                        "explanation": "Microinverter uses Power Stage Subsystem.",
                        "evidence_passage": "The Solar Microinverter uses a Power Stage Subsystem",
                    }
                ],
                "mathematical_models": [],
                "summary_of_findings": "GaN enables high-frequency microinverter stage.",
            },
            status="OK",
        )

    gw = CentralAIGateway(quota=qm, adapters={"mock": MockAIProviderAdapter(handler=mock_handler)}, bypass_live_guard_for_mock=True)
    orch = MasterOrchestrator(session_factory=isolated_env)
    summary = orch.run_one_cycle(gateway=gw, collect_online=False)

    assert summary["status"] == "COMPLETED"
    assert summary["gaps_discovered"] >= 1
    assert summary["gaps_planned"] >= 1
    assert summary["documents_extracted"] == 1
    assert summary["entities_staged"] >= 2

    # Approval depends on source evidence even when an old config requests human review.
    with isolated_env() as db:
        staged = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.name == "Power Stage Subsystem").first()
        assert staged is not None
        assert staged.review_status == "APPROVED"
        unsupported = db.query(ExtractedEntityModel).filter_by(name="Unverified Cooler").one()
        assert unsupported.review_status == "INSUFFICIENT_EVIDENCE"


def test_domain_seeding_and_offline_non_ai_continuation(isolated_env):
    from app.agents.domain_manager import domain_manager
    from app.models.database import EngineeringDomainModel, ResearchHistoryModel

    orch = MasterOrchestrator(session_factory=isolated_env)
    orch.set_user_directed_objective("Investigate solid-state electrolyte thermal stability", domain="Battery, Energy Storage & Fuel Cells")
    summary = orch.run_one_cycle(gateway=None, collect_online=False)
    assert summary["research_mode"] == "USER_DIRECTED_RESEARCH"
    assert summary["status"] == "DEFERRED"  # AI extraction deferred without live FORGER key, yet cycle ran!

    with isolated_env() as db:
        assert db.query(EngineeringDomainModel).count() == 14
        hist = db.query(ResearchHistoryModel).order_by(ResearchHistoryModel.id.desc()).first()
        assert hist is not None
        assert hist.research_mode == "USER_DIRECTED_RESEARCH"
        domains = domain_manager.list_domains(db)
        assert len(domains) == 14
