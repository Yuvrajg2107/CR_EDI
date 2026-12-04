"""Isolated Tests for FastAPI REST Endpoints, Startup with Blank Keys, and Persistent Job Queue."""

import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.session import get_db, init_db
from app.jobs.queue import PersistentJobQueue
from app.main import app


@pytest.fixture(scope="module")
def isolated_client(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("api_test")
    db_file = tmp_dir / "api_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    init_db(eng)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_get_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c, TestSession
    app.dependency_overrides.clear()
    eng.dispose()


def test_api_overview(isolated_client):
    client, _ = isolated_client
    response = client.get("/api/v1/overview")
    assert response.status_code == 200
    data = response.json()
    assert "sources" in data
    assert "documents" in data
    assert "extracted_knowledge" in data
    assert "knowledge_graph" in data
    assert data["sources"]["total_adapters"] >= 12


def test_api_list_sources(isolated_client):
    client, _ = isolated_client
    response = client.get("/api/v1/sources")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 12
    assert any(a["name"] == "OpenAlex" for a in data["adapters"])
    assert any(a["name"] == "USPTO PatentsView" for a in data["adapters"])
    assert any(a["name"] == "NASA NTRS" for a in data["adapters"])


def test_api_discovery_plan(isolated_client):
    client, _ = isolated_client
    response = client.post("/api/v1/discovery/plan?query=Solid State Battery LiFePO4")
    assert response.status_code == 200
    plan = response.json()
    assert plan["original_query"] == "Solid State Battery LiFePO4"
    assert len(plan["primary_search_terms"]) >= 1


def test_api_graph_subgraph(isolated_client):
    client, _ = isolated_client
    response = client.get("/api/v1/graph/subgraph")
    assert response.status_code == 200
    data = response.json()
    assert "nodes" in data
    assert "edges" in data
    assert data["stats"]["total_nodes"] >= 10


def test_api_forward_reasoning(isolated_client):
    client, _ = isolated_client
    response = client.post("/api/v1/reasoning/forward?starting_entity=Gallium Nitride&property_change=higher bandgap")
    assert response.status_code == 200
    data = response.json()
    assert data["starting_entity"] == "Gallium Nitride"
    assert "product_performance_impacts" in data


def test_api_backward_reasoning(isolated_client):
    client, _ = isolated_client
    response = client.post("/api/v1/reasoning/backward?product_name=LED Television&limitation=Joule heating")
    assert response.status_code == 200
    data = response.json()
    assert "LED Television" in data["target_product_limitation"]


def test_api_innovation_opportunities(isolated_client):
    client, _ = isolated_client
    response = client.get("/api/v1/innovation/opportunities")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1


def test_api_quotas_and_agents_endpoints(isolated_client):
    client, _ = isolated_client
    q_res = client.get("/api/v1/ai/quotas")
    assert q_res.status_code == 200
    assert "diagnostics" in q_res.json()

    a_res = client.get("/api/v1/agents/status")
    assert a_res.status_code == 200
    assert "orchestrator" in a_res.json()

    # Smoke test must fail-closed when LIVE_AI_ENABLED is false
    s_res = client.post("/api/v1/ai/smoke-test?provider=groq")
    assert s_res.status_code == 400


def test_job_queue_execution_isolated(isolated_client):
    _, TestSession = isolated_client
    q = PersistentJobQueue(max_workers=2, session_factory=TestSession)

    def dummy_worker(job_id, db, progress):
        progress(50, "Halfway done", stage="RUNNING")
        time.sleep(0.05)
        progress(100, "Finished", stage="COMPLETED")

    job_id = q.submit_job(
        job_type="TEST_TASK",
        query="Isolated test query",
        worker_func=dummy_worker,
        dedup_key="isolated-dedup-1",
    )
    # Duplicate dedup_key returns same ID
    dup_id = q.submit_job(
        job_type="TEST_TASK",
        query="Isolated test query",
        worker_func=dummy_worker,
        dedup_key="isolated-dedup-1",
    )
    assert dup_id == job_id
    time.sleep(0.3)
    status = q.get_job_status(job_id)
    assert status is not None
    assert status["status"] in ["RUNNING", "COMPLETED"]
    q.shutdown(wait=True)


def test_universal_discovery_search_and_ui_regression(isolated_client, monkeypatch):
    client, _ = isolated_client
    from app.api import routes as api_routes
    # Avoid hitting external network in unit test
    monkeypatch.setattr(api_routes.job_queue, "submit_job", lambda **kw: "test-ev-job-1")

    # Empty query must fail cleanly with 400
    bad = client.post("/api/v1/discovery/search?query=%20%20%20&max_results=1")
    assert bad.status_code == 400

    res = client.post("/api/v1/discovery/search?query=Electric+Vehicle&max_results=1&categories=category1_papers")
    assert res.status_code == 200
    body = res.json()
    assert body["job_id"] == "test-ev-job-1"
    assert body["priority"] == 1
    assert body["query"] == "Electric Vehicle"

    ss = client.get("/api/v1/discovery/stage-summary")
    assert ss.status_code == 200
    assert "documents_discovered" in ss.json()

    # Verify UI HTML keeps status card above stage summary and includes error banner
    html_res = client.get("/")
    assert html_res.status_code == 200
    html = html_res.text
    assert 'id="btn-start-discovery"' in html
    assert 'id="discovery-error-banner"' in html
    assert html.index('id="discovery-status-card"') < html.index('id="discovery-stage-summary"')
