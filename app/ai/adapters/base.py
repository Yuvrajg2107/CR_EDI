"""Abstract Base Adapter for AI Providers."""

from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple, Optional
from app.ai.schemas import AIErrorCategory, AIRequest, AIResponse, ModelCapability


class BaseAIProviderAdapter(ABC):
    """Provider-independent contract implemented by Gemini, Groq, and Mock adapters."""

    provider_name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when SDK client and key are initialized."""

    @abstractmethod
    def get_model_capabilities(self, model: str) -> ModelCapability:
        """Return capability profile for the specified model."""

    @abstractmethod
    def generate_text(self, request: AIRequest) -> AIResponse:
        """Generate a plain text response."""

    @abstractmethod
    def generate_structured(self, request: AIRequest) -> AIResponse:
        """Generate and parse structured JSON conforming to request.response_schema."""

    @abstractmethod
    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        """Generate text or tool calls given request.tools."""

    @abstractmethod
    def health_check(self) -> Dict[str, Any]:
        """Return non-secret provider readiness and SDK diagnostics."""

    @staticmethod
    def extract_json_payload(raw_text: str) -> Dict[str, Any]:
        """Safely strip markdown fences and parse JSON object."""
        import json
        text = (raw_text or "").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return json.loads(text)

    @staticmethod
    def classify_exception(exc: Exception) -> Tuple[AIErrorCategory, str, Optional[float]]:
        """Normalize SDK/HTTP exceptions into AIErrorCategory, safe message, and retry_after."""
        msg = str(exc)
        low = msg.lower()
        status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)

        if status_code in (401, 403) or "api key" in low and ("invalid" in low or "unauthorized" in low or "permission" in low):
            return AIErrorCategory.AUTH_ERROR, f"Authentication/permission error: {msg[:300]}", None
        if status_code == 404 or ("model" in low and ("not found" in low or "does not exist" in low or "unsupported" in low)):
            return AIErrorCategory.MODEL_UNAVAILABLE, f"Model unavailable: {msg[:300]}", None
        if status_code == 429 or "rate limit" in low or "quota" in low or "resource_exhausted" in low or "429" in low:
            return AIErrorCategory.RATE_LIMITED, f"Rate limit / quota response: {msg[:300]}", 30.0
        if "timeout" in low or "timed out" in low:
            return AIErrorCategory.TIMEOUT, f"Request timed out: {msg[:300]}", 5.0
        if "connect" in low or "network" in low or "dns" in low or "name resolution" in low:
            return AIErrorCategory.NETWORK_ERROR, f"Network error: {msg[:300]}", 10.0
        return AIErrorCategory.UNKNOWN, f"Provider error: {msg[:300]}", None

