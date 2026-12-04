"""Isolated Mock AI Provider Adapter exclusively for automated tests."""

import json
from typing import Any, Callable, Dict, List, Optional
from app.ai.adapters.base import BaseAIProviderAdapter
from app.ai.schemas import AIErrorCategory, AIRequest, AIResponse, ModelCapability


class MockAIProviderAdapter(BaseAIProviderAdapter):
    """Programmable mock adapter for zero-token unit and integration testing."""

    provider_name = "mock"

    def __init__(
        self,
        handler: Optional[Callable[[AIRequest, bool, bool], AIResponse]] = None,
        configured: bool = True,
    ):
        self._handler = handler
        self._configured = configured
        self.calls: List[AIRequest] = []

    def is_configured(self) -> bool:
        return self._configured

    def get_model_capabilities(self, model: str) -> ModelCapability:
        return ModelCapability(provider=self.provider_name, model=model)

    def _run(self, request: AIRequest, structured: bool, with_tools: bool) -> AIResponse:
        self.calls.append(request)
        model = request.model or "mock-model"
        if self._handler is not None:
            resp = self._handler(request, structured, with_tools)
            if structured and resp.status == "OK" and request.response_schema is not None:
                try:
                    payload = resp.parsed_json if resp.parsed_json is not None else self.extract_json_payload(resp.text or "{}")
                    validated = request.response_schema(**payload)
                    resp.parsed_json = validated.model_dump()
                except Exception as exc:
                    resp.status = "ERROR"
                    resp.error_category = AIErrorCategory.SCHEMA_VALIDATION_ERROR
                    resp.error_message = f"Mock schema validation failed: {exc}"
            return resp

        if structured:
            default_payload = {"status": "ok"}
            if request.response_schema is not None:
                try:
                    validated = request.response_schema(**default_payload)
                    default_payload = validated.model_dump()
                except Exception as exc:
                    return AIResponse(
                        provider=self.provider_name,
                        model=model,
                        agent_role=request.agent_role,
                        job_id=request.job_id,
                        request_id=request.request_id,
                        task_type=request.task_type,
                        status="ERROR",
                        error_category=AIErrorCategory.SCHEMA_VALIDATION_ERROR,
                        error_message=str(exc),
                    )
            return AIResponse(
                provider=self.provider_name,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                text=json.dumps(default_payload),
                parsed_json=default_payload,
                actual_input_tokens=20,
                actual_output_tokens=15,
                status="OK",
            )

        return AIResponse(
            provider=self.provider_name,
            model=model,
            agent_role=request.agent_role,
            job_id=request.job_id,
            request_id=request.request_id,
            task_type=request.task_type,
            text="Mock response",
            actual_input_tokens=15,
            actual_output_tokens=10,
            status="OK",
        )

    def generate_text(self, request: AIRequest) -> AIResponse:
        return self._run(request, structured=False, with_tools=False)

    def generate_structured(self, request: AIRequest) -> AIResponse:
        return self._run(request, structured=True, with_tools=False)

    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        return self._run(request, structured=False, with_tools=True)

    def health_check(self) -> Dict[str, Any]:
        return {"provider": self.provider_name, "configured": self._configured, "calls": len(self.calls)}

