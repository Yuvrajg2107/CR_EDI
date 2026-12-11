"""Phase 12: Gemini-Powered Conversational Engineering Agent with Allowlisted Backend Tools."""

import json
import uuid
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy.orm import Session
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIMessage, AIRequest, AITaskType, AIToolDefinition
from app.core.config import settings
from app.core.logging_config import logger
from app.graph.manager import graph_manager
from app.innovation.opportunity_engine import innovation_engine
from app.models.database import (
    ChatMessageModel,
    ChatSessionModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedPropertyModel,
    ExtractedRelationshipModel,
    KnowledgeGapModel,
    MathematicalModelModel,
    utcnow,
)
from app.reasoning.backward_constraint import backward_constraint_engine
from app.reasoning.forward_impact import forward_impact_engine
from app.reasoning.math_engine import safe_math_engine


CONVERSATIONAL_SYSTEM_PROMPT = """
You are the ChainReaction of Innovation Conversational Engineering AI Agent.
You MUST ground answers in the platform's engineering knowledge database and backend tools.
STRICT RULES:
1. Never invent citations, equations, test numbers, or entity properties.
2. Call the provided allowlisted backend tools to inspect the six-layer graph, evidence passages, properties, models, forward impacts, backward constraints, and knowledge gaps.
3. Clearly separate:
   - VERIFIED ENGINEERING INFORMATION (human-approved records & cited evidence)
   - DERIVED CALCULATIONS (computed via calculate_engineering_parameters)
   - INFERENCES & HYPOTHESES (must be explicitly labelled as hypotheses)
   - MISSING EVIDENCE (gaps where data is not yet in the approved knowledge base)
4. Never claim calculations were performed if the calculation tool was not called or returned insufficient data.
"""


class ConversationalEngineeringAgent:
    """Allowlisted tool-using Gemini conversational agent with persistent sessions and offline fallback."""

    role = "conversational_engineering_agent"

    def __init__(self, gateway=None):
        self.gateway = gateway or ai_gateway

    def get_tool_definitions(self) -> List[AIToolDefinition]:
        return [
            AIToolDefinition(
                name="search_knowledge_graph",
                description="Search approved engineering entities in the six-layer knowledge graph by keyword and optional layer.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search keyword or entity name"},
                        "layer": {"type": "string", "description": "Optional layer filter"},
                    },
                    "required": ["query"],
                },
            ),
            AIToolDefinition(
                name="get_entity_details",
                description="Get detailed description, category, layer, and review status of an engineering entity.",
                parameters={
                    "type": "object",
                    "properties": {"entity_name": {"type": "string"}},
                    "required": ["entity_name"],
                },
            ),
            AIToolDefinition(
                name="get_entity_relationships",
                description="Retrieve directed engineering relationships connected to an entity.",
                parameters={
                    "type": "object",
                    "properties": {"entity_name": {"type": "string"}},
                    "required": ["entity_name"],
                },
            ),
            AIToolDefinition(
                name="get_entity_properties",
                description="Retrieve quantitative properties, units, and operating conditions for an entity.",
                parameters={
                    "type": "object",
                    "properties": {"entity_name": {"type": "string"}},
                    "required": ["entity_name"],
                },
            ),
            AIToolDefinition(
                name="get_source_documents",
                description="List collected engineering documents matching a query or source category.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "category": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            ),
            AIToolDefinition(
                name="retrieve_supporting_evidence",
                description="Retrieve original supporting passages and document citations for an entity or document.",
                parameters={
                    "type": "object",
                    "properties": {
                        "entity_name": {"type": "string"},
                        "limit": {"type": "integer"},
                    },
                },
            ),
            AIToolDefinition(
                name="analyse_forward_impact",
                description="Trace how a lower-layer material/component/principle change propagates upward to subsystems and products.",
                parameters={
                    "type": "object",
                    "properties": {
                        "starting_entity": {"type": "string"},
                        "property_change": {"type": "string"},
                    },
                    "required": ["starting_entity", "property_change"],
                },
            ),
            AIToolDefinition(
                name="analyse_backward_constraints",
                description="Trace top-level product limitations downward to subsystems, components, materials, and principles.",
                parameters={
                    "type": "object",
                    "properties": {
                        "product_name": {"type": "string"},
                        "limitation": {"type": "string"},
                    },
                    "required": ["product_name", "limitation"],
                },
            ),
            AIToolDefinition(
                name="compare_engineering_entities",
                description="Compare two engineering entities (properties, relationships, layers) side by side.",
                parameters={
                    "type": "object",
                    "properties": {
                        "entity_a": {"type": "string"},
                        "entity_b": {"type": "string"},
                    },
                    "required": ["entity_a", "entity_b"],
                },
            ),
            AIToolDefinition(
                name="identify_knowledge_gaps",
                description="List open structural and evidence gaps in the approved knowledge base.",
                parameters={"type": "object", "properties": {"limit": {"type": "integer"}}},
            ),
            AIToolDefinition(
                name="get_mathematical_models",
                description="Retrieve approved Layer 6 mathematical models, equations, variables, and assumptions.",
                parameters={
                    "type": "object",
                    "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
                },
            ),
            AIToolDefinition(
                name="calculate_engineering_parameters",
                description="Evaluate an approved mathematical model using SymPy with explicit numeric variable inputs.",
                parameters={
                    "type": "object",
                    "properties": {
                        "model_name": {"type": "string"},
                        "variable_values": {"type": "object"},
                    },
                    "required": ["model_name", "variable_values"],
                },
            ),
            AIToolDefinition(
                name="propose_background_research_task",
                description="Propose a bounded research gap hypothesis for user/orchestrator review when knowledge is missing.",
                parameters={
                    "type": "object",
                    "properties": {
                        "objective": {"type": "string"},
                        "entity_name": {"type": "string"},
                    },
                    "required": ["objective"],
                },
            ),
        ]

    def _execute_tool(self, name: str, args: Dict[str, Any], db: Session) -> Dict[str, Any]:
        """Strict allowlisted dispatcher with input validation and read-only default."""
        if name == "search_knowledge_graph":
            q = str(args.get("query", "")).strip()
            layer = args.get("layer")
            qry = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.review_status == "APPROVED")
            if q:
                qry = qry.filter(ExtractedEntityModel.name.ilike(f"%{q}%"))
            if layer:
                qry = qry.filter(ExtractedEntityModel.layer.ilike(f"%{layer}%"))
            rows = qry.limit(15).all()
            return {
                "matches": [
                    {
                        "name": e.name,
                        "layer": e.layer,
                        "category": e.category,
                        "description": e.description,
                        "review_status": e.review_status,
                    }
                    for e in rows
                ]
            }

        if name == "get_entity_details":
            ename = str(args.get("entity_name", "")).strip()
            e = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.name.ilike(f"%{ename}%"), ExtractedEntityModel.review_status == "APPROVED")
                .first()
            )
            if not e:
                return {"found": False, "message": f"No approved entity matching '{ename}'."}
            return {
                "found": True,
                "id": e.id,
                "name": e.name,
                "layer": e.layer,
                "category": e.category,
                "description": e.description,
                "technical_function": e.technical_function,
                "review_status": e.review_status,
            }

        if name == "get_entity_relationships":
            ename = str(args.get("entity_name", "")).strip()
            e = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.name.ilike(f"%{ename}%"), ExtractedEntityModel.review_status == "APPROVED")
                .first()
            )
            if not e:
                return {"relationships": [], "message": f"No approved entity matching '{ename}'."}
            rels = (
                db.query(ExtractedRelationshipModel)
                .filter(
                    ExtractedRelationshipModel.review_status == "APPROVED",
                    (ExtractedRelationshipModel.source_entity_id == e.id)
                    | (ExtractedRelationshipModel.target_entity_id == e.id),
                )
                .limit(20)
                .all()
            )
            out = []
            for r in rels:
                s = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == r.source_entity_id).first()
                t = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.id == r.target_entity_id).first()
                out.append({
                    "source": s.name if s else r.source_entity_id,
                    "predicate": r.predicate,
                    "target": t.name if t else r.target_entity_id,
                    "explanation": r.explanation,
                })
            return {"entity": e.name, "relationships": out}

        if name == "get_entity_properties":
            ename = str(args.get("entity_name", "")).strip()
            e = (
                db.query(ExtractedEntityModel)
                .filter(ExtractedEntityModel.name.ilike(f"%{ename}%"), ExtractedEntityModel.review_status == "APPROVED")
                .first()
            )
            if not e:
                return {"properties": []}
            props = (
                db.query(ExtractedPropertyModel)
                .filter(ExtractedPropertyModel.entity_id == e.id, ExtractedPropertyModel.review_status == "APPROVED")
                .all()
            )
            return {
                "entity": e.name,
                "properties": [
                    {"name": p.property_name, "value": p.value, "unit": p.unit, "conditions": p.operating_conditions_json}
                    for p in props
                ],
            }

        if name == "get_source_documents":
            q = str(args.get("query") or "").strip()
            cat = args.get("category")
            lim = min(max(int(args.get("limit", 10)), 1), 25)
            qry = db.query(DocumentRecord)
            if q:
                qry = qry.filter(DocumentRecord.title.ilike(f"%{q}%"))
            if cat:
                qry = qry.filter(DocumentRecord.source_category == cat)
            docs = qry.order_by(DocumentRecord.created_at.desc()).limit(lim).all()
            return {
                "documents": [
                    {
                        "id": d.id,
                        "title": d.title,
                        "source_name": d.source_name,
                        "category": d.source_category,
                        "year": d.year,
                        "url": d.url,
                        "download_status": d.download_status,
                    }
                    for d in docs
                ]
            }

        if name == "retrieve_supporting_evidence":
            ename = str(args.get("entity_name") or "").strip()
            lim = min(max(int(args.get("limit", 8)), 1), 20)
            qry = db.query(EvidenceRecordModel).filter(EvidenceRecordModel.is_heuristic_generated == False)
            if ename:
                ent = db.query(ExtractedEntityModel).filter(ExtractedEntityModel.name.ilike(f"%{ename}%")).first()
                if ent:
                    qry = qry.filter(EvidenceRecordModel.entity_id == ent.id)
            evs = qry.limit(lim).all()
            return {
                "evidence": [
                    {
                        "source_title": ev.source_title,
                        "url": ev.original_url,
                        "page": ev.page_number,
                        "passage": ev.supporting_passage,
                        "category": ev.evidence_category,
                        "validation_status": ev.validation_status,
                    }
                    for ev in evs
                ]
            }

        if name == "analyse_forward_impact":
            res = forward_impact_engine.analyze_impact(
                starting_entity=str(args.get("starting_entity", "")),
                property_change_description=str(args.get("property_change", "")),
                db=db,
            )
            return res.model_dump()

        if name == "analyse_backward_constraints":
            res = backward_constraint_engine.analyze_bottleneck(
                product_name=str(args.get("product_name", "")),
                limitation_description=str(args.get("limitation", "")),
                db=db,
            )
            return res.model_dump()

        if name == "compare_engineering_entities":
            a = self._execute_tool("get_entity_details", {"entity_name": args.get("entity_a", "")}, db)
            b = self._execute_tool("get_entity_details", {"entity_name": args.get("entity_b", "")}, db)
            pa = self._execute_tool("get_entity_properties", {"entity_name": args.get("entity_a", "")}, db)
            pb = self._execute_tool("get_entity_properties", {"entity_name": args.get("entity_b", "")}, db)
            return {"entity_a": a, "entity_a_properties": pa, "entity_b": b, "entity_b_properties": pb}

        if name == "identify_knowledge_gaps":
            lim = min(max(int(args.get("limit", 10)), 1), 25)
            gaps = (
                db.query(KnowledgeGapModel)
                .filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED"]))
                .order_by(KnowledgeGapModel.priority.asc())
                .limit(lim)
                .all()
            )
            return {
                "open_gaps": [
                    {"id": g.id, "gap_type": g.gap_type, "entity": g.associated_entity, "description": g.description, "objective": g.research_objective}
                    for g in gaps
                ]
            }

        if name == "get_mathematical_models":
            q = str(args.get("query") or "").strip()
            lim = min(max(int(args.get("limit", 10)), 1), 20)
            qry = db.query(MathematicalModelModel).filter(MathematicalModelModel.review_status == "APPROVED")
            if q:
                qry = qry.filter(MathematicalModelModel.model_name.ilike(f"%{q}%"))
            mods = qry.limit(lim).all()
            return {
                "models": [
                    {
                        "model_name": m.model_name,
                        "equation": m.equation,
                        "variables": json.loads(m.variables_json or "{}"),
                        "units": json.loads(m.units_json or "{}"),
                        "assumptions": m.assumptions,
                    }
                    for m in mods
                ]
            }

        if name == "calculate_engineering_parameters":
            return safe_math_engine.evaluate_model(
                model_name=str(args.get("model_name", "")),
                variable_values=args.get("variable_values") or {},
                db=db,
            )

        if name == "propose_background_research_task":
            obj = str(args.get("objective", "")).strip()
            ent = str(args.get("entity_name") or obj[:80]).strip()
            gap = KnowledgeGapModel(
                gap_type="USER_CHAT_PROPOSED_RESEARCH",
                associated_entity=ent,
                layer="Cross-Layer",
                description=f"Proposed during conversational analysis: {obj}",
                supporting_db_evidence_json=json.dumps({"origin": "conversational_agent", "requires_user_approval": True}),
                research_objective=obj,
                priority=2,
                expected_information="Verified documents and evidence passages addressing user query.",
                recommended_categories_json=json.dumps(["category1_papers", "category3_datasheets", "category5_scientific"]),
                status="PROPOSED_FOR_APPROVAL",
            )
            db.add(gap)
            db.commit()
            return {
                "proposed_gap_id": gap.id,
                "status": "PROPOSED_FOR_APPROVAL",
                "message": "Research proposal logged. Approve and run via Autonomous Control Center to collect sources.",
            }

        return {"error": f"Tool '{name}' is not in the allowlisted registry."}

    def chat(
        self,
        user_message: str,
        db: Session,
        session_id: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        target_provider = (provider or settings.CONVERSATIONAL_AGENT_PROVIDER or "groq").strip().lower()
        if not settings.OLLAMA_ENABLED and target_provider == "ollama":
            target_provider = "groq"
        default_model = {
            "ollama": settings.OLLAMA_PRIMARY_MODEL,
            "groq": settings.GROQ_MODEL,
        }.get(target_provider, settings.GEMINI_CHAT_MODEL)
        target_model = model or default_model

        # Retrieve or create persistent chat session
        session_obj = db.query(ChatSessionModel).filter(ChatSessionModel.id == session_id).first() if session_id else None
        if not session_obj:
            session_obj = ChatSessionModel(
                id=session_id or str(uuid.uuid4()),
                title=user_message[:100],
                provider=target_provider,
                model=target_model,
            )
            db.add(session_obj)
            db.commit()
            db.refresh(session_obj)

        # Save user message
        db.add(ChatMessageModel(session_id=session_obj.id, role="user", content=user_message, provider=target_provider))
        db.commit()

        # Load recent bounded history (last 10 messages)
        history_rows = (
            db.query(ChatMessageModel)
            .filter(ChatMessageModel.session_id == session_obj.id)
            .order_by(ChatMessageModel.created_at.desc())
            .limit(10)
            .all()
        )[::-1]
        messages = [AIMessage(role=m.role if m.role in ("user", "assistant") else "user", content=m.content) for m in history_rows]

        tools = self.get_tool_definitions()
        executed_tools: List[Dict[str, Any]] = []
        max_iters = max(1, settings.MAX_AI_TOOL_ITERATIONS)

        final_text: Optional[str] = None
        status = "OK"
        error_msg: Optional[str] = None
        used_model = target_model

        for _ in range(max_iters):
            req = AIRequest(
                provider=target_provider,
                workload="CHAT",
                model=target_model,
                agent_role=self.role,
                task_type=AITaskType.CONVERSATION,
                request_purpose="Conversational engineering Q&A",
                system_prompt=CONVERSATIONAL_SYSTEM_PROMPT,
                messages=messages,
                tools=tools,
                temperature=0.2,
                max_output_tokens=1500,
            )
            resp = self.gateway.generate_with_tools(req)
            if (
                resp.status != "OK"
                and target_provider == "groq"
                and provider is None
                and settings.OLLAMA_ENABLED
            ):
                target_provider = "ollama"
                target_model = settings.OLLAMA_PRIMARY_MODEL
                req = req.model_copy(update={"provider": target_provider, "model": target_model, "request_id": str(uuid.uuid4())})
                resp = self.gateway.generate_with_tools(req)
            used_model = resp.model

            if resp.status != "OK":
                status = resp.status
                error_msg = resp.error_message
                break

            if resp.tool_calls:
                messages.append(AIMessage(role="assistant", content=resp.text or "", tool_calls=resp.tool_calls))
                for tc in resp.tool_calls:
                    tool_result = self._execute_tool(tc.name, tc.arguments, db)
                    executed_tools.append({"tool": tc.name, "arguments": tc.arguments, "result": tool_result})
                    messages.append(
                        AIMessage(
                            role="tool",
                            name=tc.name,
                            tool_call_id=tc.id,
                            content=json.dumps(tool_result)[:4000],
                        )
                    )
                continue

            final_text = resp.text or "No response generated."
            break

        # Deterministic offline fallback when AI provider is unconfigured / disabled / quota-exhausted
        if final_text is None:
            local_search = self._execute_tool("search_knowledge_graph", {"query": user_message.split()[0] if user_message.split() else ""}, db)
            if not local_search.get("matches"):
                local_search = self._execute_tool("search_knowledge_graph", {"query": ""}, db)
            local_models = self._execute_tool("get_mathematical_models", {"limit": 5}, db)
            executed_tools.append({"tool": "offline_deterministic_lookup", "arguments": {"query": user_message}, "result": local_search})

            lines = [
                f"**AI Provider Offline/Deferred ({target_provider}: {status})**",
                f"Reason: {error_msg or 'Live AI mode is disabled or credentials/quotas are not configured.'}",
                "",
                "### Verified Engineering Knowledge (Offline Local Retrieval)",
                f"Found {len(local_search.get('matches', []))} approved knowledge graph entities:",
            ]
            for m in local_search.get("matches", [])[:8]:
                lines.append(f"- **{m['name']}** ({m['layer']}): {m['description']}")
            if local_models.get("models"):
                lines.append("\n### Approved Mathematical Models")
                for mod in local_models["models"][:4]:
                    lines.append(f"- **{mod['model_name']}**: `{mod['equation']}`")
            final_text = "\n".join(lines)

        assistant_msg = ChatMessageModel(
            session_id=session_obj.id,
            role="assistant",
            content=final_text,
            tool_calls_json=json.dumps(executed_tools),
            provider=target_provider,
            model=used_model,
            status=status,
        )
        db.add(assistant_msg)
        db.commit()

        return {
            "session_id": session_obj.id,
            "provider": target_provider,
            "model": used_model,
            "status": status,
            "error_message": error_msg,
            "reply": final_text,
            "tool_executions": executed_tools,
        }


conversational_agent = ConversationalEngineeringAgent()

