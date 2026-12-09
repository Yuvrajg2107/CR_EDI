"""Phase 26: Isolated tests for Ollama adapter, OCI preflight/recovery, Google Drive API, and Safe Cleanup."""

import json
from pathlib import Path
from types import SimpleNamespace
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.schemas import AIErrorCategory, AIRequest, AITaskType
from app.core import config
from app.database.session import init_db
from app.models.database import DocumentRecord, EvidenceRecordModel, ExtractedEntityModel, ProcessingJobModel
from app.providers.ollama_client import OllamaProviderAdapter
from app.storage.cleanup_manager import SafeCleanupManager
from infrastructure.preflight import validate_free_tier_plan
from infrastructure.provision import provision_vm
from infrastructure.recover import evaluate_and_recover


@pytest.fixture
def cloud_db(tmp_path):
    db_path = tmp_path / "cloud_test.db"
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    init_db(eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    yield Session
    eng.dispose()


def test_ollama_adapter_structured_malformed_and_loopback_guard(monkeypatch):
    monkeypatch.setattr(config.settings, "OLLAMA_ENABLED", True)
    monkeypatch.setattr(config.settings, "OLLAMA_ALLOW_CLOUD_MODELS", False)
    monkeypatch.setattr(config.settings, "OLLAMA_BASE_URL", "https://remote-ollama.example.com")
    blocked = OllamaProviderAdapter()
    assert blocked.is_configured() is False

    monkeypatch.setattr(config.settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})
        body = json.loads(request.content.decode("utf-8"))
        if "malformed" in body["messages"][-1]["content"]:
            return httpx.Response(200, json={"message": {"content": "not json"}, "prompt_eval_count": 10, "eval_count": 5})
        return httpx.Response(200, json={"message": {"content": '{"entity": "GaN"}'}, "prompt_eval_count": 20, "eval_count": 12})

    adapter = OllamaProviderAdapter(transport=httpx.MockTransport(handler))
    assert adapter.is_configured() is True
    assert adapter.health_check()["healthy"] is True

    ok_resp = adapter.invoke(
        AIRequest(provider="ollama", workload="FORGER", model="qwen3:4b", agent_role="extractor", task_type=AITaskType.EXTRACTION, prompt="Extract GaN"),
        structured=True,
    )
    assert ok_resp.status == "OK"
    assert ok_resp.parsed_json == {"entity": "GaN"}

    bad_resp = adapter.invoke(
        AIRequest(provider="ollama", workload="FORGER", model="qwen3:4b", agent_role="extractor", task_type=AITaskType.EXTRACTION, prompt="malformed"),
        structured=True,
    )
    assert bad_resp.status == "ERROR"
    assert bad_resp.error_category == AIErrorCategory.INVALID_RESPONSE


def test_oci_preflight_capacity_retry_and_recovery(tmp_path, monkeypatch):
    cfg = json.loads((Path(__file__).resolve().parent.parent / "infrastructure" / "infrastructure_config.example.json").read_text(encoding="utf-8"))
    pf = validate_free_tier_plan(cfg)
    assert pf["eligible"] is True
    assert pf["projected_31d"]["ocpu_hours"] == 1488.0
    assert pf["projected_31d"]["gb_hours"] == 8928.0

    # Reject paid shape
    bad_cfg = json.loads(json.dumps(cfg))
    bad_cfg["vm"]["shape"] = "VM.Standard.E4.Flex"
    assert validate_free_tier_plan(bad_cfg)["eligible"] is False

    # Respect STOPPED desired_state in recovery
    assert evaluate_and_recover(cfg, "STOPPED")["action"] == "NONE"

    # Simulate OutOfHostCapacity across ADs with dry state file
    monkeypatch.setattr("infrastructure.provision.STATE_FILE", tmp_path / "state.json")
    cfg["compartment_id"] = "ocid1.compartment.oc1..fake"
    cfg["availability_domains"] = ["AD-1", "AD-2"]
    fake_clients = {
        "compute": SimpleNamespace(list_instances=lambda **kw: SimpleNamespace(data=[])),
        "identity": SimpleNamespace(list_availability_domains=lambda cid: SimpleNamespace(data=[])),
        "network": SimpleNamespace(),
        "launch_fn": lambda ad, c: (_ for _ in ()).throw(RuntimeError("OutOfHostCapacity")),
    }
    res = provision_vm(cfg, dry_run=False, confirm_free_tier=True, max_capacity_retries=1, oci_clients=fake_clients)
    assert res["status"] == "AWAITING_CLOUD_CAPACITY"


def test_safe_cleanup_manager_gates(cloud_db, tmp_path):
    doc_dir = config.BASE_DIR / "storage" / "documents"
    doc_dir.mkdir(parents=True, exist_ok=True)
    temp_file = doc_dir / "_pytest_cleanup_sample.txt"
    temp_file.write_text("sample", encoding="utf-8")

    try:
        with cloud_db() as db:
            doc = DocumentRecord(
                id="cleanup-doc-1",
                title="Cleanup Test",
                source_category="category1_papers",
                source_name="arXiv",
                file_path=str(temp_file),
                checksum="abc123",
                download_status="DOWNLOADED",
                processing_status="PROCESSED",
                extraction_status="PENDING",
                archive_status="TEMP_PENDING",
            )
            db.add(doc)
            db.commit()

            cm = SafeCleanupManager()
            res1 = cm.run_cleanup(db, dry_run=True)
            assert res1["eligible_count"] == 0
            assert temp_file.exists()

            # Add committed entity + evidence + source release -> eligible, dry_run keeps file
            ent = ExtractedEntityModel(
                id="ent-clean-1",
                document_id=doc.id,
                layer="Layer 4: Material",
                name="GaN",
                normalized_name="GaN",
            )
            db.add(ent)
            db.add(
                EvidenceRecordModel(
                    entity_id="ent-clean-1",
                    document_id=doc.id,
                    source_title="Cleanup Test",
                    supporting_passage="GaN sample",
                )
            )
            doc.extraction_status = "EXTRACTED"
            doc.source_review_released = True
            db.commit()
            res2 = cm.run_cleanup(db, dry_run=True)
            assert res2["eligible_count"] == 1
            assert res2["deleted_count"] == 0
            assert temp_file.exists()
    finally:
        if temp_file.exists():
            temp_file.unlink()
