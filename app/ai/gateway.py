"""Central AI Provider Gateway: Dual-Gemini Workload Isolation & Governed Execution."""

import random
import threading
import time
from typing import Any, Dict, Optional, Set
from app.ai.adapters.base import BaseAIProviderAdapter
from app.ai.adapters.gemini_adapter import GeminiProviderAdapter
from app.ai.adapters.groq_adapter import GroqProviderAdapter
from app.ai.quota_manager import PersistentQuotaManager, estimate_tokens_from_text, quota_manager
from app.ai.schemas import AIErrorCategory, AIRequest, AIResponse
from app.core.config import settings
from app.core.logging_config import logger
from app.providers.ollama_client import OllamaProviderAdapter


RETRYABLE_CATEGORIES = {
    AIErrorCategory.RATE_LIMITED,
    AIErrorCategory.TIMEOUT,
    AIErrorCategory.NETWORK_ERROR,
}


class CentralAIGateway:
    """
    Provider-independent AI service enforcing:
    - Independent Dual Gemini Clients (gemini_chat for CHAT, gemini_forger for FORGER)
    - Explicit opt-in and quota enforcement for Groq
    - Fail-closed readiness per workload (never falls back from CHAT to FORGER or vice versa)
    - Persistent atomic quota reservation & reconciliation
    - Bounded exponential backoff with jitter on transient errors only
    """

    def __init__(
        self,
        quota: Optional[PersistentQuotaManager] = None,
        adapters: Optional[Dict[str, BaseAIProviderAdapter]] = None,
        bypass_live_guard_for_mock: bool = False,
    ):
        self.quota = quota or quota_manager
        self._adapters: Dict[str, BaseAIProviderAdapter] = adapters or {
            "gemini_chat": GeminiProviderAdapter(
                api_key=settings.GEMINI_CHAT_API_KEY,
                workload="CHAT",
                default_model=settings.GEMINI_CHAT_MODEL,
                timeout_seconds=settings.GEMINI_CHAT_REQUEST_TIMEOUT_SECONDS,
            ),
            "gemini_forger": GeminiProviderAdapter(
                api_key=settings.GEMINI_FORGER_API_KEY,
                workload="FORGER",
                default_model=settings.GEMINI_FORGER_MODEL,
                timeout_seconds=settings.GEMINI_FORGER_REQUEST_TIMEOUT_SECONDS,
            ),
            "ollama": OllamaProviderAdapter(),
            "groq": GroqProviderAdapter(),
        }
        self._bypass_live_guard_for_mock = bypass_live_guard_for_mock
        self._cancelled_requests: Set[str] = set()
        self._cancel_lock = threading.Lock()
        self._concurrency_sem = threading.Semaphore(max(1, settings.MAX_CONCURRENT_AI_REQUESTS))

    def register_adapter(self, name: str, adapter: BaseAIProviderAdapter) -> None:
        self._adapters[name.strip().lower()] = adapter

    def cancel_request(self, request_id: str) -> None:
        with self._cancel_lock:
            self._cancelled_requests.add(request_id)

    def _is_cancelled(self, request_id: str) -> bool:
        with self._cancel_lock:
            return request_id in self._cancelled_requests

    def _resolve_adapter_key(self, provider: str, workload: str) -> str:
        p = provider.strip().lower()
        w = workload.strip().upper()
        if p == "gemini":
            return "gemini_chat" if w == "CHAT" else "gemini_forger"
        return p

    def _default_model_for(self, provider: str, workload: str) -> str:
        p = provider.strip().lower()
        w = workload.strip().upper()
        if p in ("gemini", "gemini_chat", "gemini_forger"):
            return settings.GEMINI_CHAT_MODEL if w == "CHAT" else settings.GEMINI_FORGER_MODEL
        if p == "ollama":
            return settings.OLLAMA_CHAT_MODEL if w == "CHAT" else settings.OLLAMA_PRIMARY_MODEL
        if p == "groq":
            return settings.GROQ_MODEL
        return "mock-model"

    def _max_retries_for(self, provider: str, workload: str) -> int:
        p = provider.strip().lower()
        w = workload.strip().upper()
        if p == "ollama" and w == "FORGER":
            # Research extraction can move to the next local model or resume
            # from a checkpoint. Repeating a long failed inference delays both.
            return 0
        if p in ("gemini", "gemini_chat", "gemini_forger"):
            return max(
                0,
                settings.GEMINI_CHAT_MAX_RETRIES if w == "CHAT" else settings.GEMINI_FORGER_MAX_RETRIES,
            )
        return 1

    def _estimate_input_tokens(self, request: AIRequest) -> int:
        parts = [request.system_prompt or "", request.prompt or ""]
        for m in request.messages:
            parts.append(m.content or "")
        if request.tools:
            parts.append(str([t.name for t in request.tools]))
        return estimate_tokens_from_text("\n".join(parts))

    def execute(self, request: AIRequest, mode: str = "text") -> AIResponse:
        provider = request.provider.strip().lower()
        workload = (request.workload or "FORGER").strip().upper()
        if provider == "gemini_chat":
            workload = "CHAT"
        elif provider == "gemini_forger":
            workload = "FORGER"

        scope = self.quota.resolve_scope(provider, workload)
        if provider != "groq" and request.quota_scope:
            scope = request.quota_scope
        model = request.model or self._default_model_for(provider, workload)
        request.model = model
        request.workload = workload
        request.quota_scope = scope
        in_est = self._estimate_input_tokens(request)

        if self._is_cancelled(request.request_id):
            return AIResponse(
                provider=provider,
                workload=workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                input_token_estimate=in_est,
                status="CANCELLED",
                error_category=AIErrorCategory.CANCELLED,
                error_message="Request cancelled prior to execution.",
            )

        # Enforce Groq disabled policy
        if provider == "groq" and not settings.GROQ_ENABLED:
            return AIResponse(
                provider=provider,
                workload=workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                input_token_estimate=in_est,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.PROVIDER_DISABLED,
                error_message="Groq is disabled (GROQ_ENABLED=false).",
            )

        adapter_key = self._resolve_adapter_key(provider, workload)
        adapter = self._adapters.get(adapter_key) or self._adapters.get(provider)
        if adapter is None:
            return AIResponse(
                provider=provider,
                workload=workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                input_token_estimate=in_est,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.NOT_CONFIGURED,
                error_message=f"No adapter registered for '{adapter_key}'.",
            )

        # Fail-closed readiness check per workload
        if not (self._bypass_live_guard_for_mock and provider == "mock"):
            readiness = settings.evaluate_provider_readiness(provider, workload=workload)
            if not readiness["live_eligible"]:
                return AIResponse(
                    provider=provider,
                    workload=workload,
                    quota_scope=scope,
                    model=model,
                    agent_role=request.agent_role,
                    job_id=request.job_id,
                    request_id=request.request_id,
                    task_type=request.task_type,
                    request_purpose=request.request_purpose,
                    input_token_estimate=in_est,
                    status="BLOCKED_CONFIG",
                    error_category=(
                        AIErrorCategory.LIVE_DISABLED
                        if not settings.LIVE_AI_ENABLED or not readiness.get("free_tier_confirmed", False)
                        else AIErrorCategory.NOT_CONFIGURED
                    ),
                    error_message="; ".join(readiness["blockers"]),
                )

        if not adapter.is_configured():
            return AIResponse(
                provider=provider,
                workload=workload,
                quota_scope=scope,
                model=model,
                agent_role=request.agent_role,
                job_id=request.job_id,
                request_id=request.request_id,
                task_type=request.task_type,
                request_purpose=request.request_purpose,
                input_token_estimate=in_est,
                status="BLOCKED_CONFIG",
                error_category=AIErrorCategory.NOT_CONFIGURED,
                error_message=f"Adapter '{adapter_key}' is not configured.",
            )

        max_retries = self._max_retries_for(provider, workload)
        last_resp: Optional[AIResponse] = None

        for attempt in range(max_retries + 1):
            if self._is_cancelled(request.request_id):
                return AIResponse(
                    provider=provider,
                    workload=workload,
                    quota_scope=scope,
                    model=model,
                    agent_role=request.agent_role,
                    job_id=request.job_id,
                    request_id=request.request_id,
                    task_type=request.task_type,
                    request_purpose=request.request_purpose,
                    input_token_estimate=in_est,
                    status="CANCELLED",
                    error_category=AIErrorCategory.CANCELLED,
                    error_message="Request cancelled during retry loop.",
                    retry_count=attempt,
                )

            allowed, res_id, q_info = self.quota.check_and_reserve(
                provider=provider,
                model=model,
                agent_role=request.agent_role,
                task_type=request.task_type.value,
                estimated_input_tokens=in_est,
                reserved_output_tokens=request.max_output_tokens,
                job_id=request.job_id,
                request_id=f"{request.request_id}:a{attempt}" if attempt > 0 else request.request_id,
                workload=workload,
                quota_scope=scope,
            )

            if not allowed or not res_id:
                reason = q_info.get("reason", "QUOTA_EXHAUSTED")
                err_cat = (
                    AIErrorCategory.AUTH_ERROR
                    if reason == "AUTH_ERROR"
                    else AIErrorCategory.CIRCUIT_OPEN
                    if reason == "CIRCUIT_OPEN"
                    else AIErrorCategory.REQUEST_TOO_LARGE
                    if reason == "REQUEST_TOO_LARGE"
                    else AIErrorCategory.QUOTA_EXHAUSTED
                )
                return AIResponse(
                    provider=provider,
                    workload=workload,
                    quota_scope=scope,
                    model=model,
                    agent_role=request.agent_role,
                    job_id=request.job_id,
                    request_id=request.request_id,
                    task_type=request.task_type,
                    request_purpose=request.request_purpose,
                    input_token_estimate=in_est,
                    status="DEFERRED_QUOTA" if err_cat in (AIErrorCategory.QUOTA_EXHAUSTED, AIErrorCategory.CIRCUIT_OPEN) else "ERROR",
                    error_category=err_cat,
                    error_message=q_info.get("message", "Quota or circuit limit reached."),
                    retry_count=attempt,
                    retry_after_seconds=q_info.get("retry_after_seconds"),
                )

            with self._concurrency_sem:
                if mode == "structured":
                    resp = adapter.generate_structured(request)
                elif mode == "tools":
                    resp = adapter.generate_with_tools(request)
                else:
                    resp = adapter.generate_text(request)

            resp.workload = workload
            resp.quota_scope = scope
            resp.request_purpose = request.request_purpose
            resp.input_token_estimate = in_est
            resp.retry_count = attempt

            if resp.status == "OK":
                self.quota.reconcile(
                    reservation_id=res_id,
                    status="RECONCILED",
                    actual_input_tokens=resp.actual_input_tokens,
                    actual_output_tokens=resp.actual_output_tokens,
                    reasoning_tokens=resp.reasoning_tokens,
                    error_category="NONE",
                    rate_limit_headers=resp.rate_limit_headers,
                    duration_ms=resp.execution_duration_ms,
                    retry_count=attempt,
                    request_purpose=request.request_purpose,
                )
                return resp

            recon_status = "TIMED_OUT_CONSERVATIVE" if resp.error_category == AIErrorCategory.TIMEOUT else "RECONCILED"
            self.quota.reconcile(
                reservation_id=res_id,
                status=recon_status,
                actual_input_tokens=resp.actual_input_tokens,
                actual_output_tokens=resp.actual_output_tokens,
                reasoning_tokens=resp.reasoning_tokens,
                error_category=resp.error_category.value,
                error_message=resp.error_message,
                rate_limit_headers=resp.rate_limit_headers,
                duration_ms=resp.execution_duration_ms,
                retry_count=attempt,
                request_purpose=request.request_purpose,
            )
            last_resp = resp

            if (resp.error_category not in RETRYABLE_CATEGORIES or attempt >= max_retries
                    or (provider == "groq" and resp.error_category == AIErrorCategory.RATE_LIMITED)):
                break

            base_delay = resp.retry_after_seconds if resp.retry_after_seconds else (2.0 ** attempt)
            jitter = random.uniform(0.1, 0.7)
            sleep_s = min(15.0, base_delay + jitter)
            logger.warning(
                f"AI request {request.request_id} ({scope}/{model}) hit {resp.error_category.value}; "
                f"backing off {sleep_s:.1f}s (retry {attempt + 1}/{max_retries})."
            )
            time.sleep(sleep_s)

        return last_resp or AIResponse(
            provider=provider,
            workload=workload,
            quota_scope=scope,
            model=model,
            agent_role=request.agent_role,
            job_id=request.job_id,
            request_id=request.request_id,
            task_type=request.task_type,
            request_purpose=request.request_purpose,
            input_token_estimate=in_est,
            status="ERROR",
            error_category=AIErrorCategory.UNKNOWN,
            error_message="Request failed without response.",
        )

    def generate_text(self, request: AIRequest) -> AIResponse:
        return self.execute(request, mode="text")

    def generate_structured(self, request: AIRequest) -> AIResponse:
        return self.execute(request, mode="structured")

    def generate_with_tools(self, request: AIRequest) -> AIResponse:
        return self.execute(request, mode="tools")

    def is_configured(self, provider: str) -> bool:
        return self._adapters[provider].is_configured()

    def get_ollama_health(self) -> Dict[str, Any]:
        return self._adapters["ollama"].health_check()

    def get_diagnostics(self) -> Dict[str, Any]:
        return {
            "live_ai_enabled": settings.LIVE_AI_ENABLED,
            "free_tier_confirmed": settings.FREE_TIER_CONFIRMED,
            "allow_paid_fallback": settings.ALLOW_PAID_FALLBACK,
            "groq_enabled": settings.GROQ_ENABLED,
            "conversational_provider": settings.CONVERSATIONAL_AGENT_PROVIDER,
            "background_provider": settings.BACKGROUND_AGENT_PROVIDER,
            "adapters": {name: ad.health_check() for name, ad in self._adapters.items()},
            "workloads": {
                "CHAT": self.quota.get_workload_status("CHAT"),
                "FORGER": self.quota.get_workload_status("FORGER"),
            },
            "historical_groq": self.quota.get_provider_status("groq"),
        }


ai_gateway = CentralAIGateway()
