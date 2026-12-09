"""Agent 5.1: Master Orchestrator coordinating the Dual-Gemini Forger autonomous research cycle."""

import datetime
import json
import os
import threading
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy.orm import sessionmaker

from app.agents.db_integrator import database_integration_agent
from app.agents.document_collector import document_collection_agent
from app.agents.domain_manager import domain_manager
from app.agents.gap_discovery import gap_discovery_agent
from app.agents.knowledge_extractor import knowledge_extraction_agent
from app.agents.knowledge_validator import knowledge_validation_agent
from app.agents.monitoring_agent import monitoring_agent
from app.agents.research_planner import research_planning_agent
from app.agents.source_discovery import source_discovery_agent
from app.agents.technology_discovery import technology_discovery_agent
from app.ai.gateway import ai_gateway
from app.ai.schemas import AIWorkload
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal
from app.models.database import (
    AIRequestLogModel,
    DiscoveredTechnologyModel,
    DocumentRecord,
    KnowledgeGapModel,
    ResearchHistoryModel,
    SystemControlStateModel,
    utcnow,
)
from app.storage.cleanup_manager import cleanup_manager
from app.storage.temp_storage import temp_storage


class MasterOrchestrator:
    """
    Continuous Forger-style workflow coordinator managing specialized background agents
    using the dedicated FORGER Gemini client via CentralAIGateway, while continuing
    non-AI collection, discovery, and Google Drive archiving when AI quota is exhausted.
    """

    role = "master_orchestrator"
    STATE_KEY = "orchestrator_state"
    LEASE_KEY = "active_scheduler_lease"
    USER_DIRECTIVE_KEY = "user_directed_objective"
    LEASE_TTL_SECONDS = 120

    def __init__(
        self,
        session_factory: Optional[sessionmaker] = None,
        now_fn: Optional[Callable[[], datetime.datetime]] = None,
    ):
        self._session_factory = session_factory or SessionLocal
        self._now = now_fn or utcnow
        self._lock = threading.Lock()
        self._scheduler_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._cycle_running = False
        self._current_research: Dict[str, Any] = {
            "mode": None,
            "objective": None,
            "domain": None,
            "selection_reason": None,
            "active_stage": "IDLE",
        }
        self._agent_statuses: Dict[str, str] = {
            "master_orchestrator": "IDLE",
            "autonomous_technology_discovery_agent": "IDLE",
            "knowledge_gap_discovery_agent": "IDLE",
            "research_planning_agent": "IDLE",
            "source_discovery_agent": "IDLE",
            "document_collection_agent": "IDLE",
            "knowledge_extraction_agent": "IDLE",
            "knowledge_validation_agent": "IDLE",
            "database_integration_agent": "IDLE",
            "monitoring_agent": "IDLE",
        }

    # ------------------------------------------------------------------
    # Persistent Control State & User Directive Helpers
    # ------------------------------------------------------------------
    def _get_state(self) -> Dict[str, Any]:
        default_state = {
            "mode": "STOPPED",  # RUNNING, PAUSED, STOPPED
            "last_cycle_at": None,
            "last_cycle_summary": None,
            "total_cycles": 0,
            "inactivity_reason": "STOPPED",
            "research_interval_minutes": settings.RESEARCH_INTERVAL_MINUTES,
            "max_tasks_per_cycle": settings.MAX_RESEARCH_TASKS_PER_CYCLE,
            "max_documents_per_task": settings.MAX_DOCUMENTS_PER_TASK,
        }
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.STATE_KEY).first()
            if not row:
                row = SystemControlStateModel(key=self.STATE_KEY, value_json=json.dumps(default_state))
                db.add(row)
                db.commit()
                return default_state
            try:
                saved = json.loads(row.value_json)
                default_state.update(saved)
            except Exception:
                pass
        return default_state

    def _save_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        state = self._get_state()
        state.update(patch)
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.STATE_KEY).first()
            if not row:
                row = SystemControlStateModel(key=self.STATE_KEY, value_json=json.dumps(state))
                db.add(row)
            else:
                row.value_json = json.dumps(state)
            db.commit()
        return state

    def set_user_directed_objective(self, objective: str, domain: Optional[str] = None) -> Dict[str, Any]:
        payload = {
            "objective": objective.strip(),
            "domain": domain,
            "queued_at": utcnow().isoformat(),
            "status": "QUEUED",
        }
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.USER_DIRECTIVE_KEY).first()
            if not row:
                row = SystemControlStateModel(key=self.USER_DIRECTIVE_KEY, value_json=json.dumps(payload))
                db.add(row)
            else:
                row.value_json = json.dumps(payload)
            db.commit()
        return payload

    def _pop_user_directed_objective(self) -> Optional[Dict[str, Any]]:
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.USER_DIRECTIVE_KEY).first()
            if not row or not row.value_json:
                return None
            try:
                data = json.loads(row.value_json)
            except Exception:
                return None
            if data.get("status") != "QUEUED" or not data.get("objective"):
                return None
            data["status"] = "DISPATCHED"
            row.value_json = json.dumps(data)
            db.commit()
            return data

    # ------------------------------------------------------------------
    # Scheduler Lease Coordination (Web Server vs Standalone Worker)
    # ------------------------------------------------------------------
    def acquire_scheduler_lease(self, owner: str) -> bool:
        now = utcnow()
        pid = os.getpid()
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.LEASE_KEY).first()
            if row and row.value_json:
                try:
                    lease = json.loads(row.value_json)
                    exp_raw = lease.get("expires_at")
                    exp = datetime.datetime.fromisoformat(exp_raw) if exp_raw else None
                    if exp and exp.tzinfo is None:
                        exp = exp.replace(tzinfo=datetime.timezone.utc)
                    now_utc = now if now.tzinfo else now.replace(tzinfo=datetime.timezone.utc)
                    if exp and exp > now_utc and lease.get("owner") != owner:
                        return False
                except Exception:
                    pass
            lease_data = {
                "owner": owner,
                "pid": pid,
                "heartbeat_at": now.isoformat(),
                "expires_at": (now + datetime.timedelta(seconds=self.LEASE_TTL_SECONDS)).isoformat(),
            }
            if not row:
                row = SystemControlStateModel(key=self.LEASE_KEY, value_json=json.dumps(lease_data))
                db.add(row)
            else:
                row.value_json = json.dumps(lease_data)
            db.commit()
            return True

    def release_scheduler_lease(self, owner: str) -> None:
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.LEASE_KEY).first()
            if row and row.value_json:
                try:
                    lease = json.loads(row.value_json)
                    if lease.get("owner") == owner:
                        db.delete(row)
                        db.commit()
                except Exception:
                    pass

    def get_scheduler_lease(self) -> Optional[Dict[str, Any]]:
        with self._session_factory() as db:
            row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.LEASE_KEY).first()
            if not row or not row.value_json:
                return None
            try:
                return json.loads(row.value_json)
            except Exception:
                return None

    # ------------------------------------------------------------------
    # Lifecycle Controls
    # ------------------------------------------------------------------
    def configure_limits(
        self,
        research_interval_minutes: Optional[int] = None,
        max_tasks_per_cycle: Optional[int] = None,
        max_documents_per_task: Optional[int] = None,
    ) -> Dict[str, Any]:
        patch: Dict[str, Any] = {}
        if research_interval_minutes is not None:
            patch["research_interval_minutes"] = max(1, min(1440, int(research_interval_minutes)))
        if max_tasks_per_cycle is not None:
            patch["max_tasks_per_cycle"] = max(1, min(10, int(max_tasks_per_cycle)))
        if max_documents_per_task is not None:
            patch["max_documents_per_task"] = max(1, min(10, int(max_documents_per_task)))
        return self._save_state(patch)

    def start(self, owner: str = "web_server") -> Dict[str, Any]:
        if not settings.BACKGROUND_AGENTS_ENABLED:
            self._save_state({"mode": "STOPPED", "inactivity_reason": "WAITING_FOR_CONFIGURATION"})
            return {
                "started": False,
                "mode": "STOPPED",
                "inactivity_reason": "WAITING_FOR_CONFIGURATION",
                "message": "BACKGROUND_AGENTS_ENABLED is false in configuration. Enable it in .env or use Run One Cycle.",
            }
        if not self.acquire_scheduler_lease(owner):
            lease = self.get_scheduler_lease()
            return {
                "started": False,
                "mode": self._get_state().get("mode", "STOPPED"),
                "message": f"Scheduler lease already held by {lease.get('owner') if lease else 'another process'}.",
            }
        with self._lock:
            self._stop_event.clear()
            state = self._save_state({"mode": "RUNNING", "inactivity_reason": "WAITING_FOR_NEXT_CYCLE"})
            if self._scheduler_thread is None or not self._scheduler_thread.is_alive():
                self._scheduler_thread = threading.Thread(
                    target=self._scheduler_loop,
                    args=(owner,),
                    name=f"CR-MasterOrchestrator-{owner}",
                    daemon=True,
                )
                self._scheduler_thread.start()
        return {"started": True, **state}

    def pause(self) -> Dict[str, Any]:
        return self._save_state({"mode": "PAUSED", "inactivity_reason": "PAUSED_BY_USER"})

    def resume(self, owner: str = "web_server") -> Dict[str, Any]:
        return self.start(owner=owner)

    def stop(self, owner: str = "web_server") -> Dict[str, Any]:
        self._stop_event.set()
        self._agent_statuses["master_orchestrator"] = "STOPPED"
        self.release_scheduler_lease(owner)
        return self._save_state({"mode": "STOPPED", "inactivity_reason": "STOPPED"})

    def _scheduler_loop(self, owner: str = "web_server") -> None:
        logger.info(f"MasterOrchestrator background scheduler started (owner={owner}).")
        while not self._stop_event.is_set():
            self.acquire_scheduler_lease(owner)
            state = self._get_state()
            if state["mode"] == "RUNNING":
                try:
                    self.run_one_cycle()
                except Exception as exc:
                    logger.error(f"MasterOrchestrator cycle error: {exc}")
            interval_sec = max(60, int(state.get("research_interval_minutes", 30)) * 60)
            self._stop_event.wait(timeout=interval_sec)
        self.release_scheduler_lease(owner)
        logger.info(f"MasterOrchestrator background scheduler stopped (owner={owner}).")

    # ------------------------------------------------------------------
    # Mode Selection (A / B / C / D)
    # ------------------------------------------------------------------
    def _select_research_mode(self, db, total_cycles: int) -> str:
        """
        Select next research mode following Forger allocation:
        - Mode D (USER_DIRECTED_RESEARCH) whenever a user directive is queued
        - Mode B (KNOWLEDGE_GAP_RESEARCH) ~40%
        - Mode A (NEW_TECHNOLOGY_DISCOVERY) ~35%
        - Mode C (CROSS_DOMAIN_RESEARCH) ~15%
        """
        row = db.query(SystemControlStateModel).filter(SystemControlStateModel.key == self.USER_DIRECTIVE_KEY).first()
        if row and row.value_json:
            try:
                data = json.loads(row.value_json)
                if data.get("status") == "QUEUED" and data.get("objective"):
                    return "USER_DIRECTED_RESEARCH"
            except Exception:
                pass

        # Deterministic weighted cycle pattern over 10 cycles:
        # 4x Mode B, 4x Mode A, 2x Mode C (approximating 40% / 35-40% / 15-20%)
        slot = total_cycles % 10
        if slot in (0, 3, 6, 8):
            return "NEW_TECHNOLOGY_DISCOVERY"
        if slot in (1, 2, 4, 7):
            return "KNOWLEDGE_GAP_RESEARCH"
        return "CROSS_DOMAIN_RESEARCH"

    def _compute_inactivity_reason(
        self,
        db,
        state: Dict[str, Any],
        forger_readiness: Dict[str, Any],
        deferred_reason: Optional[str],
    ) -> str:
        if state.get("mode") == "PAUSED":
            return "PAUSED_BY_USER"
        if state.get("mode") == "STOPPED" and not self._cycle_running:
            if not settings.BACKGROUND_AGENTS_ENABLED:
                return "WAITING_FOR_CONFIGURATION"
            return "STOPPED"
        if deferred_reason and any(k in deferred_reason.upper() for k in ("RPD_LIMIT", "TPD_LIMIT", "RPD_RETRY_RESERVE", "DAILY")):
            return "WAITING_FOR_DAILY_QUOTA"
        if deferred_reason and any(k in deferred_reason.upper() for k in ("RPM_LIMIT", "TPM_LIMIT", "RATE_LIMITED")):
            return "WAITING_FOR_MINUTE_QUOTA"
        if deferred_reason and "QUOTA" in deferred_reason.upper():
            return "WAITING_FOR_MINUTE_QUOTA"
        if deferred_reason and "BLOCKED_CONFIG" in deferred_reason.upper():
            return "WAITING_FOR_CONFIGURATION"
        bp = document_collection_agent.check_backpressure(db)
        if not bp["allowed"]:
            reasons_txt = " ".join(bp.get("reasons", []))
            if "Daily document collection cap" in reasons_txt:
                return "DAILY_DOCUMENT_CAP_REACHED"
            if "Pending extraction queue full" in reasons_txt:
                return "PENDING_QUEUE_FULL"
        if not forger_readiness.get("ready"):
            return "WAITING_FOR_CONFIGURATION"
        return "WAITING_FOR_NEXT_CYCLE"

    # ------------------------------------------------------------------
    # Autonomous Research Cycle
    # ------------------------------------------------------------------
    def run_one_cycle(
        self,
        gateway=None,
        collect_online: bool = True,
    ) -> Dict[str, Any]:
        """
        Execute one bounded, traceable autonomous research cycle across Modes A/B/C/D:
        1. Refresh domain coverage & select research mode + objective
        2. Run Research Planning (FORGER AI if ready, deterministic fallback otherwise)
        3. Discover & collect non-duplicate documents (continues even if AI quota exhausted)
        4. Archive eligible unarchived documents to Google Drive independently of AI quotas
        5. Extract, validate & stage knowledge candidates if FORGER AI is ready & within quota
        6. Dispatch eligible background jobs when FORGER quota is available
        7. Record ResearchHistoryModel entry & update orchestrator state
        """
        with self._lock:
            if self._cycle_running:
                return {"status": "SKIPPED_ALREADY_RUNNING"}
            self._cycle_running = True

        gw = gateway or ai_gateway
        state = self._get_state()
        max_tasks = int(state.get("max_tasks_per_cycle", settings.MAX_RESEARCH_TASKS_PER_CYCLE))
        max_docs = int(state.get("max_documents_per_task", settings.MAX_DOCUMENTS_PER_TASK))
        total_cycles = int(state.get("total_cycles", 0))
        started_at = utcnow()

        summary: Dict[str, Any] = {
            "started_at": started_at.isoformat(),
            "research_mode": None,
            "research_objective": None,
            "engineering_domain": None,
            "selection_reason": None,
            "gaps_discovered": 0,
            "gaps_planned": 0,
            "technologies_discovered": 0,
            "documents_discovered": 0,
            "documents_collected": 0,
            "temp_uploads": 0,
            "documents_extracted": 0,
            "entities_staged": 0,
            "relationships_staged": 0,
            "models_staged": 0,
            "evidence_preserved": 0,
            "temp_documents_deleted": 0,
            "cleanup_failures": 0,
            "local_bytes_reclaimed": 0,
            "deferred_reason": None,
            "inactivity_reason": "WAITING_FOR_NEXT_CYCLE",
            "status": "COMPLETED",
        }

        history_row: Optional[ResearchHistoryModel] = None

        try:
            self._agent_statuses["master_orchestrator"] = "RUNNING"
            with self._session_factory() as db:
                forger_readiness = settings.evaluate_workload_readiness(AIWorkload.FORGER.value)
                forger_can_ai = bool(forger_readiness.get("ready")) or (gateway is not None)

                # Snapshot AI log count/tokens before cycle for accurate per-cycle telemetry
                logs_before = db.query(AIRequestLogModel).count()
                tokens_before = sum(
                    ((r[0] or 0) + (r[1] or 0))
                    for r in db.query(AIRequestLogModel.actual_input_tokens, AIRequestLogModel.actual_output_tokens).all()
                )

                # 1. Refresh 14-domain coverage & run deterministic gap discovery
                domain_manager.refresh_coverage(db)
                self._agent_statuses["knowledge_gap_discovery_agent"] = "RUNNING"
                new_gaps = gap_discovery_agent.discover_and_persist(db)
                summary["gaps_discovered"] = len(new_gaps)
                self._agent_statuses["knowledge_gap_discovery_agent"] = "IDLE"

                # 2. Choose research mode (A/B/C/D) and formulate objective
                mode = self._select_research_mode(db, total_cycles)
                chosen_domain: Optional[str] = None
                objective: str = ""
                selection_reason: str = ""
                search_queries: List[str] = []
                target_categories: List[str] = ["category1_papers", "category5_scientific"]
                active_gap: Optional[KnowledgeGapModel] = None

                if mode == "USER_DIRECTED_RESEARCH":
                    directive = self._pop_user_directed_objective()
                    if directive:
                        objective = directive["objective"]
                        chosen_domain = directive.get("domain") or "User-Directed Engineering"
                        selection_reason = "User submitted an explicit research directive (Mode D)."
                        search_queries = [objective[:120]]
                    else:
                        mode = "KNOWLEDGE_GAP_RESEARCH"

                if mode == "KNOWLEDGE_GAP_RESEARCH":
                    active_gap = gap_discovery_agent.select_next_eligible_gap(db)
                    if active_gap:
                        objective = active_gap.research_objective
                        chosen_domain = active_gap.layer
                        selection_reason = (
                            f"Selected highest-priority eligible knowledge gap #{active_gap.id} "
                            f"({active_gap.gap_type} for {active_gap.associated_entity})."
                        )
                    else:
                        # Fall back to Mode A when no eligible gaps remain
                        mode = "NEW_TECHNOLOGY_DISCOVERY"

                if mode == "NEW_TECHNOLOGY_DISCOVERY":
                    self._agent_statuses["autonomous_technology_discovery_agent"] = "RUNNING"
                    disc_res = technology_discovery_agent.discover_new_technologies(
                        db=db,
                        gateway=gw if forger_can_ai else None,
                        collect_online=collect_online,
                    )
                    self._agent_statuses["autonomous_technology_discovery_agent"] = "IDLE"
                    chosen_domain = disc_res.get("domain") or "Semiconductor & Power Electronics"
                    objective = disc_res.get("objective") or f"Discover emerging technologies in {chosen_domain}."
                    search_queries = disc_res.get("queries") or [chosen_domain]
                    target_categories = disc_res.get("categories") or target_categories
                    summary["technologies_discovered"] = len(disc_res.get("discovered", []))
                    selection_reason = (
                        f"Selected underrepresented engineering domain '{chosen_domain}' "
                        f"for autonomous new technology discovery (Mode A)."
                    )
                    if chosen_domain:
                        domain_manager.mark_domain_researched(db, chosen_domain)

                elif mode == "CROSS_DOMAIN_RESEARCH":
                    cross_res = technology_discovery_agent.build_cross_domain_objective(db)
                    chosen_domain = cross_res.get("domain")
                    objective = cross_res.get("objective")
                    search_queries = cross_res.get("queries") or [chosen_domain or "engineering"]
                    target_categories = cross_res.get("categories") or target_categories
                    selection_reason = (
                        f"Selected cross-domain coupling between '{cross_res.get('domain')}' "
                        f"and '{cross_res.get('secondary_domain')}' (Mode C)."
                    )
                    if chosen_domain:
                        domain_manager.mark_domain_researched(db, chosen_domain)

                summary["research_mode"] = mode
                summary["research_objective"] = objective
                summary["engineering_domain"] = chosen_domain
                summary["selection_reason"] = selection_reason

                self._current_research = {
                    "mode": mode,
                    "objective": objective,
                    "domain": chosen_domain,
                    "selection_reason": selection_reason,
                    "active_stage": "PLANNING",
                }

                history_row = ResearchHistoryModel(
                    research_objective=objective,
                    engineering_domain=chosen_domain,
                    research_mode=mode,
                    selection_reason=selection_reason,
                    search_queries_json=json.dumps(search_queries),
                    sources_searched_json=json.dumps([]),
                    outcome_status="RUNNING",
                    started_at=started_at,
                )
                db.add(history_row)
                db.commit()
                db.refresh(history_row)

                # 3. Research Planning
                self._agent_statuses["research_planning_agent"] = "RUNNING"
                if active_gap is not None:
                    plan = research_planning_agent.create_plan(
                        active_gap,
                        gateway=gw,
                        use_ai=forger_can_ai,
                    )
                    active_gap.plan_json = json.dumps(plan)
                    active_gap.status = "PLANNED"
                    db.commit()
                    gap_discovery_agent.mark_gap_cooldown(db, active_gap.id, minutes=120)
                else:
                    plan = research_planning_agent.create_plan_for_objective(
                        objective=objective,
                        entity_or_topic=chosen_domain or "Engineering System",
                        layer="Cross-Layer",
                        recommended_categories=target_categories,
                        gateway=gw,
                        use_ai=forger_can_ai,
                    )
                summary["gaps_planned"] = 1
                if not search_queries:
                    search_queries = plan.get("search_queries", [chosen_domain or "engineering"])
                target_categories = plan.get("target_categories", target_categories)
                self._agent_statuses["research_planning_agent"] = "IDLE"

                # 4. Source Discovery & Document Collection (runs even when AI quota is exhausted!)
                sources_used: List[str] = []
                docs_discovered_count = 0
                if collect_online:
                    self._current_research["active_stage"] = "SOURCE_DISCOVERY"
                    self._agent_statuses["source_discovery_agent"] = "RUNNING"
                    candidates = source_discovery_agent.discover_candidates(
                        queries=search_queries,
                        categories=target_categories,
                        db=db,
                        max_per_source=2,
                        max_total=max_docs * 2,
                    )
                    docs_discovered_count = len(candidates)
                    sources_used = sorted({c.get("source_name") for c in candidates if c.get("source_name")})
                    self._agent_statuses["source_discovery_agent"] = "IDLE"

                    self._current_research["active_stage"] = "DOCUMENT_COLLECTION"
                    self._agent_statuses["document_collection_agent"] = "RUNNING"
                    docs = document_collection_agent.collect_documents(candidates, db=db, max_docs=max_docs)
                    summary["documents_discovered"] = docs_discovered_count
                    summary["documents_collected"] = len(docs)
                    self._agent_statuses["document_collection_agent"] = "IDLE"
                    if docs and active_gap is not None:
                        active_gap.status = "IN_PROGRESS"
                        db.commit()
                    if docs and mode == "NEW_TECHNOLOGY_DISCOVERY" and summary["technologies_discovered"] == 0:
                        identified = technology_discovery_agent.identify_from_collected_documents(
                            db=db,
                            domain_name=chosen_domain or "Engineering",
                            docs=docs,
                            gateway=gw if forger_can_ai else None,
                        )
                        summary["technologies_discovered"] = len(identified)

                # 5. Temporary Supabase Storage Upload (independent of AI quotas)
                self._current_research["active_stage"] = "TEMP_STORAGE_UPLOAD"
                pending_uploads = (
                    db.query(DocumentRecord)
                    .filter(
                        DocumentRecord.file_path.isnot(None),
                        DocumentRecord.temp_storage_key.is_(None),
                        DocumentRecord.temp_deleted_at.is_(None),
                    )
                    .limit(max_tasks * 3)
                    .all()
                )
                for udoc in pending_uploads:
                    try:
                        from pathlib import Path

                        fp = Path(udoc.file_path)
                        if fp.exists():
                            temp_storage.upload_temp_document(udoc, fp, db)
                            summary["temp_uploads"] += 1
                    except Exception as exc:
                        logger.warning(f"Temp upload deferred for {udoc.id}: {exc}")

                # 6. Knowledge Extraction -> Validation -> Staging (requires FORGER AI readiness & quota)
                self._current_research["active_stage"] = "EXTRACTION"
                pending_docs = (
                    db.query(DocumentRecord)
                    .filter(DocumentRecord.extraction_status == "PENDING")
                    .order_by(DocumentRecord.created_at.desc())
                    .limit(max_tasks)
                    .all()
                )
                for doc in pending_docs:
                    if not forger_can_ai:
                        summary["deferred_reason"] = f"BLOCKED_CONFIG: {forger_readiness.get('reason') or 'FORGER Gemini not configured'}"
                        summary["status"] = "DEFERRED"
                        break

                    self._agent_statuses["knowledge_extraction_agent"] = "RUNNING"
                    extract_res, meta = knowledge_extraction_agent.extract_for_document(doc, gateway=gw, db=db)
                    self._agent_statuses["knowledge_extraction_agent"] = "IDLE"

                    if not extract_res:
                        if meta.get("status") in {"BLOCKED_CONFIG", "DEFERRED_QUOTA"}:
                            summary["deferred_reason"] = f"{meta.get('status')}: {meta.get('error_message')}"
                            summary["status"] = "DEFERRED"
                            break
                        continue

                    self._agent_statuses["knowledge_validation_agent"] = "RUNNING"
                    validated = knowledge_validation_agent.validate_extraction(
                        extract_res,
                        source_text=meta.get("source_text", doc.extracted_text_preview or ""),
                    )
                    self._agent_statuses["knowledge_validation_agent"] = "IDLE"

                    self._agent_statuses["database_integration_agent"] = "RUNNING"
                    counts = database_integration_agent.stage_validated_extraction(
                        db=db,
                        doc=doc,
                        validated=validated,
                        evidence_category=extract_res.evidence_category.value,
                        extraction_provider=meta.get("provider", "gemini"),
                        extraction_model=meta.get("model", settings.GEMINI_FORGER_MODEL),
                        extraction_method=meta.get("extraction_method", "AI_GEMINI_FORGER"),
                        is_heuristic=False,
                    )
                    self._agent_statuses["database_integration_agent"] = "IDLE"

                    summary["documents_extracted"] += 1
                    summary["entities_staged"] += counts["entities"]
                    summary["relationships_staged"] += counts["relationships"]
                    summary["models_staged"] += counts["models"]
                    summary["evidence_preserved"] += counts.get("evidence", 0)

                    # Auto-release source review when evidence is durably committed, then run cleanup
                    if settings.REQUIRE_SOURCE_REVIEW_RELEASE_BEFORE_DELETE and not doc.source_review_released:
                        doc.source_review_released = True
                        doc.source_review_released_by = "evidence_persistence_gate"
                        doc.source_review_released_at = utcnow()
                        db.commit()

                self._current_research["active_stage"] = "TEMP_DOCUMENT_CLEANUP"
                c_res = cleanup_manager.run_cleanup(db, dry_run=False)
                summary["temp_documents_deleted"] += c_res.get("deleted_count", 0)
                summary["cleanup_failures"] += c_res.get("failed_count", 0)
                summary["local_bytes_reclaimed"] += c_res.get("freed_bytes", 0)

                # 7. Dispatch eligible queued jobs (including WAITING_FOR_QUOTA) if FORGER quota allows
                if forger_can_ai and summary["status"] != "DEFERRED":
                    try:
                        from app.jobs.queue import job_queue
                        job_queue.recover_stale_jobs()
                        job_queue.dispatch_eligible_jobs(limit=max_tasks)
                    except Exception as exc:
                        logger.warning(f"Job queue dispatch warning: {exc}")

                # Compute cycle AI usage & update ResearchHistoryModel
                logs_after = db.query(AIRequestLogModel).count()
                tokens_after = sum(
                    ((r[0] or 0) + (r[1] or 0))
                    for r in db.query(AIRequestLogModel.actual_input_tokens, AIRequestLogModel.actual_output_tokens).all()
                )
                remaining_open_gaps = (
                    db.query(KnowledgeGapModel)
                    .filter(KnowledgeGapModel.status.in_(["OPEN", "PLANNED", "IN_PROGRESS"]))
                    .count()
                )

                inactivity_reason = self._compute_inactivity_reason(
                    db=db,
                    state=state,
                    forger_readiness=forger_readiness,
                    deferred_reason=summary["deferred_reason"],
                )
                summary["inactivity_reason"] = inactivity_reason

                if history_row is not None:
                    history_row.search_queries_json = json.dumps(search_queries)
                    history_row.sources_searched_json = json.dumps(sources_used)
                    history_row.documents_discovered = docs_discovered_count
                    history_row.documents_retrieved = summary["documents_collected"]
                    history_row.extracted_candidates = (
                        summary["entities_staged"] + summary["relationships_staged"] + summary["models_staged"]
                    )
                    history_row.remaining_gaps = remaining_open_gaps
                    history_row.outcome_status = summary["status"]
                    history_row.outcome_summary = (
                        f"Collected {summary['documents_collected']} docs, temp uploaded {summary['temp_uploads']}, "
                        f"extracted {summary['documents_extracted']} docs ({summary['entities_staged']} entities), "
                        f"deleted {summary['temp_documents_deleted']} temp docs. "
                        + (summary["deferred_reason"] or "Cycle completed.")
                    )
                    history_row.api_requests_used = max(0, logs_after - logs_before)
                    history_row.tokens_used = max(0, tokens_after - tokens_before)
                    history_row.completed_at = utcnow()
                    db.commit()

            summary["completed_at"] = utcnow().isoformat()
            self._save_state({
                "last_cycle_at": summary["completed_at"],
                "last_cycle_summary": summary,
                "total_cycles": total_cycles + 1,
                "inactivity_reason": summary["inactivity_reason"],
            })
            return summary

        finally:
            self._agent_statuses["master_orchestrator"] = "IDLE"
            self._current_research["active_stage"] = "IDLE"
            with self._lock:
                self._cycle_running = False

    def get_status(self) -> Dict[str, Any]:
        state = self._get_state()
        forger_readiness = settings.evaluate_workload_readiness(AIWorkload.FORGER.value)
        with self._session_factory() as db:
            metrics = monitoring_agent.collect_metrics(db)
            from app.models.database import ProcessingJobModel
            next_retry_job = (
                db.query(ProcessingJobModel)
                .filter(
                    ProcessingJobModel.status == "WAITING_FOR_QUOTA",
                    ProcessingJobModel.next_eligible_at.isnot(None),
                )
                .order_by(ProcessingJobModel.next_eligible_at.asc())
                .first()
            )
            next_eligible_retry_at = (
                next_retry_job.next_eligible_at.isoformat()
                if next_retry_job and next_retry_job.next_eligible_at
                else None
            )
            bg_provider = (settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
            if bg_provider == "ollama":
                from app.ai.inference_scheduler import inference_scheduler
                ol_adapter = ai_gateway._adapters.get("ollama")
                ol_health = ol_adapter.health_check() if ol_adapter else {"healthy": False}
                sched_stat = inference_scheduler.get_status()
                forger_quota = {
                    "provider": "ollama",
                    "workload": "FORGER",
                    "quota_scope": "ollama:FORGER (Self-Hosted Unlimited)",
                    "live_eligible": forger_readiness.get("live_eligible", False),
                    "ready": forger_readiness.get("ready", False),
                    "model": settings.OLLAMA_PRIMARY_MODEL,
                    "alternative_model": settings.OLLAMA_LIGHT_MODEL,
                    "ollama_health": ol_health,
                    "scheduler": sched_stat,
                    "usage_estimates": {"requests_last_24h": 0, "tokens_last_24h": 0, "effective_caps": None},
                    "recent_errors": [],
                }
            else:
                forger_quota = ai_gateway.quota.get_workload_status(AIWorkload.FORGER.value)

            recent_history = [
                {
                    "id": h.id,
                    "research_objective": h.research_objective,
                    "engineering_domain": h.engineering_domain,
                    "research_mode": h.research_mode,
                    "selection_reason": h.selection_reason,
                    "documents_discovered": h.documents_discovered,
                    "documents_retrieved": h.documents_retrieved,
                    "extracted_candidates": h.extracted_candidates,
                    "outcome_status": h.outcome_status,
                    "outcome_summary": h.outcome_summary,
                    "api_requests_used": h.api_requests_used,
                    "tokens_used": h.tokens_used,
                    "started_at": h.started_at.isoformat() if h.started_at else None,
                    "completed_at": h.completed_at.isoformat() if h.completed_at else None,
                }
                for h in db.query(ResearchHistoryModel).order_by(ResearchHistoryModel.started_at.desc()).limit(10).all()
            ]
            domains = domain_manager.list_domains(db)
            discovered_count = db.query(DiscoveredTechnologyModel).count()
            inactivity_reason = self._compute_inactivity_reason(
                db=db,
                state=state,
                forger_readiness=forger_readiness,
                deferred_reason=(state.get("last_cycle_summary") or {}).get("deferred_reason"),
            )

        bg_provider = (settings.BACKGROUND_AGENT_PROVIDER or "ollama").strip().lower()
        bg_model = settings.OLLAMA_PRIMARY_MODEL if bg_provider == "ollama" else settings.GEMINI_FORGER_MODEL
        next_cycle_at = None
        if state.get("mode") == "RUNNING" and state.get("last_cycle_at"):
            try:
                last_dt = datetime.datetime.fromisoformat(state["last_cycle_at"])
                next_cycle_at = (last_dt + datetime.timedelta(minutes=int(state.get("research_interval_minutes", 30)))).isoformat()
            except Exception:
                pass
        return {
            "orchestrator": state,
            "next_cycle_at": next_cycle_at,
            "cycle_running": self._cycle_running,
            "agents": self._agent_statuses,
            "background_agents_enabled": settings.BACKGROUND_AGENTS_ENABLED,
            "background_provider": bg_provider,
            "workload": AIWorkload.FORGER.value,
            "primary_model": bg_model,
            "forger_readiness": forger_readiness,
            "forger_quota": forger_quota,
            "inactivity_reason": inactivity_reason,
            "next_eligible_retry_at": next_eligible_retry_at,
            "current_research": self._current_research,
            "recent_history": recent_history,
            "domains_count": len(domains),
            "discovered_technologies_count": discovered_count,
            "scheduler_lease": self.get_scheduler_lease(),
            "metrics": metrics,
        }


master_orchestrator = MasterOrchestrator()
