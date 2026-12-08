"""Phase 4, 5 & 6: Self-Hosted Ollama Provider Client & Gateway Adapter (Loopback-Only, Tool-Capable)."""

import json
import re
import time
import uuid
from typing import Any, Dict, List, Optional
import httpx

from app.ai.adapters.base import BaseAIProviderAdapter
from app.ai.inference_scheduler import (
    PRIORITY_CHAT,
    PRIORITY_FORGER_BACKGROUND,
    PRIORITY_USER_DISCOVERY,
    inference_scheduler,
)
from app.ai.schemas import (
    AIErrorCategory,
    AIRequest,
    AIResponse,
    AIToolCall,
    ModelCapability,
)
from app.core.config import settings
from app.core.logging_config import logger


class OllamaProviderAdapter(BaseAIProviderAdapter):
    """
    Unified local Ollama adapter (default http://127.0.0.1:11434) serving both
    Conversational AI and Forger Autonomous Agents via the SharedInferenceScheduler.
    - Enforces loopback-only URL when OLLAMA_ALLOW_CLOUD_MODELS=false.
    - Supports text, structured JSON schema output, and tool calling.
    - Never falls back to commercial APIs.
    """

    provider_name = "ollama"

    def __init__(
        self,
        base_url: Optional[str] = None,
        primary_model: Optional[str] = None,
        light_model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.primary_model = primary_model or settings.OLLAMA_PRIMARY_MODEL
        self.light_model = light_model or settings.OLLAMA_LIGHT_MODEL
        self.timeout_seconds = timeout_seconds or settings.OLLAMA_REQUEST_TIMEOUT_SECONDS
        self._transport = transport

    def is_configured(self) -> bool:
        if not settings.OLLAMA_ENABLED:
            return False
        if not settings.OLLAMA_ALLOW_CLOUD_MODELS:
            return self.base_url.startswith("http://127.0.0.1") or self.base_url.startswith("http://localhost")
        return True

    def get_model_capabilities(self, model: str) -> ModelCapability:
        return ModelCapability(
            provider=self.provider_name,
            model=model,
            supports_text=True,
            supports_json_schema=True,
            supports_tool_calling=True,
            supports_simultaneous_tools_and_schema=False,
            max_context_tokens=settings.OLLAMA_CONTEXT_WINDOW,
            max_output_tokens=2048,
        )

    def health_check(self) -> Dict[str, Any]:
        """Check local Ollama daemon availability, installed models, and running models."""
        if not self.is_configured():
            return {"healthy": False, "reason": "OLLAMA_DISABLED_OR_NON_LOOPBACK", "models": [], "running_models": []}
        try:
            with httpx.Client(timeout=5.0, transport=self._transport) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                running = []
                try:
                    ps_resp = client.get(f"{self.base_url}/api/ps")
                    if ps_resp.status_code == 200:
                        running = ps_resp.json().get("models", [])
                except Exception:
                    pass
                return {"healthy": True, "base_url": self.base_url, "models": models, "running_models": running}
        except Exception as exc:
            return {"healthy": False, "reason": str(exc)[:200], "models": [], "running_models": []}

    def _build_messages(self, request: AIRequest) -> List[Dict[str, Any]]:
        msgs: List[Dict[str, Any]] = []
        if request.system_prompt:
            msgs.append({"role": "system", "content": request.system_prompt})
        if request.messages:
            for m in request.messages:
                if m.role in ("user", "assistant", "system"):
                    entry: Dict[str, Any] = {"role": m.role, "content": m.content or ""}
                    if m.role == "assistant" and m.tool_calls:
                        entry["tool_calls"] = [
                            {"function": {"name": tc.name, "arguments": tc.arguments}}
                            for tc in m.tool_calls
                        ]
                    msgs.append(entry)
                elif m.role == "tool":
                    msgs.append({"role": "tool", "content": m.content or ""})
        elif request.prompt:
            msgs.append({"role": "user", "content": request.prompt})
        return msgs

    @staticmethod
    def _extract_json(text: str) -> Optional[Dict[str, Any]]:
        cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
        try:
            return json.loads(cleaned)
        except Exception:
            pass
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                return None
        return None

    def generate_text(self, request: AIRequest) -> AIResponse:
        return self.invoke(request, structured=False, with_tools=False)

    def generate_structured(self, request: AIRequest) -> AIResponse:
        return self.invoke(request, structured=True, with_tools=False)

    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        return self.invoke(request, structured=False, with_tools=True)

    def invoke(self, request: AIRequest, structured: bool = False, with_tools: bool = False) -> AIResponse:
        t0 = time.perf_counter()
        w = (request.workload or "FORGER").strip().upper()
        default_m = settings.OLLAMA_CHAT_MODEL if w == "CHAT" else self.primary_model
        model = request.model or default_m
        scope = request.quota_scope or f"ollama:{w}"

        if not self.is_configured():
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.PROVIDER_DISABLED,
                error_message="Ollama is disabled or non-loopback URL blocked.",
            )

        res_check = inference_scheduler.check_system_resources()
        if not res_check["ok"]:
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                status="DEFERRED_QUOTA",
                error_category=AIErrorCategory.RATE_LIMITED,
                error_message="WAITING_FOR_RESOURCES: " + "; ".join(res_check["reasons"]),
                retry_after_seconds=30.0,
            )

        payload: Dict[str, Any] = {
            "model": model,
            "messages": self._build_messages(request),
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_ctx": settings.OLLAMA_CONTEXT_WINDOW,
                "num_predict": min(request.max_output_tokens or 2048, 3072),
            },
        }
        if "qwen3" in model.lower() and (structured or with_tools):
            # Disable verbose thinking tokens on Qwen3 for fast structured JSON & tool calls
            payload["think"] = False
        if structured and request.response_schema is not None:
            try:
                payload["format"] = request.response_schema.model_json_schema()
            except Exception:
                payload["format"] = "json"
        elif structured:
            payload["format"] = "json"

        if with_tools and request.tools:
            payload["tools"] = [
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

        priority = (
            PRIORITY_CHAT
            if w == "CHAT"
            else (PRIORITY_USER_DISCOVERY if request.job_id else PRIORITY_FORGER_BACKGROUND)
        )
        label = f"{w}:{request.agent_role}"

        try:
            logger.info(
                f"Ollama invoke [{w}/{model}] prompt_chars={sum(len(str(m.get('content',''))) for m in payload['messages'])} "
                f"options={payload['options']} think={payload.get('think', True)} structured={structured} tools={with_tools}"
            )
            with inference_scheduler.acquire(priority=priority, task_label=label, timeout_s=min(90.0, float(self.timeout_seconds))):
                with httpx.Client(timeout=float(self.timeout_seconds), transport=self._transport) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
        except TimeoutError as exc:
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                execution_duration_ms=int((time.perf_counter() - t0) * 1000),
                status="DEFERRED_QUOTA",
                error_category=AIErrorCategory.RATE_LIMITED,
                error_message=f"WAITING_FOR_MODEL: {exc}",
                retry_after_seconds=15.0,
            )
        except httpx.TimeoutException as exc:
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                execution_duration_ms=int((time.perf_counter() - t0) * 1000),
                status="ERROR",
                error_category=AIErrorCategory.TIMEOUT,
                error_message=f"Ollama request timed out: {exc}",
            )
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            cat = AIErrorCategory.MODEL_UNAVAILABLE if code == 404 else AIErrorCategory.NETWORK_ERROR
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                execution_duration_ms=int((time.perf_counter() - t0) * 1000),
                status="ERROR",
                error_category=cat,
                error_message=f"Ollama HTTP {code}: {exc.response.text[:200]}",
            )
        except Exception as exc:
            logger.warning(f"Ollama adapter error: {exc}")
            return AIResponse(
                provider=self.provider_name,
                workload=w,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                execution_duration_ms=int((time.perf_counter() - t0) * 1000),
                status="ERROR",
                error_category=AIErrorCategory.NETWORK_ERROR,
                error_message=f"Ollama unavailable: {exc}",
            )

        dur_ms = int((time.perf_counter() - t0) * 1000)
        msg = data.get("message") or {}
        raw_text = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.DOTALL).strip()
        in_tok = int(data.get("prompt_eval_count") or 0)
        out_tok = int(data.get("eval_count") or 0)

        tool_calls: List[AIToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            name = fn.get("name")
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            if name:
                tool_calls.append(AIToolCall(id=str(uuid.uuid4()), name=name, arguments=args))

        parsed = None
        if structured:
            parsed = self._extract_json(raw_text)
            if parsed is None:
                logger.warning(f"Ollama structured non-JSON [{w}/{model}] eval_count={out_tok} raw_len={len(raw_text)}")
                return AIResponse(
                    provider=self.provider_name,
                    workload=w,
                    quota_scope=scope,
                    model=model,
                    agent_role=request.agent_role,
                    job_id=request.job_id,
                    request_id=request.request_id,
                    task_type=request.task_type,
                    request_purpose=request.request_purpose,
                    text=raw_text,
                    actual_input_tokens=in_tok,
                    actual_output_tokens=out_tok,
                    execution_duration_ms=dur_ms,
                    status="ERROR",
                    error_category=AIErrorCategory.INVALID_RESPONSE,
                    error_message="Ollama returned non-JSON for structured request.",
                )

        return AIResponse(
            provider=self.provider_name,
            workload=w,
            quota_scope=scope,
            model=model,
            agent_role=request.agent_role,
            job_id=request.job_id,
            request_id=request.request_id,
            task_type=request.task_type,
            request_purpose=request.request_purpose,
            text=raw_text,
            parsed_json=parsed,
            tool_calls=tool_calls,
            actual_input_tokens=in_tok,
            actual_output_tokens=out_tok,
            execution_duration_ms=dur_ms,
            status="OK",
        )
