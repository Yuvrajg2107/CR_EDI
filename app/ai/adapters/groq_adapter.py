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


_PREDICATE_SYNONYMS = {
    "reduces": "influences", "reduce": "influences", "decreases": "influences", "decrease": "influences",
    "increases": "influences", "increase": "influences", "improves": "influences", "improve": "influences",
    "enhances": "influences", "enhance": "influences", "lowers": "influences", "lower": "influences",
    "raises": "influences", "raise": "influences", "affects": "influences", "affect": "influences",
    "mitigates": "influences", "mitigate": "influences", "limits": "influences", "limit": "influences",
    "constrains": "influences", "constrain": "influences", "degrades": "influences", "degrade": "influences",
    "induces": "influences", "induce": "influences", "causes": "influences", "cause": "influences",
    "outperforms": "influences", "replaces": "influences", "beats": "influences",
    "uses": "depends_on", "use": "depends_on", "requires": "depends_on", "require": "depends_on",
    "relies_on": "depends_on", "relies on": "depends_on", "needs": "depends_on",
    "generates": "produces", "generate": "produces", "yields": "produces",
    "includes": "contains", "include": "contains", "has": "contains", "possesses": "contains", "incorporates": "contains",
    "exhibits": "characterized_by", "exhibit": "characterized_by", "shows": "characterized_by", "demonstrates": "characterized_by",
    "comprises": "consists_of", "comprise": "consists_of",
    "cools": "dissipates_heat", "cool": "dissipates_heat", "removes_heat": "dissipates_heat",
    "allows": "enables", "supports": "enables", "achieves": "enables", "provides": "enables",
    "regulates": "controls", "modulates": "controls", "powers": "drives",
}

_LAYER_ALIASES = {
    "layer 1": "Layer 1: Product",
    "layer 2": "Layer 2: Subsystem",
    "layer 3": "Layer 3: Component",
    "layer 4": "Layer 4: Material",
    "layer 5": "Layer 5: Physical/Chemical Principle",
    "layer 6: mathematical": "Layer 6: Mathematical Model",
    "layer 6: model": "Layer 6: Mathematical Model",
    "layer 6: manufacturing": "Layer 6: Manufacturing/Process",
    "layer 6: process": "Layer 6: Manufacturing/Process",
}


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

    @staticmethod
    def _normalize_predicate(raw_pred: str) -> str:
        low = raw_pred.strip().lower()
        key = low.replace(" ", "_").replace("-", "_")
        if key in _PREDICATE_SYNONYMS:
            return _PREDICATE_SYNONYMS[key]
        if low in _PREDICATE_SYNONYMS:
            return _PREDICATE_SYNONYMS[low]
        for token, mapped in (
            ("reduc", "influences"), ("decreas", "influences"), ("increas", "influences"),
            ("improv", "influences"), ("enhanc", "influences"), ("lower", "influences"),
            ("limit", "influences"), ("constrain", "influences"), ("affect", "influences"),
            ("degrad", "influences"), ("mitigat", "influences"), ("depend", "depends_on"),
            ("requir", "depends_on"), ("exhibit", "characterized_by"), ("fabricat", "fabricated_from"),
            ("made", "made_of"), ("cool", "dissipates_heat"), ("dissipat", "dissipates_heat"),
        ):
            if token in low:
                return mapped
        return raw_pred

    def _salvage_failed_generation(self, request: AIRequest, raw_text: Optional[str]) -> Optional[Dict[str, Any]]:
        """Recover valid JSON from Groq failed_generation by normalizing near-synonym predicates and layers."""
        if not raw_text or request.response_schema is None:
            return None
        try:
            payload = self.extract_json_payload(raw_text)
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None
        payload.setdefault("entities", [])
        payload.setdefault("relationships", [])
        payload.setdefault("mathematical_models", [])
        if isinstance(payload.get("entities"), list):
            for ent in payload["entities"]:
                if isinstance(ent, dict):
                    ent.setdefault("properties", [])
                    ent.setdefault("description", ent.get("name", ""))
                    layer = str(ent.get("layer") or "")
                    low_layer = layer.strip().lower()
                    for prefix, canonical in _LAYER_ALIASES.items():
                        if low_layer.startswith(prefix):
                            ent["layer"] = canonical
                            break
        rels = payload.get("relationships")
        if isinstance(rels, list):
            for rel in rels:
                if isinstance(rel, dict) and isinstance(rel.get("predicate"), str):
                    rel["predicate"] = self._normalize_predicate(rel["predicate"])
        for list_field, limit in (("entities", 10), ("relationships", 10), ("mathematical_models", 4)):
            if isinstance(payload.get(list_field), list) and len(payload[list_field]) > limit:
                payload[list_field] = payload[list_field][:limit]
        try:
            validated = request.response_schema(**payload)
            return validated.model_dump()
        except Exception:
            # Drop only individual invalid relationship/model entries if valid entities remain.
            schema_fields = getattr(request.response_schema, "model_fields", {})
            valid_ents = []
            if "entities" in schema_fields and isinstance(payload.get("entities"), list):
                ent_ann = schema_fields["entities"].annotation
                ent_model = getattr(ent_ann, "__args__", [None])[0]
                for item in payload["entities"]:
                    try:
                        if ent_model is not None:
                            valid_ents.append(ent_model(**item).model_dump())
                    except Exception:
                        continue
            valid_rels = []
            if "relationships" in schema_fields and isinstance(payload.get("relationships"), list):
                rel_ann = schema_fields["relationships"].annotation
                rel_model = getattr(rel_ann, "__args__", [None])[0]
                for item in payload["relationships"]:
                    try:
                        if rel_model is not None:
                            valid_rels.append(rel_model(**item).model_dump())
                    except Exception:
                        continue
            if not valid_ents and not valid_rels:
                return None
            try:
                return request.response_schema(entities=valid_ents, relationships=valid_rels, mathematical_models=[]).model_dump()
            except Exception:
                return None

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
                "max_completion_tokens": request.max_output_tokens,
            }
            strict = structured and request.response_schema is not None and model in {
                "openai/gpt-oss-20b", "openai/gpt-oss-120b",
            } and request.task_type.value == "EXTRACTION"
            if strict:
                kwargs["reasoning_effort"] = "low"
                kwargs["messages"] = self._build_messages(request, structured=False)
                schema = request.response_schema.model_json_schema()
                for definition in (schema, *schema.get("$defs", {}).values()):
                    if definition.get("type") == "object":
                        definition["additionalProperties"] = False
                        definition["required"] = list(definition["properties"])
                        for field in definition["properties"].values():
                            field.pop("default", None)
                            field.pop("maxItems", None)
                            field.pop("minItems", None)
                kwargs["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "research_extraction",
                    "strict": True,
                    "schema": schema,
                }}
            elif structured:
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
            # Groq includes reasoning in completion_tokens. The quota ledger adds it separately.
            if out_tok is not None and reas_tok is not None:
                out_tok = max(0, out_tok - reas_tok)

            parsed_json: Optional[Dict[str, Any]] = None
            if structured:
                try:
                    if choice.finish_reason != "stop" or not text:
                        raise ValueError("Structured generation ended without a complete response.")
                    parsed_json = self.extract_json_payload(text)
                    if request.response_schema is not None:
                        try:
                            validated = request.response_schema(**parsed_json)
                            parsed_json = validated.model_dump()
                        except Exception:
                            salvaged = self._salvage_failed_generation(request, text)
                            if salvaged is None:
                                raise
                            parsed_json = salvaged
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
            if resp_obj is not None and resp_obj.status_code >= 500:
                cat, msg = AIErrorCategory.NETWORK_ERROR, f"Groq returned HTTP {resp_obj.status_code}."
            body_err = (getattr(exc, "body", None) or {}).get("error") if isinstance(getattr(exc, "body", None), dict) else {}
            err_code = getattr(exc, "code", None) or (body_err.get("code") if isinstance(body_err, dict) else None)
            low_exc = str(exc).lower()
            if err_code in {"json_validate_failed", "structured_output_failed"} or "jsonschema" in low_exc or "failed_generation" in low_exc:
                failed_gen = body_err.get("failed_generation") if isinstance(body_err, dict) else None
                salvaged = self._salvage_failed_generation(request, failed_gen)
                if salvaged is not None:
                    return AIResponse(
                        provider=self.provider_name,
                        model=model,
                        agent_role=request.agent_role,
                        job_id=request.job_id,
                        request_id=request.request_id,
                        task_type=request.task_type,
                        text=failed_gen,
                        parsed_json=salvaged,
                        execution_duration_ms=duration_ms,
                        status="OK",
                        error_category=AIErrorCategory.NONE,
                        rate_limit_headers=resp_headers,
                    )
                if failed_gen and structured and request.task_type.value == "EXTRACTION":
                    try:
                        fallback_kwargs = {
                            "model": model,
                            "messages": self._build_messages(request, structured=True),
                            "temperature": request.temperature,
                            "max_completion_tokens": max(request.max_output_tokens or 1600, 1800),
                            "response_format": {"type": "json_object"},
                        }
                        if model in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}:
                            fallback_kwargs["reasoning_effort"] = "low"
                        raw_fb = self._client.chat.completions.with_raw_response.create(**fallback_kwargs)
                        fb_headers = self._parse_rate_limit_headers(getattr(raw_fb, "headers", None))
                        fb_comp = raw_fb.parse()
                        fb_text = getattr(fb_comp.choices[0].message, "content", None)
                        fb_parsed = self._salvage_failed_generation(request, fb_text)
                        if fb_parsed is not None:
                            fb_usage = getattr(fb_comp, "usage", None)
                            fb_in = getattr(fb_usage, "prompt_tokens", None) if fb_usage else None
                            fb_out = getattr(fb_usage, "completion_tokens", None) if fb_usage else None
                            fb_det = getattr(fb_usage, "completion_tokens_details", None) if fb_usage else None
                            fb_reas = getattr(fb_det, "reasoning_tokens", None) if fb_det else None
                            if fb_out is not None and fb_reas is not None:
                                fb_out = max(0, fb_out - fb_reas)
                            return AIResponse(
                                provider=self.provider_name,
                                model=model,
                                agent_role=request.agent_role,
                                job_id=request.job_id,
                                request_id=request.request_id,
                                task_type=request.task_type,
                                text=fb_text,
                                parsed_json=fb_parsed,
                                actual_input_tokens=fb_in,
                                actual_output_tokens=fb_out,
                                reasoning_tokens=fb_reas,
                                execution_duration_ms=int((time.perf_counter() - start) * 1000),
                                status="OK",
                                error_category=AIErrorCategory.NONE,
                                rate_limit_headers=fb_headers or resp_headers,
                            )
                    except Exception as fb_err:
                        logger.warning(f"Groq json_object extraction fallback failed: {fb_err}")
                err_detail = body_err.get("message") if isinstance(body_err, dict) else None
                cat = AIErrorCategory.SCHEMA_VALIDATION_ERROR
                msg = f"Groq could not complete the structured response{': ' + err_detail[:220] if err_detail else '.'}"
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

