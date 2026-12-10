from types import SimpleNamespace

from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.ai.schemas import AIErrorCategory, AIResponse
from app.models.database import DocumentRecord


def test_cloud_quota_and_offline_ollama_defer_until_local_recovery(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(settings, "OLLAMA_PRIMARY_MODEL", "qwen3:4b")
    monkeypatch.setattr(settings, "OLLAMA_LIGHT_MODEL", "qwen2.5:1.5b")
    calls = []

    def generate(req):
        calls.append((req.provider, req.model))
        cloud = req.provider == "groq"
        return AIResponse(
            provider=req.provider, model=req.model, workload=req.workload, agent_role=req.agent_role,
            request_id=req.request_id, task_type=req.task_type, status="DEFERRED_QUOTA" if cloud else "ERROR",
            error_category=AIErrorCategory.QUOTA_EXHAUSTED if cloud else AIErrorCategory.NETWORK_ERROR,
            error_message="Daily budget reached" if cloud else "Local model server offline",
        )

    doc = DocumentRecord(id="example-document", title="Example source", extraction_status="PENDING")
    monkeypatch.setattr(knowledge_extraction_agent, "_load_document_text",
                        lambda _: ("The pump supplies water during irrigation.", "full_text"))
    result, meta = knowledge_extraction_agent.extract_for_document(
        doc, gateway=SimpleNamespace(generate_structured=generate), provider="groq", model="cloud-example",
    )
    assert result is None
    assert calls == [("groq", "cloud-example"), ("ollama", "qwen3:4b"), ("ollama", "qwen2.5:1.5b")]
    assert (meta["status"], meta["provider"], meta["retry_after_seconds"]) == ("DEFERRED_QUOTA", "ollama", 120)

def test_inference_lock_uses_os_ownership_after_restart(tmp_path):
    from app.ai.inference_scheduler import SharedInferenceScheduler

    lock_path = tmp_path / "inference.lock"
    lock_path.write_text("123456", encoding="utf-8")
    first = SharedInferenceScheduler(lock_path)
    second = SharedInferenceScheduler(lock_path)
    with first.acquire(timeout_s=0.2):
        assert second._acquire_file_lock(0.05) is None
    with second.acquire(timeout_s=0.2):
        assert lock_path.exists()
