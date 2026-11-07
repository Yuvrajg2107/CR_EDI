"""Tests for FastAPI REST endpoints and persistent background job processing."""

import pytest
import time
from fastapi.testclient import TestClient
from app.main import app
from app.database.session import init_db
from app.jobs.queue import job_queue

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    init_db()


def test_api_overview():
    response = client.get("/api/v1/overview")
    assert response.status_code == 200
    data = response.json()
    assert "sources" in data
    assert "documents" in data
    assert "extracted_knowledge" in data
    assert "knowledge_graph" in data
    assert data["sources"]["total_adapters"] >= 12


def test_api_list_sources():
    response = client.get("/api/v1/sources")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 12
    assert any(a["name"] == "OpenAlex" for a in data["adapters"])
    assert any(a["name"] == "USPTO PatentsView" for a in data["adapters"])
    assert any(a["name"] == "NASA NTRS" for a in data["adapters"])


def test_api_discovery_plan():
    response = client.post("/api/v1/discovery/plan?query=Solid State Battery LiFePO4")
    assert response.status_code == 200
    plan = response.json()
    assert plan["original_query"] == "Solid State Battery LiFePO4"
    assert len(plan["primary_search_terms"]) >= 1


def test_api_graph_subgraph():
    response = client.get("/api/v1/graph/subgraph")
    assert response.status_code == 200
    data = response.json()
    assert "nodes" in data
    assert "edges" in data
    assert "stats" in data


def test_api_forward_reasoning():
    response = client.post("/api/v1/reasoning/forward?starting_entity=Gallium Nitride&property_change=higher bandgap")
    assert response.status_code == 200
    data = response.json()
    assert data["starting_entity"] == "Gallium Nitride"
    assert "product_performance_impacts" in data


def test_api_backward_reasoning():
    response = client.post("/api/v1/reasoning/backward?product_name=LED Television&limitation=Joule heating")
    assert response.status_code == 200
    data = response.json()
    assert "LED Television" in data["target_product_limitation"]


def test_api_innovation_opportunities():
    response = client.get("/api/v1/innovation/opportunities")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1


def test_job_queue_execution():
    def dummy_worker(job_id, db, progress):
        progress(50, "Halfway done")
        time.sleep(0.05)
        progress(100, "Finished")

    job_id = job_queue.submit_job(
        job_type="TEST_TASK",
        query="Test query",
        worker_func=dummy_worker
    )
    assert job_id is not None
    time.sleep(0.3)
    status = job_queue.get_job_status(job_id)
    assert status is not None
    assert status["status"] in ["RUNNING", "COMPLETED"]
