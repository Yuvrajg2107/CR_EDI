"""Persistent Job Queue with SQLite/Postgres backing, progress tracking, and worker management."""

import json
import threading
import time
import uuid
from typing import Optional, Dict, Any, Callable
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.orm import Session
from app.database.session import SessionLocal
from app.models.database import ProcessingJobModel
from app.core.config import settings
from app.core.logging_config import logger


class PersistentJobQueue:
    """Persistent job manager that schedules and tracks discovery, extraction, and reasoning jobs."""
    
    def __init__(self, max_workers: int = 4):
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="CR-Worker")
        self._running_jobs: Dict[str, bool] = {}
        self._lock = threading.Lock()

    def submit_job(
        self,
        job_type: str,
        query: str,
        worker_func: Callable[[str, Session, Callable[[int, str], None]], None],
        config: Optional[Dict[str, Any]] = None
    ) -> str:
        """Create persistent database job record and dispatch to thread pool."""
        job_id = str(uuid.uuid4())
        
        with SessionLocal() as db:
            job = ProcessingJobModel(
                id=job_id,
                job_type=job_type,
                query=query,
                status="QUEUED",
                progress_pct=0,
                config_json=json.dumps(config or {})
            )
            db.add(job)
            db.commit()

        with self._lock:
            self._running_jobs[job_id] = True

        self.executor.submit(self._execute_wrapper, job_id, worker_func)
        logger.info(f"Submitted persistent job {job_id} [{job_type}] for query: '{query}'")
        return job_id

    def _execute_wrapper(self, job_id: str, worker_func: Callable):
        with SessionLocal() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job:
                return
            job.status = "RUNNING"
            job.progress_pct = 5
            db.commit()

        def progress_updater(pct: int, msg: str = ""):
            # Check if cancelled
            with self._lock:
                if not self._running_jobs.get(job_id, True):
                    raise InterruptedError("Job cancelled by user.")
                    
            with SessionLocal() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j and j.status != "CANCELLED":
                    j.progress_pct = min(100, max(0, pct))
                    db.commit()

        try:
            with SessionLocal() as db:
                worker_func(job_id, db, progress_updater)
                
            with SessionLocal() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j and j.status != "CANCELLED":
                    j.status = "COMPLETED"
                    j.progress_pct = 100
                    db.commit()
            logger.info(f"Job {job_id} successfully completed.")

        except InterruptedError:
            with SessionLocal() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j:
                    j.status = "CANCELLED"
                    db.commit()
            logger.info(f"Job {job_id} was cancelled.")

        except Exception as e:
            logger.error(f"Job {job_id} encountered error: {e}")
            with SessionLocal() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j:
                    j.status = "FAILED"
                    j.error_message = str(e)
                    db.commit()

        finally:
            with self._lock:
                self._running_jobs.pop(job_id, None)

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            if job_id in self._running_jobs:
                self._running_jobs[job_id] = False
                
        with SessionLocal() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if job:
                job.status = "CANCELLED"
                db.commit()
                return True
        return False

    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        with SessionLocal() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job:
                return None
            return {
                "id": job.id,
                "job_type": job.job_type,
                "query": job.query,
                "status": job.status,
                "progress_pct": job.progress_pct,
                "error_message": job.error_message,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None
            }


job_queue = PersistentJobQueue(max_workers=settings.MAX_WORKER_CONCURRENCY)
