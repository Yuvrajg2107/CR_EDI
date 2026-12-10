"""Read-only development checks with actionable, credential-free messages."""

import datetime as _dt
import json
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.reasoning.repository_adapter import count_scientific_coverage
from app.models.database import (
    AIRequestLogModel,
    DocumentRecord,
    EvidenceRecordModel,
    ExtractedEntityModel,
    ExtractedRelationshipModel,
    MathematicalModelModel,
    ProcessingJobModel,
    ProviderCircuitStateModel,
    utcnow,
)
from app.providers.ollama_client import OllamaProviderAdapter
from app.storage.temp_storage import temp_storage


def development_status(db: Session) -> dict:
    checks = []
    extraction_cooling_down = False
    recent_extraction_ok = None
    recent_extraction_err_count = 0

    def record(area: str, status: str, message: str):
        checks.append({"area": area, "status": status, "message": message})

    record("Evidence decisions", "ok",
        "Evidence rules automatically accept supported claims. Every candidate and its evidence decision is saved.")

    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db.rollback()
        record("Database", "error", "The configured database did not respond. Check connectivity and server credentials.")
    else:
        if settings.is_postgresql:
            record("Database", "ok", "The PostgreSQL connection responded.")
        else:
            record("Database", "warning", "This instance is using local SQLite. It cannot see the shared Supabase graph.")
        try:
            relationship = ExtractedRelationshipModel
            def _cnt(model, *criteria):
                return select(func.count()).select_from(model).where(*criteria).scalar_subquery()

            doc_count, ent_count, rel_count, mod_count, ev_count, approved_rel_total, pending_rel_total, recent_extraction_err_count = db.execute(select(
                _cnt(DocumentRecord),
                _cnt(ExtractedEntityModel),
                _cnt(relationship),
                _cnt(MathematicalModelModel),
                _cnt(EvidenceRecordModel),
                _cnt(relationship, relationship.review_status == "APPROVED"),
                _cnt(relationship, relationship.review_status.in_(["PENDING", "NEEDS_REVIEW"])),
                _cnt(
                    AIRequestLogModel,
                    AIRequestLogModel.task_type == "EXTRACTION",
                    ~AIRequestLogModel.status.in_(["OK", "RECONCILED", "RESERVED"]),
                ),
            )).one()
            record(
                "Database persistence",
                "ok" if settings.is_postgresql else "warning",
                f"Persisted in {'PostgreSQL' if settings.is_postgresql else 'SQLite'}: {doc_count} documents, {ent_count} entities, {rel_count} relationships, {mod_count} models, {ev_count} evidence records.",
            )

            linked_count = count_scientific_coverage(db)["total_edges"]
            if linked_count:
                record(
                    "Knowledge graph",
                    "ok",
                    f"{linked_count} relationships are visible in the evidence-backed graph. {approved_rel_total} have approval labels; {pending_rel_total} are older or unevaluated candidates.",
                )
            else:
                record(
                    "Knowledge graph",
                    "warning",
                    f"No relationship currently meets the evidence and endpoint requirements for the graph. {approved_rel_total} have approval labels; {pending_rel_total} are older or unevaluated candidates.",
                )

            job = ProcessingJobModel
            labels = {"FAILED": "failed", "WAITING_FOR_CONFIGURATION": "waiting for configuration",
                      "WAITING_FOR_NETWORK": "waiting for network access", "WAITING_FOR_QUOTA": "waiting for quota",
                      "WAITING_FOR_RESOURCES": "waiting for local inference resources", "WAITING_FOR_MODEL": "waiting for a model"}
            stale_cutoff = utcnow() - _dt.timedelta(hours=24)
            active_rows = db.query(job.status, job.updated_at).filter(job.status.in_(labels)).all()
            recent_counts = {}
            legacy_count = 0
            for st, upd in active_rows:
                if st in {"FAILED", "WAITING_FOR_CONFIGURATION"} and upd and upd < stale_cutoff:
                    legacy_count += 1
                else:
                    recent_counts[st] = recent_counts.get(st, 0) + 1
            problems = [f"{recent_counts[key]} {label}" for key, label in labels.items() if key in recent_counts]
            completed_rows = db.query(job.checkpoint_json).filter(job.status == "COMPLETED").all()
            partial_completed = 0
            for (ck_raw,) in completed_rows:
                try:
                    ck = json.loads(ck_raw or "{}")
                except Exception:
                    ck = {}
                if (
                    ck.get("outcome_status") == "COMPLETED_WITH_ISSUES"
                    or (ck.get("stage_states") or {}).get("extraction") == "PARTIAL"
                    or bool(ck.get("failed_extraction_document_ids"))
                ):
                    partial_completed += 1
            if partial_completed:
                problems.append(f"{partial_completed} completed with issues")
            legacy_note = f" ({legacy_count} historical jobs from earlier configurations can be archived in Job history.)" if legacy_count else ""
            if problems:
                record("Research jobs", "warning", "Jobs needing attention: " + ", ".join(problems) + "." + legacy_note)
            else:
                record("Research jobs", "ok", "No active failed, partial, or blocked jobs were found." + legacy_note)

            circuit = db.get(ProviderCircuitStateModel, "ollama:FORGER")
            extraction_cooling_down = bool(circuit and circuit.circuit_state == "OPEN"
                and circuit.cooldown_until and circuit.cooldown_until > utcnow())
            recent_extraction_ok = (
                db.query(AIRequestLogModel)
                .filter(AIRequestLogModel.task_type == "EXTRACTION", AIRequestLogModel.status.in_(["OK", "RECONCILED"]))
                .order_by(AIRequestLogModel.created_at.desc())
                .first()
            )
        except SQLAlchemyError:
            db.rollback()
            record("Application tables", "error", "The database responded, but the application tables could not be read. Check schema migrations and permissions.")

    groq_readiness = settings.evaluate_provider_readiness("groq", workload="FORGER")
    if groq_readiness["live_eligible"]:
        record(
            "Primary AI (Groq)",
            "ok",
            f"Groq is ready (chat: {settings.GROQ_MODEL}, extraction: {settings.GROQ_LIGHT_MODEL}) with local Ollama 4B ({settings.OLLAMA_PRIMARY_MODEL}) fallback.",
        )
    elif settings.GROQ_ENABLED:
        record(
            "Primary AI (Groq)",
            "warning",
            "Groq is enabled but blocked: " + "; ".join(groq_readiness["blockers"]) + f" Fallback: Ollama {settings.OLLAMA_PRIMARY_MODEL}.",
        )

    if not settings.OLLAMA_ENABLED:
        record("Local AI", "warning", "Ollama is disabled. Local 4B fallback is unavailable.")
    elif not (health := OllamaProviderAdapter().health_check()).get("healthy"):
        record("Local AI", "error", "The application could not reach Ollama. Check the local service and configured endpoint.")
    else:
        required = {settings.OLLAMA_PRIMARY_MODEL}
        missing = sorted(required - set(health["models"]))
        recent_note = (
            f" Last recorded extraction succeeded with {recent_extraction_ok.model} ({recent_extraction_ok.provider}) at {recent_extraction_ok.created_at.isoformat()}Z."
            if recent_extraction_ok else " No successful extraction is recorded yet."
        )
        err_note = f" ({recent_extraction_err_count} historical extraction errors logged.)" if recent_extraction_err_count else ""
        if missing:
            record("Local AI", "warning", "Ollama responded. Missing 4B fallback model: " + ", ".join(missing) + "." + recent_note)
        elif extraction_cooling_down:
            record("Local AI", "warning", f"Ollama {settings.OLLAMA_PRIMARY_MODEL} is reachable. Extraction is cooling down after repeated inference failures." + recent_note + err_note)
        else:
            record("Local AI", "ok", f"Ollama 4B fallback ({settings.OLLAMA_PRIMARY_MODEL}) is installed and ready." + recent_note + err_note)

    if not temp_storage.is_configured:
        record("Temporary source storage", "warning", "Supabase Storage is disabled or missing server-side configuration.")
    else:
        try:
            is_private = temp_storage.is_bucket_private()
            active_temp_docs = db.scalar(
                select(func.count()).select_from(DocumentRecord).where(
                    DocumentRecord.temp_storage_key.isnot(None), DocumentRecord.temp_deleted_at.is_(None)
                )
            ) or 0
        except Exception:
            record("Temporary source storage", "error", "The configured Supabase bucket could not be contacted. Check bucket access and server credentials.")
        else:
            if is_private:
                record("Temporary source storage", "ok", f"The configured Supabase bucket responded and is private ({active_temp_docs} active tracked temporary documents).")
            else:
                record("Temporary source storage", "error", "The configured bucket allows public access. Use a private bucket for research documents.")

    return {"checked_at": utcnow().isoformat() + "Z", "checks": checks}
