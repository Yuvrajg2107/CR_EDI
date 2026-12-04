"""Google Gemini Provider Adapter with Explicit Per-Workload Client Isolation."""

import time
from typing import Any, Dict, List, Optional
from app.ai.adapters.base import BaseAIProviderAdapter
from app.ai.schemas import (
    AIErrorCategory,
    AIRequest,
    AIResponse,
    AIToolCall,
    ModelCapability,
)
from app.core.config import get_masked_key, settings
from app.core.logging_config import logger


class GeminiProviderAdapter(BaseAIProviderAdapter):
    """
    Independent Gemini client adapter using the official google-genai SDK.
    Each instance holds its own isolated genai.Client(api_key=...) bound to
    either the CHAT or FORGER workload—never sharing credentials or global env state.
    """

    provider_name = "gemini"

    def __init__(
        self,
        api_key: Optional[str] = None,
        workload: str = "CHAT",
        default_model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        self.workload = workload.strip().upper()
        self.api_key = api_key
        self.default_model = default_model or (
            settings.GEMINI_CHAT_MODEL if self.workload == "CHAT" else settings.GEMINI_FORGER_MODEL
        )
        self.timeout_seconds = timeout_seconds or (
            settings.GEMINI_CHAT_REQUEST_TIMEOUT_SECONDS
            if self.workload == "CHAT"
            else settings.GEMINI_FORGER_REQUEST_TIMEOUT_SECONDS
        )
        self._client = None
        self._init_error: Optional[str] = None
        self._init_client()

    def _init_client(self):
        if self.api_key and self.api_key.strip():
            try:
                from google import genai
                from google.genai import types
                self._client = genai.Client(
                    api_key=self.api_key.strip(),
                    http_options=types.HttpOptions(
                        retry_options=types.HttpRetryOptions(attempts=1)
                    ),
                )
                self._init_error = None
                logger.info(
                    f"Gemini [{self.workload}] adapter initialized (model={self.default_model}, key={get_masked_key(self.api_key)})"
                )
            except Exception as exc:
                self._client = None
                self._init_error = str(exc)
                logger.error(f"Failed to initialize Gemini [{self.workload}] SDK client: {exc}")
        else:
            self._client = None

    def is_configured(self) -> bool:
        return self._client is not None

    def get_model_capabilities(self, model: str) -> ModelCapability:
        return ModelCapability(
            provider=self.provider_name,
            model=model,
            supports_text=True,
            supports_json_schema=True,
            supports_tool_calling=True,
            supports_simultaneous_tools_and_schema=False,
            max_context_tokens=128000,
            max_output_tokens=8192,
        )

    def _build_contents(self, request: AIRequest) -> Any:
        if not request.messages:
            return request.prompt or ""
        from google.genai import types
        contents = []
        for m in request.messages:
            if m.role == "system":
                continue
            if m.role == "tool":
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(
                                name=m.name or "tool",
                                response={"result": m.content},
                            )
                        ],
                    )
                )
            elif m.role == "assistant" and m.tool_calls:
                parts = []
                if m.content:
                    parts.append(types.Part.from_text(text=m.content))
                for tc in m.tool_calls:
                    parts.append(types.Part.from_function_call(name=tc.name, args=tc.arguments))
                contents.append(types.Content(role="model", parts=parts))
            else:
                role = "model" if m.role == "assistant" else "user"
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m.content)]))
        if request.prompt:
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=request.prompt)]))
        return contents

    def _extract_usage(self, response: Any) -> Dict[str, Optional[int]]:
        meta = getattr(response, "usage_metadata", None)
        if not meta:
            return {"input": None, "output": None, "reasoning": None}
        return {
            "input": getattr(meta, "prompt_token_count", None),
            "output": getattr(meta, "candidates_token_count", None),
            "reasoning": getattr(meta, "thoughts_token_count", None),
        }

    def generate_text(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=False, with_tools=False)

    def generate_structured(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=True, with_tools=False)

    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=False, with_tools=True)

    def _invoke(self, request: AIRequest, structured: bool, with_tools: bool) -> AIResponse:
        model = request.model or self.default_model
        scope = request.quota_scope or f"gemini:{self.workload}"
        start = time.perf_counter()

        if not self.is_configured():
            return AIResponse(
                provider=self.provider_name,
                workload=self.workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.NOT_CONFIGURED,
                error_message=f"Gemini [{self.workload}] client not initialized (missing API key).",
            )

        try:
            from google.genai import types

            cfg_kwargs: Dict[str, Any] = {
                "temperature": request.temperature,
                "max_output_tokens": request.max_output_tokens,
            }
            if request.system_prompt:
                cfg_kwargs["system_instruction"] = request.system_prompt

            if structured and request.response_schema is not None:
                cfg_kwargs["response_mime_type"] = "application/json"
                cfg_kwargs["response_schema"] = request.response_schema

            if with_tools and request.tools:
                declarations = [
                    types.FunctionDeclaration(
                        name=t.name,
                        description=t.description,
                        parameters=t.parameters,
                    )
                    for t in request.tools
                ]
                cfg_kwargs["tools"] = [types.Tool(function_declarations=declarations)]

            config = types.GenerateContentConfig(**cfg_kwargs)
            contents = self._build_contents(request)

            raw_resp = self._client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

            duration_ms = int((time.perf_counter() - start) * 1000)
            usage = self._extract_usage(raw_resp)
            text = getattr(raw_resp, "text", None)

            tool_calls: List[AIToolCall] = []
            fn_calls = getattr(raw_resp, "function_calls", None) or []
            for fc in fn_calls:
                args = dict(getattr(fc, "args", {}) or {})
                tool_calls.append(AIToolCall(name=fc.name, arguments=args))

            parsed_json: Optional[Dict[str, Any]] = None
            if structured:
                try:
                    parsed_json = self.extract_json_payload(text or "{}")
                    if request.response_schema is not None:
                        validated = request.response_schema(**parsed_json)
                        parsed_json = validated.model_dump()
                except Exception as parse_err:
                    return AIResponse(
                        provider=self.provider_name,
                        workload=self.workload,
                        quota_scope=scope,
                        model=model,
                        agent_role=request.agent_role,
                        job_id=request.job_id,
                        request_id=request.request_id,
                        task_type=request.task_type,
                        request_purpose=request.request_purpose,
                        text=text,
                        actual_input_tokens=usage["input"],
                        actual_output_tokens=usage["output"],
                        reasoning_tokens=usage["reasoning"],
                        execution_duration_ms=duration_ms,
                        status="ERROR",
                        error_category=AIErrorCategory.SCHEMA_VALIDATION_ERROR,
                        error_message=f"Structured output validation failed: {parse_err}",
                    )

            return AIResponse(
                provider=self.provider_name,
                workload=self.workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                text=text,
                parsed_json=parsed_json,
                tool_calls=tool_calls,
                actual_input_tokens=usage["input"],
                actual_output_tokens=usage["output"],
                reasoning_tokens=usage["reasoning"],
                execution_duration_ms=duration_ms,
                status="OK",
                error_category=AIErrorCategory.NONE,
            )

        except Exception as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            cat, msg, retry_after = self.classify_exception(exc)
            return AIResponse(
                provider=self.provider_name,
                workload=self.workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                execution_duration_ms=duration_ms,
                status="ERROR",
                error_category=cat,
                error_message=msg,
                retry_after_seconds=retry_after,
            )

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "workload": self.workload,
            "sdk": "google-genai",
            "configured": self.is_configured(),
            "model": self.default_model,
            "init_error": self._init_error,
        }
