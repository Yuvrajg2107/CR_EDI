"""Standalone Continuous Forger Worker Process for ChainReaction of Innovation."""

import signal
import sys
import time

from app.agents.domain_manager import domain_manager
from app.agents.master_orchestrator import master_orchestrator
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal, init_db
from app.jobs.queue import job_queue
from app.jobs.workers import (
    run_discovery_and_collection_job,
    run_discovery_and_extraction_job,
    run_extraction_job,
)


def main() -> int:
    logger.info("Starting standalone Forger background worker...")
    init_db()
    with SessionLocal() as db:
        domain_manager.ensure_seeded(db)

    job_queue.register_handler("DISCOVERY_AND_EXTRACTION", run_discovery_and_extraction_job)
    job_queue.register_handler("DISCOVERY_AND_COLLECTION", run_discovery_and_collection_job)
    job_queue.register_handler("EXTRACTION", run_extraction_job)
    job_queue.recover_stale_jobs()
    job_queue.start_dispatcher(interval_seconds=15.0)

    stop_requested = False

    def _handle_signal(signum, _frame):
        nonlocal stop_requested
        logger.info(f"Standalone worker received signal {signum}; shutting down...")
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    if not settings.BACKGROUND_AGENTS_ENABLED:
        logger.warning(
            "BACKGROUND_AGENTS_ENABLED is false in .env. "
            "Standalone worker will stay idle/exit without starting autonomous cycles."
        )
        return 0

    res = master_orchestrator.start(owner="standalone_worker")
    if not res.get("started"):
        logger.warning(f"Standalone worker could not acquire scheduler lease: {res.get('message')}")
        return 1

    try:
        while not stop_requested:
            time.sleep(5)
    finally:
        master_orchestrator.stop(owner="standalone_worker")
        job_queue.shutdown(wait=False)
        logger.info("Standalone Forger background worker stopped cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

