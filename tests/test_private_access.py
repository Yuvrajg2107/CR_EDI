import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes import router
from app.core.access import enforce_access, validate_deployment
from app.core.config import settings
from app.database.session import get_db
from app.models.database import Base, ProcessingJobModel


def test_private_team_access_and_job_ownership(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "CHAINREACTION_ACCOUNTS", None)
    with pytest.raises(RuntimeError, match="CHAINREACTION_ACCOUNTS"):
        validate_deployment()

    member_secret = "member-private-test-password-123"
    operator_secret = "operator-private-test-password-321"
    monkeypatch.setattr(settings, "CHAINREACTION_ACCOUNTS", SecretStr(json.dumps({
        "team-member": {"role": "member", "password": member_secret},
        "reviewer": {"role": "operator", "password": operator_secret},
    })))
    app = FastAPI()
    app.include_router(router, prefix=settings.API_V1_STR)
    app.middleware("http")(enforce_access)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            ProcessingJobModel(id="owned", job_type="DISCOVERY_AND_EXTRACTION", query="owned fixture",
                input_refs_json='{"requested_by":"team-member"}'),
            ProcessingJobModel(id="private", job_type="DISCOVERY_AND_EXTRACTION", query="private fixture",
                input_refs_json='{"requested_by":"someone-else"}'),
        ])
        db.commit()

    def db_session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = db_session
    member = ("team-member", member_secret)
    operator = ("reviewer", operator_secret)
    with TestClient(app, base_url="https://workspace.example") as client:
        prefix = settings.API_V1_STR
        assert client.get(f"{prefix}/access").status_code == 401
        assert client.get(f"{prefix}/access", auth=member).json() == {"role": "member"}
        assert client.get(f"{prefix}/access", auth=operator).json() == {"role": "operator"}
        assert client.get(f"{prefix}/reviews/pending", auth=member).status_code == 403
        assert client.get(f"{prefix}/reviews/pending", auth=operator).status_code == 200
        assert client.get(f"{prefix}/jobs/owned", auth=member).json()["id"] == "owned"
        assert client.get(f"{prefix}/jobs/private", auth=member).status_code == 404
        assert client.get(f"{prefix}/development/status", auth=operator).status_code == 404
        denied = client.post(f"{prefix}/innovation/analyze", auth=member,
            headers={"Origin": "https://untrusted.example"}, json={"description": "Public example"})
        assert denied.status_code == 403
        assert client.post(f"{prefix}/innovation/analyze", auth=member,
            headers={"Origin": "https://workspace.example"}, json={"description": "Public example"}).status_code == 200
    engine.dispose()
