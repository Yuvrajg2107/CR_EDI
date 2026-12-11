"""FastAPI startup, private-team access, and application health."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError, TimeoutError as DatabaseTimeoutError

from app.agents.db_integrator import database_integration_agent
from app.agents.domain_manager import domain_manager
from app.agents.master_orchestrator import master_orchestrator
from app.api.routes import router as api_router
from app.core.access import enforce_access, validate_deployment
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal, init_db
from app.jobs.queue import job_queue
from app.jobs.workers import (
    run_discovery_and_collection_job,
    run_discovery_and_extraction_job,
    run_extraction_job,
)
from app.models.database import ResearchHistoryModel
from app.validation.data_quality import quarantine_unverified_legacy_records


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_deployment()
    logger.info("Initializing ChainReaction database and graph.")
    if not settings.is_vercel:
        init_db()
        with SessionLocal() as db:
            domain_manager.ensure_seeded(db)
            if not settings.is_postgresql:
                # Local instances own their run history. Other workers may still own shared runs.
                stale_runs = db.query(ResearchHistoryModel).filter_by(outcome_status="RUNNING").all()
                for run in stale_runs:
                    run.outcome_status = "INTERRUPTED_ON_RESTART"
                    run.outcome_summary = (run.outcome_summary or "") + " [Interrupted by server restart]"
                if stale_runs:
                    db.commit()
                quarantine_unverified_legacy_records(db)
            database_integration_agent.sync_approved_to_graph(db)

    job_queue.register_handler("DISCOVERY_AND_EXTRACTION", run_discovery_and_extraction_job)
    job_queue.register_handler("DISCOVERY_AND_COLLECTION", run_discovery_and_collection_job)
    job_queue.register_handler("EXTRACTION", run_extraction_job)
    if not settings.is_vercel:
        job_queue.recover_stale_jobs()
        job_queue.start_dispatcher(interval_seconds=15.0)
        if settings.BACKGROUND_AGENTS_ENABLED and settings.BACKGROUND_AUTO_START:
            master_orchestrator.start(owner="web_server")

    logger.info("System startup complete.")
    try:
        yield
    finally:
        if not settings.is_vercel:
            master_orchestrator.stop(owner="web_server")
            job_queue.shutdown(wait=False)


app = FastAPI(title=settings.APP_NAME, version=settings.VERSION, lifespan=lifespan)
_vercel_bootstrapped = False


@app.middleware("http")
async def _vercel_lazy_bootstrap(request, call_next):
    global _vercel_bootstrapped
    if settings.is_vercel and not _vercel_bootstrapped and request.url.path.startswith(settings.API_V1_STR):
        _vercel_bootstrapped = True
        try:
            if not settings.is_postgresql:
                init_db()
            with SessionLocal() as db:
                if not settings.is_postgresql:
                    domain_manager.ensure_seeded(db)
                database_integration_agent.sync_approved_to_graph(db)
        except Exception as exc:
            logger.warning(f"Serverless lazy graph sync skipped: {exc}")
    return await call_next(request)


app.middleware("http")(enforce_access)
app.include_router(api_router, prefix=settings.API_V1_STR)

WEB_DIR = Path(__file__).parent / "web"


@app.exception_handler(OperationalError)
@app.exception_handler(DatabaseTimeoutError)
async def database_unavailable(_request, _error):
    return JSONResponse({"detail": "The database connection is temporarily unavailable. Retry when connectivity returns."}, status_code=503)


@app.get("/healthz", include_in_schema=False)
def check_health():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    from fastapi.responses import Response
    return Response(status_code=204)


@app.get("/")
def serve_index():
    return FileResponse(WEB_DIR / "index.html")
