"""Global pytest isolation fixtures: ensure default test suite never hits production DB/AI."""

import os
import tempfile
from pathlib import Path

_TEST_DB = Path(tempfile.gettempdir()) / "chainreaction_pytest_isolated.db"
os.environ["DATABASE_BACKEND"] = "sqlite"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["SUPABASE_TEMP_STORAGE_ENABLED"] = "false"

import pytest
from app.core import config


@pytest.fixture(autouse=True)
def _force_offline_ai_in_tests(monkeypatch):
    """Guarantee default tests stay fail-closed/offline regardless of user .env settings."""
    monkeypatch.setattr(config.settings, "LIVE_AI_ENABLED", False)
    monkeypatch.setattr(config.settings, "FREE_TIER_CONFIRMED", False)
    monkeypatch.setattr(config.settings, "GEMINI_CHAT_FREE_TIER_CONFIRMED", False)
    monkeypatch.setattr(config.settings, "GEMINI_FORGER_FREE_TIER_CONFIRMED", False)
    monkeypatch.setattr(config.settings, "OLLAMA_ENABLED", False)
    monkeypatch.setattr(config.settings, "CONVERSATIONAL_AGENT_PROVIDER", "gemini")
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENT_PROVIDER", "gemini")
    monkeypatch.setattr(config.settings, "BACKGROUND_AGENTS_ENABLED", False)
    monkeypatch.setattr(config.settings, "BACKGROUND_AUTO_START", False)
