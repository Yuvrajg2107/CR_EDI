"""Application Configuration and Settings Management."""

import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "ChainReaction of Innovation Platform"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Gemini Configuration
    GEMINI_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash", validation_alias="GEMINI_MODEL")
    GEMINI_MAX_RETRIES: int = 3
    GEMINI_REQUEST_TIMEOUT_SECONDS: int = 45
    GEMINI_DAILY_QUOTA_LIMIT: int = 1500  # Free tier request ceiling
    
    # Relational Database
    DATABASE_URL: str = Field(default=f"sqlite:///{BASE_DIR / 'chainreaction.db'}", validation_alias="DATABASE_URL")
    
    # Graph Database
    NEO4J_URI: str = Field(default="bolt://localhost:7687", validation_alias="NEO4J_URI")
    NEO4J_USERNAME: str = Field(default="neo4j", validation_alias="NEO4J_USERNAME")
    NEO4J_PASSWORD: str = Field(default="password", validation_alias="NEO4J_PASSWORD")
    NEO4J_ENABLED: bool = Field(default=False, validation_alias="NEO4J_ENABLED")
    
    # Storage Paths
    DOCUMENT_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "documents"), validation_alias="DOCUMENT_STORAGE_PATH")
    CACHE_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "cache"), validation_alias="CACHE_STORAGE_PATH")
    
    # Limits and Etiquette
    MAX_DOWNLOAD_SIZE_BYTES: int = 25 * 1024 * 1024  # 25 MB max document size
    DEFAULT_SEARCH_DEPTH: int = 2
    DEFAULT_MAX_RESULTS_PER_SOURCE: int = 10
    DEFAULT_MAX_DOWNLOADS: int = 5
    HTTP_USER_AGENT: str = "ChainReactionInnovationBot/1.0 (Public Engineering Knowledge Discovery; contact@chainreaction.org)"
    HTTP_REQUEST_TIMEOUT_SECONDS: int = 25
    SOURCE_RATE_LIMIT_DELAY_SECONDS: float = 1.0
    
    # Background Workers
    MAX_WORKER_CONCURRENCY: int = 4
    
    # Server Host / Port
    HOST: str = "127.0.0.1"
    PORT: int = 8000


settings = Settings()

# Ensure directories exist
os.makedirs(settings.DOCUMENT_STORAGE_PATH, exist_ok=True)
os.makedirs(settings.CACHE_STORAGE_PATH, exist_ok=True)


def get_masked_key(key: Optional[str]) -> str:
    """Mask sensitive API keys for display."""
    if not key or len(key) < 8:
        return "[NOT SET]"
    return f"{key[:4]}...{key[-4:]}"
