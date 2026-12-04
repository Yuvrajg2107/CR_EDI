"""Application Configuration and Fail-Closed Dual-Gemini Settings Management."""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


def _empty_str_to_none(v: Any) -> Any:
    if isinstance(v, str) and not v.strip():
        return None
    return v


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = Field(default="ChainReaction of Innovation", validation_alias="APP_NAME")
    PROJECT_NAME: str = "ChainReaction of Innovation Platform"
    APP_ENV: str = Field(default="development", validation_alias="APP_ENV")
    VERSION: str = "3.0.0"
    API_V1_STR: str = "/api/v1"
    HOST: str = Field(default="127.0.0.1", validation_alias="HOST")
    PORT: int = Field(default=8000, validation_alias="PORT")

    # --- Client A: Conversational Gemini (CHAT workload) ---
    GEMINI_CHAT_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_CHAT_API_KEY")
    GEMINI_CHAT_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_CHAT_MODEL")
    GEMINI_CHAT_ALTERNATIVE_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_CHAT_ALTERNATIVE_MODEL")
    GEMINI_CHAT_REQUEST_TIMEOUT_SECONDS: int = Field(default=60, validation_alias="GEMINI_CHAT_REQUEST_TIMEOUT_SECONDS")
    GEMINI_CHAT_MAX_RETRIES: int = Field(default=3, validation_alias="GEMINI_CHAT_MAX_RETRIES")
    GEMINI_CHAT_REQUESTS_PER_MINUTE: Optional[int] = Field(default=5, validation_alias="GEMINI_CHAT_REQUESTS_PER_MINUTE")
    GEMINI_CHAT_REQUESTS_PER_DAY: Optional[int] = Field(default=20, validation_alias="GEMINI_CHAT_REQUESTS_PER_DAY")
    GEMINI_CHAT_TOKENS_PER_MINUTE: Optional[int] = Field(default=250000, validation_alias="GEMINI_CHAT_TOKENS_PER_MINUTE")
    GEMINI_CHAT_TOKENS_PER_DAY: Optional[int] = Field(default=500000, validation_alias="GEMINI_CHAT_TOKENS_PER_DAY")
    GEMINI_CHAT_FREE_TIER_CONFIRMED: bool = Field(default=False, validation_alias="GEMINI_CHAT_FREE_TIER_CONFIRMED")

    # --- Client B: Forger Background Gemini (FORGER workload) ---
    GEMINI_FORGER_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_FORGER_API_KEY")
    GEMINI_FORGER_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_FORGER_MODEL")
    GEMINI_FORGER_ADVANCED_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_FORGER_ADVANCED_MODEL")
    GEMINI_FORGER_REQUEST_TIMEOUT_SECONDS: int = Field(default=90, validation_alias="GEMINI_FORGER_REQUEST_TIMEOUT_SECONDS")
    GEMINI_FORGER_MAX_RETRIES: int = Field(default=3, validation_alias="GEMINI_FORGER_MAX_RETRIES")
    GEMINI_FORGER_REQUESTS_PER_MINUTE: Optional[int] = Field(default=5, validation_alias="GEMINI_FORGER_REQUESTS_PER_MINUTE")
    GEMINI_FORGER_REQUESTS_PER_DAY: Optional[int] = Field(default=20, validation_alias="GEMINI_FORGER_REQUESTS_PER_DAY")
    GEMINI_FORGER_TOKENS_PER_MINUTE: Optional[int] = Field(default=250000, validation_alias="GEMINI_FORGER_TOKENS_PER_MINUTE")
    GEMINI_FORGER_TOKENS_PER_DAY: Optional[int] = Field(default=1000000, validation_alias="GEMINI_FORGER_TOKENS_PER_DAY")
    GEMINI_FORGER_FREE_TIER_CONFIRMED: bool = Field(default=False, validation_alias="GEMINI_FORGER_FREE_TIER_CONFIRMED")

    # Legacy Gemini fields (kept only for backward-compatibility/migration diagnostics; never auto-shared across workloads)
    GEMINI_API_KEY: Optional[str] = Field(default=None, validation_alias="GEMINI_API_KEY")
    GEMINI_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_MODEL")
    GEMINI_ALTERNATIVE_MODEL: str = Field(default="gemini-4-hydrogen", validation_alias="GEMINI_ALTERNATIVE_MODEL")
    GEMINI_REQUEST_TIMEOUT_SECONDS: int = Field(default=60, validation_alias="GEMINI_REQUEST_TIMEOUT_SECONDS")
    GEMINI_MAX_RETRIES: int = Field(default=3, validation_alias="GEMINI_MAX_RETRIES")
    GEMINI_REQUESTS_PER_MINUTE: Optional[int] = Field(default=None, validation_alias="GEMINI_REQUESTS_PER_MINUTE")
    GEMINI_REQUESTS_PER_DAY: Optional[int] = Field(default=None, validation_alias="GEMINI_REQUESTS_PER_DAY")
    GEMINI_TOKENS_PER_MINUTE: Optional[int] = Field(default=None, validation_alias="GEMINI_TOKENS_PER_MINUTE")
    GEMINI_TOKENS_PER_DAY: Optional[int] = Field(default=None, validation_alias="GEMINI_TOKENS_PER_DAY")
    GEMINI_DAILY_QUOTA_LIMIT: Optional[int] = Field(default=None, validation_alias="GEMINI_DAILY_QUOTA_LIMIT")

    # Legacy Groq fields (disabled as active provider; historical telemetry preserved)
    GROQ_ENABLED: bool = Field(default=False, validation_alias="GROQ_ENABLED")
    GROQ_API_KEY: Optional[str] = Field(default=None, validation_alias="GROQ_API_KEY")
    GROQ_MODEL: str = Field(default="openai/gpt-oss-120b", validation_alias="GROQ_MODEL")
    GROQ_LIGHT_MODEL: str = Field(default="openai/gpt-oss-20b", validation_alias="GROQ_LIGHT_MODEL")
    GROQ_REQUEST_TIMEOUT_SECONDS: int = Field(default=60, validation_alias="GROQ_REQUEST_TIMEOUT_SECONDS")
    GROQ_MAX_RETRIES: int = Field(default=3, validation_alias="GROQ_MAX_RETRIES")
    GROQ_REQUESTS_PER_MINUTE: Optional[int] = Field(default=20, validation_alias="GROQ_REQUESTS_PER_MINUTE")
    GROQ_REQUESTS_PER_DAY: Optional[int] = Field(default=800, validation_alias="GROQ_REQUESTS_PER_DAY")
    GROQ_TOKENS_PER_MINUTE: Optional[int] = Field(default=6000, validation_alias="GROQ_TOKENS_PER_MINUTE")
    GROQ_TOKENS_PER_DAY: Optional[int] = Field(default=160000, validation_alias="GROQ_TOKENS_PER_DAY")

    # Provider Assignment
    CONVERSATIONAL_AGENT_PROVIDER: str = Field(default="gemini", validation_alias="CONVERSATIONAL_AGENT_PROVIDER")
    BACKGROUND_AGENT_PROVIDER: str = Field(default="gemini", validation_alias="BACKGROUND_AGENT_PROVIDER")

    # Security and Expenditure (Fail-Closed Defaults)
    LIVE_AI_ENABLED: bool = Field(default=False, validation_alias="LIVE_AI_ENABLED")
    FREE_TIER_CONFIRMED: bool = Field(default=False, validation_alias="FREE_TIER_CONFIRMED")
    ALLOW_PAID_FALLBACK: bool = Field(default=False, validation_alias="ALLOW_PAID_FALLBACK")
    ENABLE_PROVIDER_HOSTED_SEARCH: bool = Field(default=False, validation_alias="ENABLE_PROVIDER_HOSTED_SEARCH")
    ENABLE_PROVIDER_HOSTED_CODE_EXECUTION: bool = Field(default=False, validation_alias="ENABLE_PROVIDER_HOSTED_CODE_EXECUTION")

    # Budget Management & Forger Request Allocation (out of 16 effective RPD)
    API_QUOTA_SAFETY_RESERVE_PERCENT: int = Field(default=20, validation_alias="API_QUOTA_SAFETY_RESERVE_PERCENT")
    MAX_AI_TOOL_ITERATIONS: int = Field(default=6, validation_alias="MAX_AI_TOOL_ITERATIONS")
    FORGER_BUDGET_PLANNING_RPD: int = Field(default=3, validation_alias="FORGER_BUDGET_PLANNING_RPD")
    FORGER_BUDGET_EXTRACTION_RPD: int = Field(default=9, validation_alias="FORGER_BUDGET_EXTRACTION_RPD")
    FORGER_BUDGET_VALIDATION_RPD: int = Field(default=2, validation_alias="FORGER_BUDGET_VALIDATION_RPD")
    FORGER_BUDGET_EVALUATION_RPD: int = Field(default=2, validation_alias="FORGER_BUDGET_EVALUATION_RPD")

    # Background Workers & Continuous Research Scheduling
    BACKGROUND_AGENTS_ENABLED: bool = Field(default=False, validation_alias="BACKGROUND_AGENTS_ENABLED")
    BACKGROUND_AUTO_START: bool = Field(default=False, validation_alias="BACKGROUND_AUTO_START")
    BACKGROUND_WORKER_MODE: str = Field(default="embedded", validation_alias="BACKGROUND_WORKER_MODE")
    RESOURCE_AWARE_SCHEDULING: bool = Field(default=True, validation_alias="RESOURCE_AWARE_SCHEDULING")
    MAX_BACKGROUND_WORKERS: int = Field(default=2, validation_alias="MAX_BACKGROUND_WORKERS")
    MAX_CONCURRENT_AI_REQUESTS: int = Field(default=1, validation_alias="MAX_CONCURRENT_AI_REQUESTS")
    RESEARCH_INTERVAL_MINUTES: int = Field(default=30, validation_alias="RESEARCH_INTERVAL_MINUTES")
    MAX_RESEARCH_TASKS_PER_CYCLE: int = Field(default=3, validation_alias="MAX_RESEARCH_TASKS_PER_CYCLE")
    MAX_DOCUMENTS_PER_TASK: int = Field(default=3, validation_alias="MAX_DOCUMENTS_PER_TASK")
    MAX_DOCUMENTS_PER_DAY: int = Field(default=15, validation_alias="MAX_DOCUMENTS_PER_DAY")
    MAX_PENDING_DOCUMENTS: int = Field(default=50, validation_alias="MAX_PENDING_DOCUMENTS")
    MAX_WORKER_CONCURRENCY: int = Field(default=2, validation_alias="MAX_WORKER_CONCURRENCY")

    # Self-Hosted Ollama Inference (Oracle Cloud ARM64 Forger Runtime)
    OLLAMA_ENABLED: bool = Field(default=False, validation_alias="OLLAMA_ENABLED")
    OLLAMA_BASE_URL: str = Field(default="http://127.0.0.1:11434", validation_alias="OLLAMA_BASE_URL")
    OLLAMA_CHAT_MODEL: str = Field(default="qwen3:4b", validation_alias="OLLAMA_CHAT_MODEL")
    OLLAMA_PRIMARY_MODEL: str = Field(default="qwen3:4b", validation_alias="OLLAMA_PRIMARY_MODEL")
    OLLAMA_LIGHT_MODEL: str = Field(default="qwen2.5:1.5b", validation_alias="OLLAMA_LIGHT_MODEL")
    OLLAMA_CONTEXT_WINDOW: int = Field(default=4096, validation_alias="OLLAMA_CONTEXT_WINDOW")
    OLLAMA_MAX_CONCURRENT_REQUESTS: int = Field(default=1, validation_alias="OLLAMA_MAX_CONCURRENT_REQUESTS")
    OLLAMA_REQUEST_TIMEOUT_SECONDS: int = Field(default=600, validation_alias="OLLAMA_REQUEST_TIMEOUT_SECONDS")
    OLLAMA_ALLOW_CLOUD_MODELS: bool = Field(default=False, validation_alias="OLLAMA_ALLOW_CLOUD_MODELS")
    OLLAMA_ALLOW_COMMERCIAL_API_FALLBACK: bool = Field(default=False, validation_alias="OLLAMA_ALLOW_COMMERCIAL_API_FALLBACK")

    # Infrastructure Zero-Cost Policy
    ALLOW_PAID_INFRASTRUCTURE: bool = Field(default=False, validation_alias="ALLOW_PAID_INFRASTRUCTURE")
    INFRASTRUCTURE_AUTO_RECOVERY_ENABLED: bool = Field(default=False, validation_alias="INFRASTRUCTURE_AUTO_RECOVERY_ENABLED")

    # Relational Database (Keep local on E: drive)
    DATABASE_URL: str = Field(default=f"sqlite:///{BASE_DIR / 'chainreaction.db'}", validation_alias="DATABASE_URL")

    # Graph Database
    NEO4J_URI: str = Field(default="bolt://localhost:7687", validation_alias="NEO4J_URI")
    NEO4J_USERNAME: str = Field(default="neo4j", validation_alias="NEO4J_USERNAME")
    NEO4J_PASSWORD: str = Field(default="", validation_alias="NEO4J_PASSWORD")
    NEO4J_ENABLED: bool = Field(default=False, validation_alias="NEO4J_ENABLED")

    # Document & Cache Storage
    DOCUMENT_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "documents"), validation_alias="DOCUMENT_STORAGE_PATH")
    CACHE_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "cache"), validation_alias="CACHE_STORAGE_PATH")
    LOG_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "logs"), validation_alias="LOG_STORAGE_PATH")
    REPORT_STORAGE_PATH: str = Field(default=str(BASE_DIR / "storage" / "reports"), validation_alias="REPORT_STORAGE_PATH")
    MAX_LOCAL_CACHE_GB: float = Field(default=10.0, validation_alias="MAX_LOCAL_CACHE_GB")
    MAX_DOCUMENT_SIZE_MB: int = Field(default=50, validation_alias="MAX_DOCUMENT_SIZE_MB")
    PROJECT_STORAGE_BUDGET_GB: float = Field(default=50.0, validation_alias="PROJECT_STORAGE_BUDGET_GB")

    # Google Drive Archive (Desktop Sync on Windows or Drive API OAuth 2.0 on Cloud)
    GOOGLE_DRIVE_ARCHIVE_ENABLED: bool = Field(default=False, validation_alias="GOOGLE_DRIVE_ARCHIVE_ENABLED")
    GOOGLE_DRIVE_STORAGE_BACKEND: str = Field(default="desktop_sync", validation_alias="GOOGLE_DRIVE_STORAGE_BACKEND")
    GOOGLE_DRIVE_ARCHIVE_PATH: Optional[str] = Field(default=None, validation_alias="GOOGLE_DRIVE_ARCHIVE_PATH")
    GOOGLE_DRIVE_FOLDER_ID: Optional[str] = Field(default=None, validation_alias="GOOGLE_DRIVE_FOLDER_ID")
    GOOGLE_DRIVE_OAUTH_CREDENTIALS_PATH: Optional[str] = Field(default=None, validation_alias="GOOGLE_DRIVE_OAUTH_CREDENTIALS_PATH")
    GOOGLE_DRIVE_OAUTH_TOKEN_PATH: Optional[str] = Field(default=None, validation_alias="GOOGLE_DRIVE_OAUTH_TOKEN_PATH")
    GOOGLE_DRIVE_STORAGE_ENTITLEMENT_GB: float = Field(default=5000.0, validation_alias="GOOGLE_DRIVE_STORAGE_ENTITLEMENT_GB")
    ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD: bool = Field(default=False, validation_alias="ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD")

    # Database Backup
    DATABASE_BACKUP_ENABLED: bool = Field(default=True, validation_alias="DATABASE_BACKUP_ENABLED")
    DATABASE_BACKUP_INTERVAL_HOURS: int = Field(default=24, validation_alias="DATABASE_BACKUP_INTERVAL_HOURS")
    DATABASE_BACKUP_RETENTION_DAYS: int = Field(default=14, validation_alias="DATABASE_BACKUP_RETENTION_DAYS")
    DATABASE_BACKUP_PATH: str = Field(default=str(BASE_DIR / "backups" / "db"), validation_alias="DATABASE_BACKUP_PATH")

    # Validation & Scientific Integrity
    REQUIRE_HUMAN_APPROVAL: bool = Field(default=True, validation_alias="REQUIRE_HUMAN_APPROVAL")
    ALLOW_UNVERIFIED_GRAPH_WRITES: bool = Field(default=False, validation_alias="ALLOW_UNVERIFIED_GRAPH_WRITES")
    ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE: bool = Field(default=False, validation_alias="ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE")

    # Network & Source Etiquette
    DEFAULT_SEARCH_DEPTH: int = 2
    DEFAULT_MAX_RESULTS_PER_SOURCE: int = 10
    DEFAULT_MAX_DOWNLOADS: int = 5
    HTTP_USER_AGENT: str = "ChainReactionInnovationBot/3.0 (Academic Engineering Knowledge Discovery)"
    HTTP_REQUEST_TIMEOUT_SECONDS: int = 25
    SOURCE_RATE_LIMIT_DELAY_SECONDS: float = Field(default=1.0, validation_alias="SOURCE_RATE_LIMIT_DELAY_SECONDS")

    # Optional Source API Keys
    MATERIALS_PROJECT_API_KEY: Optional[str] = Field(default=None, validation_alias="MATERIALS_PROJECT_API_KEY")
    SEMANTIC_SCHOLAR_API_KEY: Optional[str] = Field(default=None, validation_alias="SEMANTIC_SCHOLAR_API_KEY")

    @field_validator(
        "GEMINI_CHAT_API_KEY",
        "GEMINI_FORGER_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "GOOGLE_DRIVE_ARCHIVE_PATH",
        "MATERIALS_PROJECT_API_KEY",
        "SEMANTIC_SCHOLAR_API_KEY",
        mode="before",
    )
    @classmethod
    def _clean_optional_str(cls, v: Any) -> Any:
        return _empty_str_to_none(v)

    @field_validator(
        "GEMINI_CHAT_REQUESTS_PER_MINUTE",
        "GEMINI_CHAT_REQUESTS_PER_DAY",
        "GEMINI_CHAT_TOKENS_PER_MINUTE",
        "GEMINI_CHAT_TOKENS_PER_DAY",
        "GEMINI_FORGER_REQUESTS_PER_MINUTE",
        "GEMINI_FORGER_REQUESTS_PER_DAY",
        "GEMINI_FORGER_TOKENS_PER_MINUTE",
        "GEMINI_FORGER_TOKENS_PER_DAY",
        "GEMINI_REQUESTS_PER_MINUTE",
        "GEMINI_REQUESTS_PER_DAY",
        "GEMINI_TOKENS_PER_MINUTE",
        "GEMINI_TOKENS_PER_DAY",
        "GEMINI_DAILY_QUOTA_LIMIT",
        "GROQ_REQUESTS_PER_MINUTE",
        "GROQ_REQUESTS_PER_DAY",
        "GROQ_TOKENS_PER_MINUTE",
        "GROQ_TOKENS_PER_DAY",
        mode="before",
    )
    @classmethod
    def _clean_optional_int(cls, v: Any) -> Any:
        return _empty_str_to_none(v)

    @property
    def MAX_DOWNLOAD_SIZE_BYTES(self) -> int:
        return max(1, int(self.MAX_DOCUMENT_SIZE_MB)) * 1024 * 1024

    def get_workload_quota_config(self, workload: str) -> Dict[str, Optional[int]]:
        w = workload.strip().upper()
        if w == "CHAT":
            return {
                "rpm": self.GEMINI_CHAT_REQUESTS_PER_MINUTE,
                "rpd": self.GEMINI_CHAT_REQUESTS_PER_DAY,
                "tpm": self.GEMINI_CHAT_TOKENS_PER_MINUTE,
                "tpd": self.GEMINI_CHAT_TOKENS_PER_DAY,
            }
        if w == "FORGER":
            return {
                "rpm": self.GEMINI_FORGER_REQUESTS_PER_MINUTE,
                "rpd": self.GEMINI_FORGER_REQUESTS_PER_DAY,
                "tpm": self.GEMINI_FORGER_TOKENS_PER_MINUTE,
                "tpd": self.GEMINI_FORGER_TOKENS_PER_DAY,
            }
        return {"rpm": None, "rpd": None, "tpm": None, "tpd": None}

    def get_provider_quota_config(self, provider: str, workload: Optional[str] = None) -> Dict[str, Optional[int]]:
        p = provider.strip().lower()
        if p in ("gemini_chat", "chat"):
            return self.get_workload_quota_config("CHAT")
        if p in ("gemini_forger", "forger"):
            return self.get_workload_quota_config("FORGER")
        if p == "gemini":
            if workload:
                return self.get_workload_quota_config(workload)
            return self.get_workload_quota_config("CHAT")
        if p == "groq":
            return {
                "rpm": self.GROQ_REQUESTS_PER_MINUTE,
                "rpd": self.GROQ_REQUESTS_PER_DAY,
                "tpm": self.GROQ_TOKENS_PER_MINUTE,
                "tpd": self.GROQ_TOKENS_PER_DAY,
            }
        return {"rpm": None, "rpd": None, "tpm": None, "tpd": None}

    def evaluate_ollama_readiness(self) -> Dict[str, Any]:
        blockers: List[str] = []
        if not self.OLLAMA_ENABLED:
            blockers.append("OLLAMA_ENABLED is false.")
        if not self.OLLAMA_ALLOW_CLOUD_MODELS and not (
            self.OLLAMA_BASE_URL.startswith("http://127.0.0.1") or self.OLLAMA_BASE_URL.startswith("http://localhost")
        ):
            blockers.append("OLLAMA_BASE_URL must be loopback (127.0.0.1/localhost) when OLLAMA_ALLOW_CLOUD_MODELS=false.")
        return {
            "workload": "FORGER",
            "provider": "ollama",
            "key_configured": True,
            "masked_key": "SELF_HOSTED",
            "free_tier_confirmed": True,
            "quota_configured": True,
            "quota_limits": {"rpm": None, "rpd": None, "tpm": None, "tpd": None},
            "live_eligible": len(blockers) == 0,
            "ready": len(blockers) == 0,
            "model": self.OLLAMA_PRIMARY_MODEL,
            "alternative_model": self.OLLAMA_LIGHT_MODEL,
            "blockers": blockers,
            "warnings": [],
        }

    def evaluate_workload_readiness(self, workload: str) -> Dict[str, Any]:
        """Fail-closed readiness check for CHAT or FORGER workload."""
        w = workload.strip().upper()
        if w == "CHAT" and self.CONVERSATIONAL_AGENT_PROVIDER.strip().lower() == "ollama":
            r = self.evaluate_ollama_readiness()
            r["workload"] = "CHAT"
            r["model"] = self.OLLAMA_CHAT_MODEL
            return r
        if w == "FORGER" and self.BACKGROUND_AGENT_PROVIDER.strip().lower() == "ollama":
            return self.evaluate_ollama_readiness()
        blockers: List[str] = []
        warnings: List[str] = []

        if w == "CHAT":
            api_key = self.GEMINI_CHAT_API_KEY
            model = self.GEMINI_CHAT_MODEL
            alt_model = self.GEMINI_CHAT_ALTERNATIVE_MODEL
            confirmed = bool(self.GEMINI_CHAT_FREE_TIER_CONFIRMED or self.FREE_TIER_CONFIRMED)
            key_var = "GEMINI_CHAT_API_KEY"
            confirm_var = "GEMINI_CHAT_FREE_TIER_CONFIRMED"
        elif w == "FORGER":
            api_key = self.GEMINI_FORGER_API_KEY
            model = self.GEMINI_FORGER_MODEL
            alt_model = self.GEMINI_FORGER_ADVANCED_MODEL
            confirmed = bool(self.GEMINI_FORGER_FREE_TIER_CONFIRMED or self.FREE_TIER_CONFIRMED)
            key_var = "GEMINI_FORGER_API_KEY"
            confirm_var = "GEMINI_FORGER_FREE_TIER_CONFIRMED"
        else:
            return {
                "workload": w,
                "provider": "gemini",
                "key_configured": False,
                "quota_configured": False,
                "live_eligible": False,
                "blockers": [f"Unknown workload '{workload}'."],
                "warnings": [],
            }

        key_set = bool(api_key and api_key.strip())
        if not key_set:
            blockers.append(f"{key_var} is not configured (legacy GEMINI_API_KEY is never auto-shared across workloads).")
        if not self.LIVE_AI_ENABLED:
            blockers.append("LIVE_AI_ENABLED is false (offline/safe mode active).")
        if not confirmed:
            blockers.append(f"{confirm_var} (and FREE_TIER_CONFIRMED) is false.")

        q = self.get_workload_quota_config(w)
        invalid_limits = [k for k, v in q.items() if v is not None and v <= 0]
        if invalid_limits:
            blockers.append(f"Invalid non-positive quota limits for {w}: {', '.join(invalid_limits)}.")

        quota_configured = bool(q["rpm"] and q["rpm"] > 0 and q["rpd"] and q["rpd"] > 0)
        if not quota_configured:
            blockers.append(f"Verified quota limits missing for {w} (require positive RPM and RPD).")

        if self.GEMINI_CHAT_API_KEY and self.GEMINI_FORGER_API_KEY and self.GEMINI_CHAT_API_KEY.strip() == self.GEMINI_FORGER_API_KEY.strip():
            warnings.append("CHAT and FORGER currently use identical API keys; if they share a Google Cloud project, combined provider limits apply.")

        if self.ALLOW_PAID_FALLBACK:
            warnings.append("ALLOW_PAID_FALLBACK is true; zero-cost policy requires ALLOW_PAID_FALLBACK=false.")

        warnings.append("Expenditure notice: Application caps cannot guarantee zero provider charges if a billing-enabled key is connected.")

        return {
            "workload": w,
            "provider": "gemini",
            "key_configured": key_set,
            "masked_key": get_masked_key(api_key),
            "free_tier_confirmed": confirmed,
            "quota_configured": quota_configured,
            "quota_limits": q,
            "live_eligible": len(blockers) == 0,
            "model": model,
            "alternative_model": alt_model,
            "blockers": blockers,
            "warnings": warnings,
        }

    def evaluate_provider_readiness(self, provider: str, workload: Optional[str] = None) -> Dict[str, Any]:
        """Backward-compatible readiness wrapper routing Ollama, Gemini workloads, and keeping Groq disabled."""
        p = provider.strip().lower()
        if p == "ollama":
            return self.evaluate_ollama_readiness()
        if p == "gemini_chat":
            return self.evaluate_workload_readiness("CHAT")
        if p == "gemini_forger":
            return self.evaluate_workload_readiness("FORGER")
        if p == "gemini":
            return self.evaluate_workload_readiness(workload or "CHAT")
        if p == "groq":
            return {
                "provider": "groq",
                "workload": "DISABLED",
                "key_configured": bool(self.GROQ_API_KEY and self.GROQ_API_KEY.strip()),
                "masked_key": get_masked_key(self.GROQ_API_KEY),
                "quota_configured": True,
                "quota_limits": self.get_provider_quota_config("groq"),
                "live_eligible": False,
                "model": self.GROQ_MODEL,
                "alternative_model": self.GROQ_LIGHT_MODEL,
                "blockers": ["Groq is disabled as an active provider (GROQ_ENABLED=false; migrated to Dual Gemini)."],
                "warnings": ["Historical Groq usage records are preserved in read-only telemetry."],
            }
        return {
            "provider": p,
            "key_configured": False,
            "quota_configured": False,
            "live_eligible": False,
            "blockers": [f"Unsupported provider '{provider}'."],
            "warnings": [],
        }

    def get_configuration_diagnostics(self) -> Dict[str, Any]:
        drive_path = self.GOOGLE_DRIVE_ARCHIVE_PATH
        drive_path_exists = bool(drive_path and Path(drive_path).exists())
        return {
            "app_name": self.APP_NAME,
            "app_env": self.APP_ENV,
            "version": self.VERSION,
            "host": self.HOST,
            "port": self.PORT,
            "live_ai_enabled": self.LIVE_AI_ENABLED,
            "free_tier_confirmed": self.FREE_TIER_CONFIRMED,
            "allow_paid_fallback": self.ALLOW_PAID_FALLBACK,
            "groq_enabled": self.GROQ_ENABLED,
            "conversational_provider": self.CONVERSATIONAL_AGENT_PROVIDER,
            "background_provider": self.BACKGROUND_AGENT_PROVIDER,
            "workloads": {
                "CHAT": self.evaluate_workload_readiness("CHAT"),
                "FORGER": self.evaluate_workload_readiness("FORGER"),
            },
            "legacy_migration": {
                "legacy_gemini_key_present": bool(self.GEMINI_API_KEY),
                "legacy_groq_key_present": bool(self.GROQ_API_KEY),
            },
            "background_workers": {
                "enabled": self.BACKGROUND_AGENTS_ENABLED,
                "auto_start": self.BACKGROUND_AUTO_START,
                "max_workers": self.MAX_BACKGROUND_WORKERS,
                "max_concurrent_ai_requests": self.MAX_CONCURRENT_AI_REQUESTS,
                "research_interval_minutes": self.RESEARCH_INTERVAL_MINUTES,
                "max_tasks_per_cycle": self.MAX_RESEARCH_TASKS_PER_CYCLE,
                "max_documents_per_task": self.MAX_DOCUMENTS_PER_TASK,
                "max_documents_per_day": self.MAX_DOCUMENTS_PER_DAY,
                "max_pending_documents": self.MAX_PENDING_DOCUMENTS,
            },
            "storage": {
                "document_storage_path": self.DOCUMENT_STORAGE_PATH,
                "cache_storage_path": self.CACHE_STORAGE_PATH,
                "project_storage_budget_gb": self.PROJECT_STORAGE_BUDGET_GB,
                "max_document_size_mb": self.MAX_DOCUMENT_SIZE_MB,
                "google_drive_archive_enabled": self.GOOGLE_DRIVE_ARCHIVE_ENABLED,
                "google_drive_path_configured": bool(drive_path),
                "google_drive_path_accessible": drive_path_exists,
                "archive_delete_local_after_upload": self.ARCHIVE_DELETE_LOCAL_AFTER_UPLOAD,
            },
            "validation": {
                "require_human_approval": self.REQUIRE_HUMAN_APPROVAL,
                "allow_unverified_graph_writes": self.ALLOW_UNVERIFIED_GRAPH_WRITES,
                "allow_heuristic_as_verified_knowledge": self.ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE,
            },
        }


settings = Settings()

for _dir in [
    settings.DOCUMENT_STORAGE_PATH,
    settings.CACHE_STORAGE_PATH,
    settings.LOG_STORAGE_PATH,
    settings.REPORT_STORAGE_PATH,
    settings.DATABASE_BACKUP_PATH,
]:
    os.makedirs(_dir, exist_ok=True)


def get_masked_key(key: Optional[str]) -> str:
    """Mask sensitive API keys for display."""
    if not key or len(key.strip()) < 8:
        return "[NOT SET]"
    k = key.strip()
    return f"{k[:4]}...{k[-4:]}"
