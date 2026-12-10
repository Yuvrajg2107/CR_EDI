"""Phase 16 Provider Gateway & Persistent Quota Management Tests (Zero Live API Calls)."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import pytest
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.ai.adapters.mock_adapter import MockAIProviderAdapter
from app.ai.adapters.groq_adapter import GroqProviderAdapter
from app.agents.knowledge_extractor import CompactDocumentExtractionResult, knowledge_extraction_agent
from app.ai.gateway import CentralAIGateway
from app.ai.quota_manager import PersistentQuotaManager
from app.ai.schemas import AIErrorCategory, AIRequest, AIResponse, AITaskType, AIToolCall
from app.core.config import Settings
from app.database.session import init_db
from app.models.database import DocumentRecord


class SampleSchema(BaseModel):
    material: str
    bandgap_ev: float


def test_groq_strict_extraction_reports_usage(monkeypatch):
    adapter = GroqProviderAdapter(api_key="")

    def create(**kwargs):
        fmt = kwargs["response_format"]
        assert fmt["type"] == "json_schema"
        assert fmt["json_schema"]["strict"] is True
        schema = fmt["json_schema"]["schema"]
        objects = [obj for obj in (schema, *schema["$defs"].values()) if obj.get("type") == "object"]
        assert all(not obj["additionalProperties"] for obj in objects)
        assert all(set(obj["required"]) == set(obj["properties"]) for obj in objects)
        return SimpleNamespace(
            headers={"x-ratelimit-remaining-tokens": "4567"},
            parse=lambda: SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(
                    content='{"entities":[],"relationships":[],"mathematical_models":[]}'
                ))],
                usage=SimpleNamespace(
                    prompt_tokens=100, completion_tokens=60,
                    completion_tokens_details=SimpleNamespace(reasoning_tokens=25),
                ),
            ),
        )

    monkeypatch.setattr(adapter, "_client", SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(with_raw_response=SimpleNamespace(create=create))
    )))
    response = adapter.generate_structured(AIRequest(
        provider="groq", model="openai/gpt-oss-20b", prompt="Extract",
        response_schema=CompactDocumentExtractionResult,
    ))
    assert response.status == "OK", response.error_message
    assert response.rate_limit_headers == {"remaining_tokens": 4567}
    assert (response.actual_input_tokens, response.actual_output_tokens, response.reasoning_tokens) == (100, 35, 25)


def test_research_extraction_falls_back_from_cloud_limit_to_local_4b_model(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "GROQ_LIGHT_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(settings, "OLLAMA_PRIMARY_MODEL", "qwen3:4b")
    monkeypatch.setattr(settings, "OLLAMA_ENABLED", True)
    calls = []

    def generate(request):
        calls.append((request.provider, request.model))
        errors = {
            "openai/gpt-oss-20b": AIErrorCategory.RATE_LIMITED,
        }
        error = errors.get(request.model)
        return AIResponse(
            provider=request.provider, model=request.model, agent_role=request.agent_role,
            request_id=request.request_id, task_type=request.task_type,
            status="ERROR" if error else "OK", error_category=error or AIErrorCategory.NONE,
            parsed_json=None if error else {"entities": [], "relationships": [], "mathematical_models": []},
        )

    result, meta = knowledge_extraction_agent.extract_for_document(
        DocumentRecord(id="test-doc", title="An engineering study", source_category="research_paper"),
        gateway=SimpleNamespace(generate_structured=generate), provider="groq",
    )
    assert result is not None
    assert calls == [("groq", "openai/gpt-oss-20b"), ("ollama", "qwen3:4b")]
    assert (meta["provider"], meta["model"]) == ("ollama", "qwen3:4b")


def test_groq_bad_request_json_validate_failed_classifies_and_strips_max_items(monkeypatch):
    adapter = GroqProviderAdapter(api_key="")
    seen_schemas = []

    def create(**kwargs):
        seen_schemas.append(kwargs["response_format"]["json_schema"]["schema"])
        err = RuntimeError("Error code: 400 - jsonschema validation failed")
        err.status_code = 400
        err.body = {"error": {"code": "json_validate_failed", "message": "maxItems exceeded"}}
        raise err

    monkeypatch.setattr(adapter, "_client", SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(with_raw_response=SimpleNamespace(create=create))
    )))
    response = adapter.generate_structured(AIRequest(
        provider="groq", model="openai/gpt-oss-20b", prompt="Extract",
        response_schema=CompactDocumentExtractionResult,
    ))
    assert response.status == "ERROR"
    assert response.error_category == AIErrorCategory.SCHEMA_VALIDATION_ERROR
    entity_props = seen_schemas[0]["$defs"]["CompactEntity"]["properties"]["properties"]
    assert "maxItems" not in entity_props


@pytest.fixture
def quota_env(tmp_path):
    db_file = tmp_path / "quota_iso.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    yield Session
    eng.dispose()


def test_fail_closed_blank_keys_and_disabled_live_mode():
    s = Settings(
        _env_file=None,
        CONVERSATIONAL_AGENT_PROVIDER="gemini",
        BACKGROUND_AGENT_PROVIDER="gemini",
        GEMINI_API_KEY="",
        GEMINI_CHAT_API_KEY="",
        GEMINI_FORGER_API_KEY="",
        GROQ_API_KEY="",
        GROQ_ENABLED=False,
        LIVE_AI_ENABLED=False,
        FREE_TIER_CONFIRMED=False,
        GEMINI_CHAT_FREE_TIER_CONFIRMED=False,
        GEMINI_FORGER_FREE_TIER_CONFIRMED=False,
    )
    gem_chat = s.evaluate_workload_readiness("CHAT")
    gem_forger = s.evaluate_workload_readiness("FORGER")
    groq = s.evaluate_provider_readiness("groq")
    assert gem_chat["live_eligible"] is False
    assert gem_forger["live_eligible"] is False
    assert groq["live_eligible"] is False
    assert any("GEMINI_CHAT_API_KEY" in b for b in gem_chat["blockers"])
    assert any("GEMINI_FORGER_API_KEY" in b for b in gem_forger["blockers"])
    assert any("GROQ_ENABLED" in b for b in groq["blockers"])
    assert any("LIVE_AI_ENABLED" in b for b in gem_chat["blockers"])


def test_gemini_blocked_without_verified_quota_limits():
    s = Settings(
        _env_file=None,
        BACKGROUND_AGENT_PROVIDER="gemini",
        GEMINI_FORGER_API_KEY="AIzaFakeKey1234567890",
        LIVE_AI_ENABLED=True,
        GEMINI_FORGER_FREE_TIER_CONFIRMED=True,
        GEMINI_FORGER_REQUESTS_PER_MINUTE=None,
        GEMINI_FORGER_REQUESTS_PER_DAY=None,
    )
    gem = s.evaluate_workload_readiness("FORGER")
    assert gem["live_eligible"] is False
    assert gem["quota_configured"] is False


def test_groq_requires_its_own_free_tier_confirmation():
    config = Settings(
        _env_file=None, LIVE_AI_ENABLED=True, GROQ_ENABLED=True, FREE_TIER_CONFIRMED=True,
        GROQ_API_KEY="test-key", GROQ_FREE_TIER_CONFIRMED=False, ALLOW_PAID_FALLBACK=False,
    )
    assert not config.evaluate_provider_readiness("groq")["live_eligible"]
    config.GROQ_FREE_TIER_CONFIRMED = True
    assert config.evaluate_provider_readiness("groq")["live_eligible"]


def test_dual_gemini_workload_isolation(quota_env):
    qm = PersistentQuotaManager(session_factory=quota_env)
    chat_scope = qm.resolve_scope("gemini", "CHAT")
    forger_scope = qm.resolve_scope("gemini", "FORGER")
    assert chat_scope != forger_scope
    assert chat_scope == "gemini:CHAT"
    assert forger_scope == "gemini:FORGER"

    allowed, _, info = qm.check_and_reserve(
        provider="gemini",
        model="gemini-4-hydrogen",
        agent_role="test_agent",
        task_type="EXTRACTION",
        estimated_input_tokens=225000,
        reserved_output_tokens=1000,
        workload="FORGER",
    )
    assert allowed is False
    assert info["reason"] == "REQUEST_TOO_LARGE"


def test_gateway_auth_error_opens_circuit_without_endless_retries(quota_env):
    qm = PersistentQuotaManager(session_factory=quota_env)
    calls = {"n": 0}

    def auth_fail_handler(req, structured, with_tools):
        calls["n"] += 1
        return AIResponse(
            provider="mock",
            model="mock-model",
            agent_role=req.agent_role,
            request_id=req.request_id,
            task_type=req.task_type,
            status="ERROR",
            error_category=AIErrorCategory.AUTH_ERROR,
            error_message="Invalid API key",
        )

    gw = CentralAIGateway(quota=qm, adapters={"mock": MockAIProviderAdapter(handler=auth_fail_handler)}, bypass_live_guard_for_mock=True)
    req = AIRequest(provider="mock", prompt="Hello", task_type=AITaskType.CONVERSATION)
    resp = gw.generate_text(req)
    assert resp.error_category == AIErrorCategory.AUTH_ERROR
    assert calls["n"] == 1  # No endless retry on AUTH_ERROR!

    # Next request must be blocked immediately by circuit breaker
    resp2 = gw.generate_text(AIRequest(provider="mock", prompt="Hello again"))
    assert resp2.error_category == AIErrorCategory.AUTH_ERROR
    assert calls["n"] == 1


def test_gateway_schema_validation_rejection_and_tool_calls(quota_env):
    qm = PersistentQuotaManager(session_factory=quota_env)

    def bad_json_handler(req, structured, with_tools):
        if with_tools:
            return AIResponse(
                provider="mock",
                model="mock-model",
                agent_role=req.agent_role,
                request_id=req.request_id,
                task_type=req.task_type,
                tool_calls=[AIToolCall(name="search_knowledge_graph", arguments={"query": "GaN"})],
                status="OK",
            )
        return AIResponse(
            provider="mock",
            model="mock-model",
            agent_role=req.agent_role,
            request_id=req.request_id,
            task_type=req.task_type,
            text="{not valid json",
            status="OK",
        )

    gw = CentralAIGateway(quota=qm, adapters={"mock": MockAIProviderAdapter(handler=bad_json_handler)}, bypass_live_guard_for_mock=True)
    bad_resp = gw.generate_structured(AIRequest(provider="mock", prompt="Extract", response_schema=SampleSchema))
    assert bad_resp.status == "ERROR"
    assert bad_resp.error_category == AIErrorCategory.SCHEMA_VALIDATION_ERROR

    tool_resp = gw.generate_with_tools(AIRequest(provider="mock", prompt="Search GaN"))
    assert tool_resp.status == "OK"
    assert tool_resp.tool_calls[0].name == "search_knowledge_graph"


def test_persistent_quota_atomic_concurrency_and_restart_recovery(quota_env, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "GROQ_REQUESTS_PER_MINUTE", 5)
    monkeypatch.setattr(config.settings, "GROQ_REQUESTS_PER_DAY", 10)
    monkeypatch.setattr(config.settings, "API_QUOTA_SAFETY_RESERVE_PERCENT", 20)  # effective RPM cap = 4

    qm1 = PersistentQuotaManager(session_factory=quota_env)

    def try_reserve(i):
        return qm1.check_and_reserve(
            provider="groq",
            model="openai/gpt-oss-120b",
            agent_role=f"worker_{i}",
            task_type="EXTRACTION",
            estimated_input_tokens=100,
            reserved_output_tokens=100,
        )[0]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(try_reserve, range(8)))

    assert sum(1 for r in results if r) == 4  # Atomic enforcement of effective cap = 4!

    # Simulate restart by instantiating a brand new PersistentQuotaManager pointing to same DB
    qm2 = PersistentQuotaManager(session_factory=quota_env)
    status = qm2.get_provider_status("groq")
    assert status["usage_estimates"]["requests_last_24h"] == 4
    allowed_after_restart, _, info = qm2.check_and_reserve(
        provider="groq",
        model="openai/gpt-oss-120b",
        agent_role="post_restart_worker",
        task_type="EXTRACTION",
        estimated_input_tokens=100,
        reserved_output_tokens=100,
    )
    assert allowed_after_restart is False
    assert info["reason"] == "RPM_LIMIT"


def test_groq_failed_generation_salvages_predicate_synonyms(monkeypatch):
    from app.agents.knowledge_extractor import CompactDocumentExtractionResult

    adapter = GroqProviderAdapter(api_key="")
    failed_json = (
        '{"entities":['
        '{"name":"SiC MOSFET","layer":"Layer 3: Component","description":"Switch","evidence_passage":"SiC MOSFET reduces switching loss.","properties":[]},'
        '{"name":"switching loss","layer":"Layer 5: Physical/Chemical Principle","description":"Loss","evidence_passage":"SiC MOSFET reduces switching loss.","properties":[]}'
        '],"relationships":['
        '{"source_entity":"SiC MOSFET","target_entity":"switching loss","predicate":"reduces","explanation":"Lowers switching loss.","evidence_passage":"SiC MOSFET reduces switching loss."}'
        '],"mathematical_models":[]}'
    )

    def create(**kwargs):
        err = RuntimeError("Error code: 400 - jsonschema validation failed")
        err.status_code = 400
        err.body = {
            "error": {
                "code": "json_validate_failed",
                "message": "Generated JSON does not match the expected schema",
                "failed_generation": failed_json,
            }
        }
        raise err

    monkeypatch.setattr(adapter, "_client", SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(with_raw_response=SimpleNamespace(create=create))
    )))
    response = adapter.generate_structured(AIRequest(
        provider="groq", model="openai/gpt-oss-20b", prompt="Extract",
        response_schema=CompactDocumentExtractionResult,
    ))
    assert response.status == "OK"
    assert response.parsed_json["relationships"][0]["predicate"] == "influences"


def test_groq_tpm_cap_paces_and_retries_before_ollama(monkeypatch):
    from app.core import config
    from app.agents.knowledge_extractor import knowledge_extraction_agent
    from app.models.database import DocumentRecord
    from app.ai import quota_manager as _qm  # noqa: F401

    monkeypatch.setattr(config.settings, "GROQ_LIGHT_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(config.settings, "OLLAMA_PRIMARY_MODEL", "qwen3:4b")
    monkeypatch.setattr(config.settings, "OLLAMA_ENABLED", True)
    sleeps = []
    monkeypatch.setattr("app.agents.knowledge_extractor.time.sleep", lambda s: sleeps.append(s))

    calls = []

    def generate(request):
        calls.append((request.provider, request.model))
        if len(calls) == 1:
            return AIResponse(
                provider="groq", model="openai/gpt-oss-20b", agent_role=request.agent_role,
                request_id=request.request_id, task_type=request.task_type,
                status="ERROR", error_category=AIErrorCategory.QUOTA_EXHAUSTED,
                error_message="groq:FORGER TPM cap reached (3100+2500>4800 effective).",
                retry_after_seconds=12.0,
            )
        return AIResponse(
            provider=request.provider, model=request.model, agent_role=request.agent_role,
            request_id=request.request_id, task_type=request.task_type,
            status="OK", parsed_json={"entities": [], "relationships": [], "mathematical_models": []},
        )

    res, meta = knowledge_extraction_agent.extract_for_document(
        DocumentRecord(id="tpm-doc", title="TPM pacing test", source_category="category1_papers", extracted_text_preview="SiC MOSFET reduces switching loss in inverters."),
        gateway=SimpleNamespace(generate_structured=generate),
        provider="groq",
    )
    assert res is not None
    assert calls == [("groq", "openai/gpt-oss-20b"), ("groq", "openai/gpt-oss-20b")]
    assert len(sleeps) == 1 and sleeps[0] == 12.5
    assert meta["provider"] == "groq"

