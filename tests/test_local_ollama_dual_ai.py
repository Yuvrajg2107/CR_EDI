"""Phase 23: Automated tests for Local Ollama Dual AI (Conversational + Forger + Shared Scheduler)."""

import json
import threading
import time
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.conversational_agent import ConversationalEngineeringAgent
from app.agents.master_orchestrator import MasterOrchestrator
from app.ai.gateway import CentralAIGateway
from app.ai.inference_scheduler import (
    PRIORITY_CHAT,
    PRIORITY_FORGER_BACKGROUND,
    SharedInferenceScheduler,
)
from app.ai.quota_manager import PersistentQuotaManager
from app.ai.schemas import AIRequest, AITaskType
from app.core import config
from app.database.session import init_db
from app.models.database import ExtractedEntityModel
from app.providers.ollama_client import OllamaProviderAdapter


@pytest.fixture
def local_ai_db(tmp_path):
    db_path = tmp_path / "local_dual_ai.db"
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with Session() as db:
        db.add(
            ExtractedEntityModel(
                name="Gallium Nitride",
                normalized_name="Gallium Nitride",
                layer="Layer 4: Material",
                category="Semiconductor",
                description="Wide-bandgap semiconductor (3.4 eV) for high-frequency power MOSFETs.",
                review_status="APPROVED",
                extraction_method="BASELINE_SEED",
                approved_by="test",
            )
        )
        db.commit()
    yield Session
    eng.dispose()


def test_ollama_tool_calling_and_conversational_db_retrieval(local_ai_db, monkeypatch):
    monkeypatch.setattr(config.settings, "CONVERSATIONAL_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(config.settings, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config.settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(config.settings, "OLLAMA_CHAT_MODEL", "qwen3:4b")

    call_idx = {"n": 0}

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            # First turn: model requests allowlisted search_knowledge_graph tool
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {"function": {"name": "search_knowledge_graph", "arguments": {"query": "Gallium Nitride"}}}
                        ],
                    },
                    "prompt_eval_count": 40,
                    "eval_count": 15,
                },
            )
        # Second turn: model synthesizes grounded answer from DB tool result
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "VERIFIED ENGINEERING INFORMATION: Gallium Nitride (Layer 4: Material) has a 3.4 eV wide bandgap.",
                },
                "prompt_eval_count": 60,
                "eval_count": 25,
            },
        )

    adapter = OllamaProviderAdapter(transport=httpx.MockTransport(ollama_handler))
    qm = PersistentQuotaManager(session_factory=local_ai_db)
    gw = CentralAIGateway(quota=qm, adapters={"ollama": adapter})
    agent = ConversationalEngineeringAgent(gateway=gw)

    with local_ai_db() as db:
        res = agent.chat("Tell me about Gallium Nitride in our knowledge base.", db=db)

    assert res["status"] == "OK"
    assert res["provider"] == "ollama"
    assert res["model"] == "qwen3:4b"
    assert len(res["tool_executions"]) == 1
    assert res["tool_executions"][0]["tool"] == "search_knowledge_graph"
    assert "Gallium Nitride" in res["reply"]


def test_shared_inference_scheduler_priority_and_concurrency(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "OLLAMA_MAX_CONCURRENT_REQUESTS", 1)
    sched = SharedInferenceScheduler(lock_path=tmp_path / "test_ollama.lock")
    order = []

    def bg_worker():
        with sched.acquire(priority=PRIORITY_FORGER_BACKGROUND, task_label="forger_bg"):
            order.append("forger_start")
            time.sleep(0.15)
            order.append("forger_end")

    def chat_worker():
        time.sleep(0.03)
        with sched.acquire(priority=PRIORITY_CHAT, task_label="interactive_chat"):
            order.append("chat")

    t1 = threading.Thread(target=bg_worker)
    t2 = threading.Thread(target=chat_worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Interactive chat waits for active 1-slot inference to finish cleanly, never running concurrently
    assert order == ["forger_start", "forger_end", "chat"]


def test_local_ollama_profile_bypasses_commercial_gemini_blockers(monkeypatch):
    monkeypatch.setattr(config.settings, "CONVERSATIONAL_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "ollama")
    monkeypatch.setattr(config.settings, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config.settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(config.settings, "GEMINI_CHAT_FREE_TIER_CONFIRMED", False)
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_FREE_TIER_CONFIRMED", False)

    chat_r = config.settings.evaluate_workload_readiness("CHAT")
    forger_r = config.settings.evaluate_workload_readiness("FORGER")
    assert chat_r["live_eligible"] is True
    assert forger_r["live_eligible"] is True
    assert chat_r["provider"] == "ollama"
    assert forger_r["provider"] == "ollama"
