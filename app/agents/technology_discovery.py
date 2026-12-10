"""Autonomous Technology Discovery & Cross-Domain Engineering Research (Modes A & C)."""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.agents.domain_manager import domain_manager
from app.agents.source_discovery import source_discovery_agent
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIRequest, AITaskType, AIWorkload
from app.core.config import settings
from app.core.logging_config import logger
from app.models.database import (
    DiscoveredTechnologyModel,
    EngineeringDomainModel,
    ExtractedEntityModel,
)
from app.models.schemas import SourceCategory


class AutonomousTechnologyDiscoveryAgent:
    """
    Discovers emerging engineering technologies (Mode A) and cross-domain
    engineering research opportunities (Mode C) from real source metadata.
    """

    role = "autonomous_technology_discovery_agent"

    def discover_new_technologies(
        self,
        db: Session,
        domain: Optional[EngineeringDomainModel] = None,
        max_candidates: int = 5,
        gateway=None,
        collect_online: bool = True,
    ) -> Dict[str, Any]:
        """
        Mode A: Scan real open-access source metadata for an underrepresented engineering
        domain and record novel DiscoveredTechnologyModel hypotheses.
        """
        domain_manager.ensure_seeded(db)
        target_domain = domain or domain_manager.select_next_domain(db)
        if not target_domain:
            return {
                "domain": None,
                "discovered": [],
                "objective": None,
                "queries": [],
                "used_ai": False,
            }

        keywords = json.loads(target_domain.keywords_json or "[]")[:4]
        queries = [f"{kw} engineering" for kw in keywords[:2]] or [target_domain.name]
        categories = [
            SourceCategory.CATEGORY_1_PAPERS.value,
            SourceCategory.CATEGORY_4_REPORTS.value,
            SourceCategory.CATEGORY_5_SCIENTIFIC.value,
            SourceCategory.CATEGORY_2_PATENTS.value,
        ]

        candidates = (
            source_discovery_agent.discover_candidates(
                queries=queries,
                categories=categories,
                db=db,
                max_per_source=3,
                max_total=8,
            )
            if collect_online
            else []
        )

        existing_entities = {
            (e.name or "").strip().lower()
            for e in db.query(ExtractedEntityModel).all()
        }
        existing_techs = {
            (t.technology_name or "").strip().lower()
            for t in db.query(DiscoveredTechnologyModel).all()
        }

        discovered_rows: List[Dict[str, Any]] = []
        used_ai = False

        # Filter to novel source candidates not already tracked (unwrap SearchResultItem from SourceDiscoveryAgent)
        novel_candidates = []
        for cand in candidates:
            item = cand.get("item") if isinstance(cand, dict) and cand.get("item") is not None else cand
            if isinstance(item, dict):
                title = (item.get("title") or "").strip()
                c_dict = item
            else:
                title = (getattr(item, "title", None) or "").strip()
                c_dict = {
                    "title": title,
                    "source_name": getattr(item, "source_name", None),
                    "source_url": getattr(item, "url", None),
                    "publication_date": str(getattr(item, "year", "")) if getattr(item, "year", None) else None,
                    "abstract": getattr(item, "abstract", None),
                }
            if not title or title.lower() in existing_entities or title.lower() in existing_techs:
                continue
            novel_candidates.append(c_dict)

        # Optional FORGER AI synthesis when readiness & quota allow
        ai_items: List[Dict[str, Any]] = []
        gw = gateway or ai_gateway
        if novel_candidates:
            readiness = settings.evaluate_workload_readiness(AIWorkload.FORGER.value)
            if readiness.get("ready") or gateway is not None:
                snippet = "\n".join(
                    f"- {c.get('title')} ({c.get('source_name')}, {c.get('publication_date') or 'n/a'}): {(c.get('abstract') or '')[:220]}"
                    for c in novel_candidates[:6]
                )
                bg_provider = (settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
                bg_model = (
                    settings.OLLAMA_PRIMARY_MODEL if bg_provider == "ollama"
                    else settings.GROQ_LIGHT_MODEL if bg_provider == "groq"
                    else settings.GEMINI_FORGER_MODEL
                )
                attempts = [(bg_provider, bg_model)]
                if bg_provider == "groq" and settings.OLLAMA_ENABLED:
                    attempts.append(("ollama", settings.OLLAMA_PRIMARY_MODEL))
                for att_provider, att_model in attempts:
                    req = AIRequest(
                        provider=att_provider,
                        workload=AIWorkload.FORGER.value,
                        model=att_model,
                        agent_role=self.role,
                        request_type=AITaskType.RESEARCH_PLANNING,
                        request_purpose=f"mode_a_technology_discovery:{target_domain.name[:40]}",
                        system_prompt=(
                            "You are an engineering technology scout. Given real open-access paper/patent titles, "
                            "identify up to 3 specific emerging engineering technologies, materials, or architectures. "
                            "Return strict JSON: {\"technologies\": [{\"name\": str, \"reason\": str, \"priority\": int}]}"
                        ),
                        prompt=f"Domain: {target_domain.name}\nRecent source candidates:\n{snippet}",
                        max_output_tokens=600,
                    )
                    resp = gw.execute(req)
                    if resp.status == "OK" and resp.text:
                        used_ai = True
                        ai_items = self._parse_ai_technologies(resp.text)
                        break

        # Persist AI-identified or deterministic metadata-backed technology hypotheses
        if ai_items:
            for item in ai_items[:max_candidates]:
                tech_name = str(item.get("name") or "").strip()
                if not tech_name or tech_name.lower() in existing_techs:
                    continue
                matched_cand = novel_candidates[0]
                row = DiscoveredTechnologyModel(
                    technology_name=tech_name[:255],
                    engineering_domain=target_domain.name,
                    discovery_source=matched_cand.get("source_name") or "open_access_metadata",
                    source_url=matched_cand.get("source_url"),
                    publication_date=matched_cand.get("publication_date"),
                    reason_for_research=str(item.get("reason") or f"Emerging technology in {target_domain.name}"),
                    novelty_status="NEW_DISCOVERY",
                    relevance_score=0.85,
                    available_evidence=matched_cand.get("title"),
                    research_priority=int(item.get("priority") or 2),
                    status="QUEUED",
                )
                db.add(row)
                db.flush()
                existing_techs.add(tech_name.lower())
                discovered_rows.append(self.serialize_technology(row))
        else:
            for cand in novel_candidates[:max_candidates]:
                title = (cand.get("title") or "").strip()
                if not title or title.lower() in existing_techs:
                    continue
                row = DiscoveredTechnologyModel(
                    technology_name=title[:255],
                    engineering_domain=target_domain.name,
                    discovery_source=cand.get("source_name") or "open_access_metadata",
                    source_url=cand.get("source_url"),
                    publication_date=cand.get("publication_date"),
                    reason_for_research=f"Candidate engineering publication in underrepresented domain '{target_domain.name}'.",
                    novelty_status="NEW_CANDIDATE",
                    relevance_score=0.7,
                    available_evidence=(cand.get("abstract") or title)[:400],
                    research_priority=3,
                    status="QUEUED",
                )
                db.add(row)
                db.flush()
                existing_techs.add(title.lower())
                discovered_rows.append(self.serialize_technology(row))

        db.commit()

        # Select objective from newly discovered or queued technology
        chosen = discovered_rows[0] if discovered_rows else None
        if not chosen:
            queued = (
                db.query(DiscoveredTechnologyModel)
                .filter(DiscoveredTechnologyModel.status == "QUEUED")
                .order_by(DiscoveredTechnologyModel.research_priority.asc(), DiscoveredTechnologyModel.id.asc())
                .first()
            )
            if queued:
                chosen = self.serialize_technology(queued)

        if chosen:
            objective = (
                f"Investigate emerging technology '{chosen['technology_name']}' "
                f"in {chosen['engineering_domain']}: materials, architecture, operating limits, and failure modes."
            )
            search_queries = [chosen["technology_name"][:120], f"{target_domain.name} {keywords[0] if keywords else ''}".strip()]
        else:
            objective = (
                f"Discover recent engineering advances, core materials, and performance benchmarks "
                f"in {target_domain.name}."
            )
            search_queries = queries

        return {
            "domain": target_domain.name,
            "discovered": discovered_rows,
            "chosen_technology": chosen,
            "objective": objective,
            "queries": search_queries,
            "categories": categories,
            "used_ai": used_ai,
            "source_candidates_count": len(candidates),
        }

    def identify_from_collected_documents(
        self,
        db: Session,
        domain_name: str,
        docs: List[Any],
        gateway=None,
        max_candidates: int = 3,
    ) -> List[Dict[str, Any]]:
        """Identify and stage real DiscoveredTechnologyModel rows from collected Mode A documents."""
        if not docs:
            return []
        existing_techs = {
            (t.technology_name or "").strip().lower()
            for t in db.query(DiscoveredTechnologyModel).all()
        }
        gw = gateway or ai_gateway
        ai_items: List[Dict[str, Any]] = []
        readiness = settings.evaluate_workload_readiness(AIWorkload.FORGER.value)
        if readiness.get("ready") or gateway is not None:
            snippet = "\n".join(
                f"- {d.title} ({d.source_name}, {d.year or 'n/a'}): {(d.extracted_text_preview or '')[:220]}"
                for d in docs[:5]
            )
            bg_provider = (settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
            bg_model = (
                settings.OLLAMA_PRIMARY_MODEL if bg_provider == "ollama"
                else settings.GROQ_LIGHT_MODEL if bg_provider == "groq"
                else settings.GEMINI_FORGER_MODEL
            )
            attempts = [(bg_provider, bg_model)]
            if bg_provider == "groq" and settings.OLLAMA_ENABLED:
                attempts.append(("ollama", settings.OLLAMA_PRIMARY_MODEL))
            for att_provider, att_model in attempts:
                req = AIRequest(
                    provider=att_provider,
                    workload=AIWorkload.FORGER.value,
                    model=att_model,
                    agent_role=self.role,
                    request_type=AITaskType.RESEARCH_PLANNING,
                    request_purpose=f"mode_a_doc_technology_discovery:{domain_name[:40]}",
                    system_prompt=(
                        "You are an engineering technology scout. Given collected technical document titles and previews, "
                        "identify up to 3 specific emerging engineering technologies, materials, or architectures actually mentioned. "
                        "Return strict JSON: {\"technologies\": [{\"name\": str, \"reason\": str, \"priority\": int}]}"
                    ),
                    prompt=f"Domain: {domain_name}\nCollected documents:\n{snippet}",
                    max_output_tokens=600,
                )
                resp = gw.execute(req)
                if resp.status == "OK" and resp.text:
                    ai_items = self._parse_ai_technologies(resp.text)
                    break

        created: List[Dict[str, Any]] = []
        ref_doc = docs[0]
        if ai_items:
            for item in ai_items[:max_candidates]:
                tech_name = str(item.get("name") or "").strip()
                if not tech_name or tech_name.lower() in existing_techs:
                    continue
                row = DiscoveredTechnologyModel(
                    technology_name=tech_name[:255],
                    engineering_domain=domain_name,
                    discovery_source=ref_doc.source_name or "collected_document",
                    source_url=ref_doc.url,
                    publication_date=str(ref_doc.year) if ref_doc.year else None,
                    reason_for_research=str(item.get("reason") or f"Identified from collected Mode A document '{ref_doc.title}'."),
                    novelty_status="NEW_DISCOVERY",
                    relevance_score=0.85,
                    available_evidence=ref_doc.title,
                    research_priority=int(item.get("priority") or 2),
                    status="QUEUED",
                )
                db.add(row)
                db.flush()
                existing_techs.add(tech_name.lower())
                created.append(self.serialize_technology(row))
        else:
            for d in docs[:max_candidates]:
                title = (d.title or "").strip()
                if not title or title.lower() in existing_techs:
                    continue
                row = DiscoveredTechnologyModel(
                    technology_name=title[:255],
                    engineering_domain=domain_name,
                    discovery_source=d.source_name or "collected_document",
                    source_url=d.url,
                    publication_date=str(d.year) if d.year else None,
                    reason_for_research=f"Collected engineering publication in '{domain_name}'.",
                    novelty_status="NEW_CANDIDATE",
                    relevance_score=0.75,
                    available_evidence=(d.extracted_text_preview or title)[:400],
                    research_priority=3,
                    status="QUEUED",
                )
                db.add(row)
                db.flush()
                existing_techs.add(title.lower())
                created.append(self.serialize_technology(row))
        if created:
            db.commit()
        return created

    def build_cross_domain_objective(self, db: Session) -> Dict[str, Any]:
        """
        Mode C: Formulate a cross-domain engineering research objective linking
        two complementary engineering domains (e.g., Power Electronics + Thermal Management).
        """
        domain_manager.ensure_seeded(db)
        domains = db.query(EngineeringDomainModel).filter(EngineeringDomainModel.enabled == True).all()
        if len(domains) < 2:
            return {
                "domain": domains[0].name if domains else "General Engineering",
                "secondary_domain": None,
                "objective": "Investigate cross-domain thermal, electrical, and material reliability interactions.",
                "queries": ["thermal electrical reliability engineering materials"],
                "categories": [SourceCategory.CATEGORY_1_PAPERS.value, SourceCategory.CATEGORY_5_SCIENTIFIC.value],
            }

        # Pick least-covered domain + a complementary domain with highest approved coverage
        by_cov = sorted(domains, key=lambda d: (d.approved_entity_count or 0, d.document_count or 0, d.id))
        primary = by_cov[0]
        secondary = by_cov[-1] if by_cov[-1].id != primary.id else by_cov[1]

        p_kw = (json.loads(primary.keywords_json or "[]") or [primary.name])[0]
        s_kw = (json.loads(secondary.keywords_json or "[]") or [secondary.name])[0]

        objective = (
            f"Cross-domain engineering analysis bridging '{primary.name}' ({p_kw}) "
            f"and '{secondary.name}' ({s_kw}): coupled material constraints, thermal/mechanical interfaces, and impact propagation."
        )
        return {
            "domain": primary.name,
            "secondary_domain": secondary.name,
            "objective": objective,
            "queries": [f"{p_kw} {s_kw} engineering", f"{primary.name} {s_kw}"],
            "categories": [
                SourceCategory.CATEGORY_1_PAPERS.value,
                SourceCategory.CATEGORY_5_SCIENTIFIC.value,
                SourceCategory.CATEGORY_4_REPORTS.value,
            ],
        }

    @staticmethod
    def _parse_ai_technologies(raw_text: str) -> List[Dict[str, Any]]:
        cleaned = (raw_text or "").strip()
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            return []
        try:
            payload = json.loads(match.group(0))
            items = payload.get("technologies")
            return items if isinstance(items, list) else []
        except Exception:
            return []

    @staticmethod
    def serialize_technology(t: DiscoveredTechnologyModel) -> Dict[str, Any]:
        return {
            "id": t.id,
            "technology_name": t.technology_name,
            "engineering_domain": t.engineering_domain,
            "discovery_source": t.discovery_source,
            "source_url": t.source_url,
            "publication_date": t.publication_date,
            "discovery_date": t.discovery_date.isoformat() if t.discovery_date else None,
            "reason_for_research": t.reason_for_research,
            "novelty_status": t.novelty_status,
            "relevance_score": t.relevance_score,
            "available_evidence": t.available_evidence,
            "research_priority": t.research_priority,
            "status": t.status,
        }


technology_discovery_agent = AutonomousTechnologyDiscoveryAgent()
