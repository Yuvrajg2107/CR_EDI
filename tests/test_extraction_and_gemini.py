"""Tests for AI Gateway, persistent quota management, and knowledge extraction."""

from app.ai.adapters.mock_adapter import MockAIProviderAdapter
from app.ai.gateway import CentralAIGateway
from app.ai.quota_manager import PersistentQuotaManager
from app.extraction.gemini_client import GeminiKnowledgeClient, GeminiQuotaTracker
from app.models.schemas import EngineeringLayer
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.session import init_db


def test_quota_tracker():
    tracker = GeminiQuotaTracker(daily_limit=5)
    for _ in range(5):
        assert tracker.check_and_increment() is True
    assert tracker.check_and_increment() is False
    status = tracker.get_status()
    assert status["is_paused"] is True
    assert status["remaining"] == 0


def test_fail_closed_extraction_without_live_ai():
    client = GeminiKnowledgeClient()
    result = client.extract_knowledge(
        title="LED Television Power & Thermal Architecture",
        content="Gallium Nitride MOSFET reduces switching losses.",
        category="Research Paper",
    )
    assert result is None
    assert client.last_extraction_meta["status"] == "BLOCKED_CONFIG"


def test_explicit_heuristic_candidate_generation():
    text = (
        "In modern LED Television architectures, the Power MOSFET fabricated from Gallium Nitride (GaN) "
        "dissipates heat via Fourier thermal conduction and Joule heating."
    )
    client = GeminiKnowledgeClient()
    result = client.generate_heuristic_candidates(
        title="LED Television Power & Thermal Architecture",
        content=text,
        category="Research Paper",
    )
    assert result is not None
    assert len(result.entities) >= 3
    # Never fabricates relationships or equations heuristically
    assert result.relationships == []
    assert result.mathematical_models == []
    assert client.last_extraction_meta["extraction_method"] == "HEURISTIC_CANDIDATE"


def test_mocked_gateway_extraction(tmp_path):
    db_file = tmp_path / "quota_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    qm = PersistentQuotaManager(session_factory=Session)

    def handler(req, structured, with_tools):
        from app.ai.schemas import AIResponse
        return AIResponse(
            provider="mock",
            model="mock-model",
            agent_role=req.agent_role,
            request_id=req.request_id,
            task_type=req.task_type,
            parsed_json={
                "document_title": "GaN Study",
                "entities": [
                    {
                        "name": "Gallium Nitride",
                        "layer": EngineeringLayer.LAYER_4_MATERIAL.value,
                        "description": "Wide bandgap semiconductor.",
                        "properties": [],
                    }
                ],
                "relationships": [],
                "mathematical_models": [],
                "summary_of_findings": "GaN has wide bandgap.",
            },
            actual_input_tokens=50,
            actual_output_tokens=40,
            status="OK",
        )

    mock_adapter = MockAIProviderAdapter(handler=handler)
    gw = CentralAIGateway(quota=qm, adapters={"mock": mock_adapter}, bypass_live_guard_for_mock=True)
    client = GeminiKnowledgeClient(gateway=gw)
    res = client.extract_knowledge(
        title="GaN Study",
        content="Gallium Nitride is a wide bandgap semiconductor.",
        provider="mock",
        model="mock-model",
    )
    assert res is not None
    assert len(res.entities) == 1
    assert res.entities[0].name == "Gallium Nitride"
    eng.dispose()
