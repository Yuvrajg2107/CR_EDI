"""Agent: Bounded Research Planning Agent (Gemini FORGER workload with deterministic fallback)."""

import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIRequest, AITaskType
from app.core.config import settings
from app.core.logging_config import logger
from app.models.database import KnowledgeGapModel


class BoundedResearchPlanSchema(BaseModel):
    search_queries: List[str] = Field(min_length=1, max_length=5)
    engineering_terminology: List[str] = Field(default_factory=list)
    target_categories: List[str] = Field(default_factory=list)
    expected_document_types: List[str] = Field(default_factory=list)
    required_evidence: str
    stopping_criteria: str
    max_documents: int = Field(default=3, ge=1, le=10)


class ResearchPlanningAgent:
    """
    AI-assisted workflow component converting prioritized objectives/gaps into bounded
    search plans using the Forger Gemini client (or deterministic fallback when offline/deferred).
    """

    role = "research_planning_agent"

    def create_plan_for_objective(
        self,
        objective: str,
        entity_or_topic: str,
        layer: str = "Cross-Layer",
        expected_info: str = "Verified engineering parameters, components, materials, and equations.",
        recommended_categories: Optional[List[str]] = None,
        gateway=None,
        job_id: Optional[str] = None,
        use_ai: bool = True,
    ) -> Dict[str, Any]:
        gw = gateway or ai_gateway
        rec_cats = recommended_categories or ["category1_papers", "category3_datasheets", "category5_scientific"]
        max_docs = max(1, min(settings.MAX_DOCUMENTS_PER_TASK, 5))

        provider = settings.BACKGROUND_AGENT_PROVIDER.strip().lower()
        model = {
            "ollama": settings.OLLAMA_PRIMARY_MODEL,
            "groq": settings.GROQ_LIGHT_MODEL,
        }.get(provider, settings.GEMINI_FORGER_MODEL)

        if use_ai:
            prompt = (
                f"Create a bounded engineering research plan:\n"
                f"- Topic/Entity: {entity_or_topic} ({layer})\n"
                f"- Objective: {objective}\n"
                f"- Expected Information: {expected_info}\n"
                f"- Target Categories: {rec_cats}\n"
                f"- Max Documents: {max_docs}\n"
                f"Return 2-3 focused technical queries, terminology, categories, expected document types, "
                f"required evidence, and stopping criteria."
            )

            attempts = [(provider, model)]
            if provider == "groq" and settings.OLLAMA_ENABLED:
                attempts.append(("ollama", settings.OLLAMA_PRIMARY_MODEL))
            resp = None
            for att_provider, att_model in attempts:
                req = AIRequest(
                    provider=att_provider,
                    workload="FORGER",
                    model=att_model,
                    agent_role=self.role,
                    job_id=job_id,
                    task_type=AITaskType.RESEARCH_PLANNING,
                    request_purpose=f"Plan research for '{entity_or_topic[:50]}'",
                    system_prompt=(
                        "You are an Engineering Research Planning Agent. Formulate concise, bounded, "
                        "evidence-seeking search plans across papers, patents, datasheets, technical reports, and material databases."
                    ),
                    prompt=prompt,
                    response_schema=BoundedResearchPlanSchema,
                    temperature=0.1,
                    max_output_tokens=600,
                )
                resp = gw.generate_structured(req)
                if resp.status == "OK" and resp.parsed_json:
                    plan = dict(resp.parsed_json)
                    plan["max_documents"] = min(max_docs, int(plan.get("max_documents", max_docs)))
                    plan["planning_method"] = f"AI_{resp.provider.upper()}_FORGER"
                    plan["model"] = resp.model
                    plan["tokens_used"] = (resp.actual_input_tokens or 0) + (resp.actual_output_tokens or 0)
                    return plan
            logger.info(f"Using deterministic bounded plan for '{entity_or_topic}' ({resp.status if resp else 'NONE'}).")

        clean = entity_or_topic.replace("->", " ").strip()
        return {
            "search_queries": [clean, f"{clean} engineering analysis"],
            "engineering_terminology": [clean, layer],
            "target_categories": rec_cats,
            "expected_document_types": ["peer-reviewed paper", "manufacturer datasheet", "technical report"],
            "required_evidence": expected_info,
            "stopping_criteria": f"Stop after collecting up to {max_docs} non-duplicate relevant documents.",
            "max_documents": max_docs,
            "planning_method": "DETERMINISTIC_FALLBACK",
            "model": None,
            "tokens_used": 0,
        }

    def create_plan(self, gap: KnowledgeGapModel, gateway=None, job_id: Optional[str] = None, use_ai: bool = True) -> Dict[str, Any]:
        rec_cats = json.loads(gap.recommended_categories_json or "[]")
        return self.create_plan_for_objective(
            objective=gap.research_objective,
            entity_or_topic=gap.associated_entity,
            layer=gap.layer,
            expected_info=gap.expected_information or "",
            recommended_categories=rec_cats,
            gateway=gateway,
            job_id=job_id,
            use_ai=use_ai,
        )


research_planning_agent = ResearchPlanningAgent()
