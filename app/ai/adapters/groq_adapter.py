"""Groq Provider Adapter using the official groq Python SDK."""

import json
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
from app.core.config import settings, get_masked_key
from app.core.logging_config import logger


class GroqProviderAdapter(BaseAIProviderAdapter):
    """Adapter for Groq-hosted models (e.g. openai/gpt-oss-120b, openai/gpt-oss-20b)."""

    provider_name = "groq"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key if api_key is not None else settings.GROQ_API_KEY
        self._client = None
        self._init_error: Optional[str] = None
        self._init_client()

    def _init_client(self):
        if self.api_key and self.api_key.strip():
            try:
                from groq import Groq
                self._client = Groq(
                    api_key=self.api_key.strip(),
                    timeout=float(settings.GROQ_REQUEST_TIMEOUT_SECONDS),
                    max_retries=0,  # Retry & backoff managed centrally by gateway
                )
                self._init_error = None
                logger.info(
                    f"Groq adapter initialized (model={settings.GROQ_MODEL}, key={get_masked_key(self.api_key)})"
                )
            except Exception as exc:
                self._client = None
                self._init_error = str(exc)
                logger.error(f"Failed to initialize groq SDK: {exc}")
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
            max_context_tokens=131072 if "120b" in model or "20b" in model else 32768,
            max_output_tokens=4096,
        )

    def _build_messages(self, request: AIRequest, structured: bool) -> List[Dict[str, Any]]:
        msgs: List[Dict[str, Any]] = []
        sys_parts: List[str] = []
        if request.system_prompt:
            sys_parts.append(request.system_prompt)
        if structured and request.response_schema is not None:
            schema_json = json.dumps(request.response_schema.model_json_schema(), indent=2)
            sys_parts.append(
                "Return ONLY a valid JSON object strictly conforming to this JSON Schema:\n" + schema_json
            )
        if sys_parts:
            msgs.append({"role": "system", "content": "\n\n".join(sys_parts)})

        for m in request.messages:
            if m.role == "system":
                continue
            item: Dict[str, Any] = {"role": m.role, "content": m.content or ""}
            if m.role == "tool" and m.tool_call_id:
                item["tool_call_id"] = m.tool_call_id
            if m.role == "assistant" and m.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                    for tc in m.tool_calls
                ]
            msgs.append(item)

        if request.prompt:
            msgs.append({"role": "user", "content": request.prompt})
        return msgs

    @staticmethod
    def _parse_rate_limit_headers(headers: Any) -> Dict[str, Any]:
        if not headers:
            return {}
        out: Dict[str, Any] = {}
        mapping = {
            "remaining_requests": "x-ratelimit-remaining-requests",
            "remaining_tokens": "x-ratelimit-remaining-tokens",
            "reset_requests": "x-ratelimit-reset-requests",
            "reset_tokens": "x-ratelimit-reset-tokens",
            "retry_after": "retry-after",
        }
        for key, hdr in mapping.items():
            val = headers.get(hdr)
            if val is not None:
                if key in ("remaining_requests", "remaining_tokens"):
                    try:
                        out[key] = int(val)
                    except ValueError:
                        pass
                else:
                    out[key] = val
        return out

    def generate_text(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=False, with_tools=False)

    def generate_structured(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=True, with_tools=False)

    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        return self._invoke(request, structured=False, with_tools=True)

    def _invoke(self, request: AIRequest, structured: bool, with_tools: bool) -> AIResponse:
        model = request.model or settings.GROQ_MODEL
        start = time.perf_counter()

        if not self.is_configured():
            return AIResponse(
                provider=self.provider_name,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.NOT_CONFIGURED,
                error_message="Groq client not initialized (missing API key).",
            )

        try:
            kwargs: Dict[str, Any] = {
                "model": model,
                "messages": self._build_messages(request, structured=structured),
                "temperature": request.temperature,
                "max_tokens": request.max_output_tokens,
            }
            if structured:
                kwargs["response_format"] = {"type": "json_object"}
            if with_tools and request.tools:
                kwargs["tools"] = [
                    {
                        "type": "function",
                        "function": {
                            "name": t.name,
                            "description": t.description,
                            "parameters": t.parameters,
                        },
                    }
                    for t in request.tools
                ]
                kwargs["tool_choice"] = "auto"

            raw_resp = self._client.chat.completions.with_raw_response.create(**kwargs)
            rate_headers = self._parse_rate_limit_headers(getattr(raw_resp, "headers", None))
            completion = raw_resp.parse()
            duration_ms = int((time.perf_counter() - start) * 1000)

            choice = completion.choices[0]
            message = choice.message
            text = getattr(message, "content", None)

            tool_calls: List[AIToolCall] = []
            for tc in getattr(message, "tool_calls", None) or []:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append(AIToolCall(id=tc.id, name=tc.function.name, arguments=args))

            usage = getattr(completion, "usage", None)
            in_tok = getattr(usage, "prompt_tokens", None) if usage else None
            out_tok = getattr(usage, "completion_tokens", None) if usage else None
            details = getattr(usage, "completion_tokens_details", None) if usage else None
            reas_tok = getattr(details, "reasoning_tokens", None) if details else None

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
                        model=model,
                        agent_role=request.agent_role,
                        job_id=request.job_id,
                        request_id=request.request_id,
                        task_type=request.task_type,
                        text=text,
                        actual_input_tokens=in_tok,
                        actual_output_tokens=out_tok,
                        reasoning_tokens=reas_tok,
                        execution_duration_ms=duration_ms,
                        status="ERROR",
                        error_category=AIErrorCategory.SCHEMA_VALIDATION_ERROR,
                        error_message=f"Groq JSON schema validation failed: {parse_err}",
                        rate_limit_headers=rate_headers,
                    )

            return AIResponse(
                provider=self.provider_name,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                text=text,
                parsed_json=parsed_json,
                tool_calls=tool_calls,
                actual_input_tokens=in_tok,
                actual_output_tokens=out_tok,
                reasoning_tokens=reas_tok,
                execution_duration_ms=duration_ms,
                status="OK",
                error_category=AIErrorCategory.NONE,
                rate_limit_headers=rate_headers,
            )

        except Exception as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            cat, msg, retry_after = self.classify_exception(exc)
            resp_headers = {}
            resp_obj = getattr(exc, "response", None)
            if resp_obj is not None:
                resp_headers = self._parse_rate_limit_headers(getattr(resp_obj, "headers", None))
                if "retry_after" in resp_headers:
                    try:
                        retry_after = float(resp_headers["retry_after"])
                    except ValueError:
                        pass
            return AIResponse(
                provider=self.provider_name,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                execution_duration_ms=duration_ms,
                status="ERROR",
                error_category=cat,
                error_message=msg,
                retry_after_seconds=retry_after,
                rate_limit_headers=resp_headers,
            )

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "sdk": "groq",
            "configured": self.is_configured(),
            "model": settings.GROQ_MODEL,
            "light_model": settings.GROQ_LIGHT_MODEL,
            "init_error": self._init_error,
        }

