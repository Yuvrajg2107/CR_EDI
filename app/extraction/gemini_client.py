"""AI Knowledge Extraction Service routed through the Dual-Gemini Central AI Gateway."""

import time
from typing import Any, Dict, Optional
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIRequest, AITaskType
from app.core.config import get_masked_key, settings
from app.core.logging_config import logger
from app.core.security import sanitize_untrusted_text
from app.extraction.prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_TEMPLATE
from app.models.schemas import DocumentExtractionResult


class GeminiQuotaTracker:
    """Backward-compatible helper retained for unit-test compatibility."""

    def __init__(self, daily_limit: int = 20):
        self.daily_limit = daily_limit
        self.request_count = 0
        self.last_reset = time.time()
        self.is_paused = False

    def check_and_increment(self) -> bool:
        if time.time() - self.last_reset > 86400:
            self.request_count = 0
            self.last_reset = time.time()
            self.is_paused = False
        if self.request_count >= self.daily_limit:
            self.is_paused = True
            return False
        self.request_count += 1
        return True

    def get_status(self) -> Dict[str, Any]:
        return {
            "request_count": self.request_count,
            "daily_limit": self.daily_limit,
            "remaining": max(0, self.daily_limit - self.request_count),
            "is_paused": self.is_paused,
            "quota_pct": round((self.request_count / max(self.daily_limit, 1)) * 100, 1),
        }


quota_tracker = GeminiQuotaTracker(daily_limit=settings.GEMINI_FORGER_REQUESTS_PER_DAY or 20)


class GeminiKnowledgeClient:
    """
    Extraction service routing live requests through CentralAIGateway (FORGER workload by default).
    Never silently promotes heuristic output as verified AI knowledge.
    """

    def __init__(self, gateway=None):
        self.gateway = gateway or ai_gateway
        self.model = settings.GEMINI_FORGER_MODEL
        self.last_extraction_meta: Dict[str, Any] = {}

    def is_configured(self, workload: str = "FORGER") -> bool:
        return settings.evaluate_workload_readiness(workload)["live_eligible"]

    def get_status(self) -> Dict[str, Any]:
        diag = self.gateway.get_diagnostics()
        chat_st = diag["workloads"]["CHAT"]
        forger_st = diag["workloads"]["FORGER"]
        return {
            "configured": chat_st["live_eligible"] or forger_st["live_eligible"],
            "chat": chat_st,
            "forger": forger_st,
            "live_ai_enabled": settings.LIVE_AI_ENABLED,
            "free_tier_confirmed": settings.FREE_TIER_CONFIRMED,
            "model": settings.GEMINI_FORGER_MODEL,
            "masked_key": get_masked_key(settings.GEMINI_FORGER_API_KEY),
            "quota": forger_st["usage_estimates"],
            "provider_diagnostics": diag,
        }

    def extract_knowledge(
        self,
        title: str,
        content: str,
        category: str = "Research Paper",
        provider: Optional[str] = None,
        model: Optional[str] = None,
        workload: str = "FORGER",
        agent_role: str = "knowledge_extraction_agent",
        job_id: Optional[str] = None,
    ) -> Optional[DocumentExtractionResult]:
        target_provider = (provider or settings.BACKGROUND_AGENT_PROVIDER or "gemini").strip().lower()
        target_model = model or (
            settings.GEMINI_CHAT_MODEL if workload.upper() == "CHAT" else settings.GEMINI_FORGER_MODEL
        )

        sanitized_content = sanitize_untrusted_text(content, max_chars=24000)
        user_prompt = EXTRACTION_USER_TEMPLATE.format(
            title=sanitize_untrusted_text(title, max_chars=500),
            category=category,
            content=sanitized_content,
        )

        req = AIRequest(
            provider=target_provider,
            workload=workload.upper(),
            model=target_model,
            agent_role=agent_role,
            job_id=job_id,
            task_type=AITaskType.EXTRACTION,
            request_purpose=f"Extract 6-layer knowledge from '{title[:60]}'",
            system_prompt=EXTRACTION_SYSTEM_PROMPT,
            prompt=user_prompt,
            response_schema=DocumentExtractionResult,
            temperature=0.1,
            max_output_tokens=2048,
        )
        resp = self.gateway.generate_structured(req)
        self.last_extraction_meta = {
            "provider": resp.provider,
            "workload": resp.workload,
            "quota_scope": resp.quota_scope,
            "model": resp.model,
            "status": resp.status,
            "error_category": resp.error_category.value,
            "error_message": resp.error_message,
            "extraction_method": f"AI_{resp.provider.upper()}_{resp.workload}" if resp.status == "OK" else "UNAVAILABLE",
            "actual_input_tokens": resp.actual_input_tokens,
            "actual_output_tokens": resp.actual_output_tokens,
            "retry_after_seconds": resp.retry_after_seconds,
        }

        if resp.status != "OK" or not resp.parsed_json:
            logger.info(
                f"AI extraction skipped/unavailable ({resp.quota_scope}/{resp.model}): "
                f"{resp.status} - {resp.error_message}"
            )
            return None

        return DocumentExtractionResult(**resp.parsed_json)

    def generate_heuristic_candidates(
        self, title: str, content: str, category: str = "Research Paper"
    ) -> DocumentExtractionResult:
        """Explicit offline candidate-generation helper (strictly unverified heuristic candidates)."""
        from app.models.schemas import (
            EngineeringLayer,
            EvidenceCategory,
            ExtractedEntitySchema,
        )

        entities = []
        c_lower = (content or "").lower()
        sentences = [s.strip() for s in (content or "").replace("\n", ". ").split(". ") if len(s.strip()) > 10]

        def find_exact_passage(keyword: str) -> Optional[str]:
            kw = keyword.lower()
            for s in sentences:
                if kw in s.lower():
                    return s[:400]
            return None

        ev_cat = EvidenceCategory.LITERATURE_REPORTED_RESULT
        if "patent" in category.lower():
            ev_cat = EvidenceCategory.PATENT_CLAIM
        elif "datasheet" in category.lower():
            ev_cat = EvidenceCategory.MANUFACTURER_SPECIFICATION
        elif "report" in category.lower():
            ev_cat = EvidenceCategory.GOVERNMENT_TECHNICAL_REPORT

        keyword_catalog = [
            ("Gallium Nitride", EngineeringLayer.LAYER_4_MATERIAL, ["gallium nitride", "gan"]),
            ("Silicon", EngineeringLayer.LAYER_4_MATERIAL, ["silicon"]),
            ("Copper", EngineeringLayer.LAYER_4_MATERIAL, ["copper"]),
            ("Aluminium", EngineeringLayer.LAYER_4_MATERIAL, ["aluminium", "aluminum"]),
            ("Power MOSFET", EngineeringLayer.LAYER_3_COMPONENT, ["mosfet"]),
            ("LED Chip", EngineeringLayer.LAYER_3_COMPONENT, ["light emitting diode", "led"]),
            ("Heat Sink", EngineeringLayer.LAYER_3_COMPONENT, ["heat sink", "heatsink"]),
            ("Electroluminescence", EngineeringLayer.LAYER_5_PRINCIPLE, ["electroluminescence"]),
            ("Joule Heating", EngineeringLayer.LAYER_5_PRINCIPLE, ["joule heating"]),
            ("Fourier Heat Conduction", EngineeringLayer.LAYER_5_PRINCIPLE, ["fourier", "thermal conduction"]),
        ]

        for name, layer, kws in keyword_catalog:
            for kw in kws:
                if kw in c_lower:
                    passage = find_exact_passage(kw)
                    if passage:
                        entities.append(
                            ExtractedEntitySchema(
                                name=name,
                                layer=layer,
                                description=f"Heuristic keyword candidate '{name}' matched in text (unverified).",
                                confidence=0.45,
                            )
                        )
                    break

        self.last_extraction_meta = {
            "provider": "heuristic",
            "model": "deterministic_keyword_candidate_v2",
            "status": "CANDIDATE_ONLY",
            "extraction_method": "HEURISTIC_CANDIDATE",
        }
        return DocumentExtractionResult(
            document_title=title,
            entities=entities,
            relationships=[],
            mathematical_models=[],
            evidence_category=ev_cat,
            summary_of_findings=f"Explicit unverified heuristic candidate scan found {len(entities)} entity mentions.",
        )


gemini_client = GeminiKnowledgeClient()
