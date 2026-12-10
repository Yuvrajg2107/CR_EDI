"""Persistent Background Job Queue with Leases, Heartbeats, Checkpoints, and Recovery."""

import datetime
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal
from app.models.database import ProcessingJobModel, WorkerRegistrationModel, utcnow

JOB_STATES = {
    "PENDING",
    "QUEUED",  # legacy alias treated as PENDING
    "RUNNING",
    "WAITING_FOR_QUOTA",
    "WAITING_FOR_NETWORK",
    "WAITING_FOR_CONFIGURATION",
    "WAITING_FOR_REVIEW",
    "WAITING_FOR_RESOURCES",
    "WAITING_FOR_MODEL",
    "PAUSED",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
}

ACTIVE_NON_TERMINAL_STATES = {
    "PENDING",
    "QUEUED",
    "RUNNING",
    "WAITING_FOR_QUOTA",
    "WAITING_FOR_NETWORK",
    "WAITING_FOR_RESOURCES",
    "WAITING_FOR_MODEL",
    "WAITING_FOR_CONFIGURATION",
    "WAITING_FOR_REVIEW",
    "PAUSED",
}


class JobDeferError(Exception):
    """Raised by a worker to transition a job into a resumable waiting state."""

    def __init__(
        self,
        target_status: str,
        message: str,
        retry_after_seconds: float = 60.0,
        quota_restriction_type: Optional[str] = None,
        checkpoint: Optional[Dict[str, Any]] = None,
        document_id: Optional[str] = None,
    ):
        super().__init__(message)
        self.target_status = target_status
        self.message = message
        self.retry_after_seconds = retry_after_seconds
        self.quota_restriction_type = quota_restriction_type
        self.checkpoint = checkpoint
        self.document_id = document_id


class PersistentJobQueue:
    """
    Persistent SQLite/SQL-backed job orchestrator supporting:
    - Idempotent submission with dedup_key
    - Priority & dependency ordering
    - Heartbeats, lease expiration, and crash recovery
    - Pause, Resume, Retry, Cancel, Graceful shutdown
    - Checkpointed resumable stages
    """

    LEASE_SECONDS = 180

    def __init__(
        self,
        max_workers: Optional[int] = None,
        session_factory: Optional[sessionmaker] = None,
        now_fn: Optional[Callable[[], datetime.datetime]] = None,
    ):
        self.max_workers = max(1, max_workers or settings.MAX_BACKGROUND_WORKERS)
        self._session_factory = session_factory or SessionLocal
        self._now = now_fn or utcnow
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="CR-Worker")
        self._registry: Dict[str, Callable] = {}
        self._active_flags: Dict[str, str] = {}  # job_id -> RUNNING | CANCEL | PAUSE
        self._lock = threading.Lock()
        self._shutdown = False
        self._dispatcher_stop = threading.Event()
        self._dispatcher_thread: Optional[threading.Thread] = None
        self._dispatcher_lock = threading.Lock()

    def register_handler(self, job_type: str, worker_func: Callable) -> None:
        self._registry[job_type] = worker_func

    def recover_stale_jobs(self) -> int:
        """Reset any jobs whose worker crashed or lease expired back to PENDING."""
        now = utcnow()
        recovered = 0
        with self._session_factory() as db:
            running = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "RUNNING").all()
            for job in running:
                with self._lock:
                    is_local_active = job.id in self._active_flags
                if is_local_active:
                    continue
                if job.lease_expires_at is None or job.lease_expires_at <= now:
                    if (job.attempt_count or 0) >= (job.max_attempts or 3):
                        job.status = "FAILED"
                        job.error_message = (job.error_message or "") + " [Exceeded max recovery attempts after worker interruption]"
                    else:
                        job.status = "PENDING"
                        job.worker_id = None
                        job.lease_expires_at = None
                        job.error_message = "Recovered after unexpected shutdown; resuming from checkpoint."
                    recovered += 1

            # Also normalize legacy QUEUED status
            legacy = db.query(ProcessingJobModel).filter(ProcessingJobModel.status == "QUEUED").all()
            for job in legacy:
                job.status = "PENDING"
            if recovered or legacy:
                db.commit()
        if recovered:
            logger.info(f"Recovered {recovered} stale interrupted background job(s).")
        return recovered

    def submit_job(
        self,
        job_type: str,
        query: str,
        worker_func: Optional[Callable[[str, Session, Callable[[int, str], None]], None]] = None,
        config: Optional[Dict[str, Any]] = None,
        agent_role: str = "background_worker",
        research_objective: Optional[str] = None,
        priority: int = 5,
        input_refs: Optional[Dict[str, Any]] = None,
        depends_on_job_id: Optional[str] = None,
        dedup_key: Optional[str] = None,
        auto_dispatch: bool = True,
    ) -> str:
        """Create persistent database job record (with deduplication) and optionally dispatch."""
        if worker_func is not None:
            self._registry[job_type] = worker_func

        with self._session_factory() as db:
            if dedup_key:
                if db.get_bind().dialect.name == "postgresql":
                    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                        {"key": f"chainreaction-job:{dedup_key}"})
                existing = (
                    db.query(ProcessingJobModel)
                    .filter(
                        ProcessingJobModel.dedup_key == dedup_key,
                        ProcessingJobModel.status.in_(list(ACTIVE_NON_TERMINAL_STATES)),
                    )
                    .first()
                )
                if existing:
                    logger.info(f"Duplicate job prevented for dedup_key='{dedup_key}'; reusing job {existing.id}")
                    return existing.id

            job_id = str(uuid.uuid4())
            job = ProcessingJobModel(
                id=job_id,
                job_type=job_type,
                query=query[:500],
                status="PENDING",
                progress_pct=0,
                config_json=json.dumps(config or {}),
                agent_role=agent_role,
                research_objective=research_objective or query,
                priority=priority,
                input_refs_json=json.dumps(input_refs or {}),
                current_stage="QUEUED",
                attempt_count=0,
                max_attempts=3,
                next_eligible_at=utcnow(),
                checkpoint_json=json.dumps({}),
                depends_on_job_id=depends_on_job_id,
                dedup_key=dedup_key,
            )
            db.add(job)
            db.commit()

        if auto_dispatch and worker_func is not None:
            self._dispatch_specific(job_id, worker_func)

        logger.info(f"Submitted persistent job {job_id} [{job_type}] priority={priority}: '{query[:80]}'")
        return job_id

    def _dispatch_specific(self, job_id: str, worker_func: Callable) -> None:
        with self._lock:
            if self._shutdown or job_id in self._active_flags:
                return
            self._active_flags[job_id] = "RUN"
        try:
            with self._session_factory() as db:
                if db.get_bind().dialect.name == "postgresql":
                    job = db.query(ProcessingJobModel).filter_by(id=job_id, status="PENDING").with_for_update(skip_locked=True).first()
                    if not job:
                        with self._lock:
                            self._active_flags.pop(job_id, None)
                        return
                    self._mark_claimed(job, self._now())
                    db.commit()
        except Exception:
            with self._lock:
                self._active_flags.pop(job_id, None)
            raise
        self.executor.submit(self._execute_wrapper, job_id, worker_func)

    def _mark_claimed(self, job: ProcessingJobModel, now: datetime.datetime) -> None:
        job.status = "RUNNING"
        job.worker_id = f"{settings.get_persistent_worker_id()}:{threading.current_thread().name}"
        job.heartbeat_at = now
        job.lease_expires_at = now + datetime.timedelta(seconds=self.LEASE_SECONDS)
        job.quota_restriction_type = None

    def dispatch_eligible_jobs(self, limit: int = 2) -> int:
        """Pick eligible PENDING or expired WAITING_FOR_* jobs and dispatch up to limit."""
        if self._shutdown:
            return 0
        now = self._now()
        claimed = []
        with self._session_factory() as db:
            q = (
                db.query(ProcessingJobModel)
                .filter(
                    ProcessingJobModel.status.in_(["PENDING", "WAITING_FOR_QUOTA", "WAITING_FOR_RESOURCES", "WAITING_FOR_MODEL", "WAITING_FOR_NETWORK"]),
                    (ProcessingJobModel.next_eligible_at.is_(None)) | (ProcessingJobModel.next_eligible_at <= now),
                )
                .order_by(ProcessingJobModel.priority.asc(), ProcessingJobModel.created_at.asc())
            )
            if db.bind and db.bind.dialect.name == "postgresql":
                q = q.with_for_update(skip_locked=True)
            candidates = q.limit(limit * 3).all()
            for job in candidates:
                if len(claimed) >= limit:
                    break
                if job.depends_on_job_id:
                    dep = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job.depends_on_job_id).first()
                    if dep and dep.status != "COMPLETED":
                        continue
                handler = self._registry.get(job.job_type)
                if not handler:
                    continue
                with self._lock:
                    if job.id in self._active_flags:
                        continue
                    self._active_flags[job.id] = "RUN"
                self._mark_claimed(job, now)
                claimed.append((job.id, handler))
            try:
                db.commit()
            except Exception:
                with self._lock:
                    for job_id, _handler in claimed:
                        self._active_flags.pop(job_id, None)
                raise
        for job_id, handler in claimed:
            self.executor.submit(self._execute_wrapper, job_id, handler)
        return len(claimed)

    def _execute_wrapper(self, job_id: str, worker_func: Callable) -> None:
        worker_id = f"{settings.get_persistent_worker_id()}:{threading.current_thread().name}"
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job or job.status in {"CANCELLED", "COMPLETED", "PAUSED"}:
                with self._lock:
                    self._active_flags.pop(job_id, None)
                return
            now = utcnow()
            job.status = "RUNNING"
            job.worker_id = worker_id
            job.heartbeat_at = now
            job.lease_expires_at = now + datetime.timedelta(seconds=self.LEASE_SECONDS)
            job.attempt_count = (job.attempt_count or 0) + 1
            if job.progress_pct < 5:
                job.progress_pct = 5
            reg = db.query(WorkerRegistrationModel).filter(WorkerRegistrationModel.worker_id == settings.get_persistent_worker_id()).first()
            if reg:
                reg.current_job_id = job_id
                reg.last_heartbeat_at = now
                reg.status = "WORKING"
            db.commit()

        def progress_updater(pct: int, msg: str = "", stage: Optional[str] = None, checkpoint: Optional[Dict[str, Any]] = None):
            with self._lock:
                flag = self._active_flags.get(job_id, "RUN")
            if flag == "CANCEL":
                raise InterruptedError("Job cancelled by user.")
            if flag == "PAUSE":
                raise JobDeferError("PAUSED", "Job paused by user.", retry_after_seconds=0)

            with self._session_factory() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j:
                    if j.status == "CANCELLED":
                        raise InterruptedError("Job cancelled by user.")
                    if j.status == "PAUSED":
                        raise JobDeferError("PAUSED", "Job paused by user.", retry_after_seconds=0)
                    now_hb = utcnow()
                    j.progress_pct = min(100, max(0, pct))
                    j.heartbeat_at = now_hb
                    j.lease_expires_at = now_hb + datetime.timedelta(seconds=self.LEASE_SECONDS)
                    if stage:
                        j.current_stage = stage
                    if msg:
                        j.error_message = None if j.status == "RUNNING" else j.error_message
                    if checkpoint is not None:
                        j.checkpoint_json = json.dumps(checkpoint)
                    db.commit()

        try:
            with self._session_factory() as db:
                worker_func(job_id, db, progress_updater)

            with self._session_factory() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j and j.status == "RUNNING":
                    j.status = "COMPLETED"
                    j.progress_pct = 100
                    j.current_stage = "COMPLETED"
                    j.completed_at = utcnow()
                    j.lease_expires_at = None
                    j.quota_restriction_type = None
                    db.commit()
            logger.info(f"Job {job_id} completed.")

        except JobDeferError as defer:
            with self._session_factory() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j and j.status != "CANCELLED":
                    j.status = defer.target_status
                    j.error_message = defer.message[:500]
                    j.lease_expires_at = None
                    if defer.quota_restriction_type:
                        j.quota_restriction_type = defer.quota_restriction_type
                    if defer.document_id:
                        j.document_id = defer.document_id
                    if defer.checkpoint is not None:
                        j.checkpoint_json = json.dumps(defer.checkpoint)
                    if defer.retry_after_seconds > 0:
                        j.next_eligible_at = self._now() + datetime.timedelta(seconds=defer.retry_after_seconds)
                    db.commit()
            logger.info(f"Job {job_id} deferred to {defer.target_status}: {defer.message}")

        except InterruptedError:
            with self._session_factory() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j:
                    j.status = "CANCELLED"
                    j.lease_expires_at = None
                    db.commit()
            logger.info(f"Job {job_id} cancelled.")

        except Exception as exc:
            logger.error(f"Job {job_id} failed: {exc}")
            with self._session_factory() as db:
                j = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
                if j:
                    j.status = "FAILED"
                    j.error_message = str(exc)[:1000]
                    j.lease_expires_at = None
                    db.commit()
        finally:
            with self._lock:
                self._active_flags.pop(job_id, None)

    def pause_job(self, job_id: str) -> bool:
        with self._lock:
            if job_id in self._active_flags:
                self._active_flags[job_id] = "PAUSE"
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job or job.status in {"COMPLETED", "CANCELLED"}:
                return False
            job.status = "PAUSED"
            db.commit()
            return True

    def resume_job(self, job_id: str) -> bool:
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job or job.status in {"COMPLETED", "CANCELLED"}:
                return False
            job.status = "PENDING"
            job.next_eligible_at = utcnow()
            job_type = job.job_type
            db.commit()
        handler = self._registry.get(job_type)
        if handler:
            self._dispatch_specific(job_id, handler)
        return True

    def retry_job(self, job_id: str, failed_only: bool = False) -> bool:
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job:
                return False
            checkpoint = {}
            if job.checkpoint_json:
                try:
                    checkpoint = json.loads(job.checkpoint_json)
                except Exception:
                    checkpoint = {}
            has_failed_docs = bool(checkpoint.get("failed_extraction_document_ids")) or (
                (checkpoint.get("stage_states") or {}).get("extraction") == "PARTIAL"
            )
            allowed_statuses = {"FAILED", "CANCELLED", "WAITING_FOR_QUOTA", "WAITING_FOR_NETWORK", "WAITING_FOR_CONFIGURATION"}
            if job.status not in allowed_statuses and not (job.status == "COMPLETED" and has_failed_docs):
                return False
            if failed_only or (job.status == "COMPLETED" and has_failed_docs):
                checkpoint["retry_failed_only"] = True
                job.checkpoint_json = json.dumps(checkpoint)
                job.completed_at = None
            job.status = "PENDING"
            job.error_message = None
            job.next_eligible_at = utcnow()
            if (job.attempt_count or 0) >= (job.max_attempts or 3):
                job.max_attempts = (job.attempt_count or 0) + 2
            job_type = job.job_type
            db.commit()
        handler = self._registry.get(job_type)
        if handler:
            self._dispatch_specific(job_id, handler)
        return True

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            if job_id in self._active_flags:
                self._active_flags[job_id] = "CANCEL"
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if job:
                job.status = "CANCELLED"
                job.lease_expires_at = None
                db.commit()
                return True
        return False

    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._session_factory() as db:
            job = db.query(ProcessingJobModel).filter(ProcessingJobModel.id == job_id).first()
            if not job:
                return None
            return self._serialize_job(job)

    def list_jobs(self, limit: int = 30, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._session_factory() as db:
            q = db.query(ProcessingJobModel)
            if status:
                q = q.filter(ProcessingJobModel.status == status)
            rows = q.order_by(ProcessingJobModel.created_at.desc()).limit(limit).all()
            return [self._serialize_job(j) for j in rows]

    @staticmethod
    def _serialize_job(job: ProcessingJobModel) -> Dict[str, Any]:
        checkpoint = {}
        if job.checkpoint_json:
            try:
                checkpoint = json.loads(job.checkpoint_json)
            except Exception:
                checkpoint = {}
        stage_states = checkpoint.get("stage_states") or {}
        has_partial = (
            checkpoint.get("outcome_status") == "COMPLETED_WITH_ISSUES"
            or stage_states.get("extraction") == "PARTIAL"
            or bool(checkpoint.get("failed_extraction_document_ids"))
        )
        outcome_status = (
            "COMPLETED_WITH_ISSUES" if (job.status == "COMPLETED" and has_partial) else job.status
        )
        display_status = "Completed with issues" if outcome_status == "COMPLETED_WITH_ISSUES" else job.status
        return {
            "id": job.id,
            "job_type": job.job_type,
            "agent_role": job.agent_role,
            "query": job.query,
            "research_objective": job.research_objective,
            "priority": job.priority,
            "status": job.status,
            "outcome_status": outcome_status,
            "display_status": display_status,
            "current_stage": job.current_stage,
            "progress_pct": job.progress_pct,
            "total_items": job.total_items,
            "processed_items": job.processed_items,
            "attempt_count": job.attempt_count,
            "error_message": job.error_message,
            "document_id": job.document_id,
            "quota_restriction_type": job.quota_restriction_type,
            "checkpoint": checkpoint,
            "outcome_summary": checkpoint.get("outcome_summary"),
            "document_outcomes": checkpoint.get("document_outcomes") or {},
            "next_eligible_at": job.next_eligible_at.isoformat() + "Z"
            if job.next_eligible_at and job.status.startswith("WAITING_FOR_") else None,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        }

    def start_dispatcher(self, interval_seconds: float = 15.0) -> None:
        """Start periodic background dispatcher to automatically resume WAITING_FOR_QUOTA jobs."""
        with self._dispatcher_lock:
            if self._dispatcher_thread and self._dispatcher_thread.is_alive():
                return
            self._dispatcher_stop.clear()

            def _loop():
                logger.info("PersistentJobQueue background dispatcher started.")
                while not self._dispatcher_stop.is_set() and not self._shutdown:
                    try:
                        self.dispatch_eligible_jobs(limit=self.max_workers)
                    except Exception as exc:
                        logger.warning(f"Job dispatcher warning: {exc}")
                    self._dispatcher_stop.wait(timeout=max(2.0, interval_seconds))
                logger.info("PersistentJobQueue background dispatcher stopped.")

            self._dispatcher_thread = threading.Thread(
                target=_loop,
                name="CR-JobDispatcher",
                daemon=True,
            )
            self._dispatcher_thread.start()

    def shutdown(self, wait: bool = False) -> None:
        self._shutdown = True
        self._dispatcher_stop.set()
        with self._lock:
            for jid in list(self._active_flags.keys()):
                self._active_flags[jid] = "PAUSE"
        self.executor.shutdown(wait=wait)


job_queue = PersistentJobQueue(max_workers=settings.MAX_BACKGROUND_WORKERS)
