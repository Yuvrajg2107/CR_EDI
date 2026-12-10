"""Persistent, Atomic Workload-Scoped API Quota, Budget, and Circuit-Breaker Management."""

import datetime
import hashlib
import re
import threading
import uuid
from typing import Any, Callable, Dict, Optional, Tuple
from sqlalchemy import func
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.core.logging_config import logger
from app.database.session import SessionLocal
from app.models.database import (
    AIRequestLogModel,
    ProviderCircuitStateModel,
    QuotaReservationModel,
    QuotaUsageWindowModel,
    utcnow,
)


def estimate_tokens_from_text(text: str) -> int:
    """Conservative token estimator (~4 chars per token + overhead)."""
    if not text:
        return 1
    return max(1, (len(text) + 3) // 4)


def _parse_reset_seconds(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().lower()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        pass
    total = 0.0
    matched = False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", s):
        matched = True
        v = float(num)
        if unit == "ms":
            total += v / 1000.0
        elif unit == "s":
            total += v
        elif unit == "m":
            total += v * 60.0
        elif unit == "h":
            total += v * 3600.0
    return total if matched else None


class PersistentQuotaManager:
    """
    Thread-safe, DB-persistent quota and circuit-breaker manager enforcing
    strict workload isolation between Gemini CHAT and Gemini FORGER.
    """

    STALE_RESERVATION_MINUTES = 10
    CIRCUIT_FAILURE_THRESHOLD = 4
    CIRCUIT_COOLDOWN_SECONDS = 120

    def __init__(
        self,
        session_factory: Optional[sessionmaker] = None,
        now_fn: Optional[Callable[[], datetime.datetime]] = None,
    ):
        self._session_factory = session_factory or SessionLocal
        self._lock = threading.Lock()
        self._now = now_fn or utcnow

    def _effective_limit(self, raw_limit: Optional[int]) -> Optional[int]:
        if raw_limit is None:
            return None
        if raw_limit <= 0:
            return 0
        reserve_pct = min(max(settings.API_QUOTA_SAFETY_RESERVE_PERCENT, 0), 90)
        eff = int(raw_limit * (100 - reserve_pct) / 100.0)
        return max(1, eff)

    @staticmethod
    def resolve_scope(provider: str, workload: str) -> str:
        p = provider.strip().lower()
        w = workload.strip().upper()
        if p in ("gemini_chat", "gemini_forger"):
            return f"gemini:{'CHAT' if 'chat' in p else 'FORGER'}"
        if p == "gemini":
            return f"gemini:{w}"
        if p == "groq":
            key = (settings.GROQ_API_KEY or "").strip()
            fingerprint = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] if key else "unconfigured"
            return f"groq:{fingerprint}"
        return f"{p}:{w}"

    def _expire_stale_reservations(self, db, now: datetime.datetime) -> None:
        cutoff = now - datetime.timedelta(minutes=self.STALE_RESERVATION_MINUTES)
        stale = (
            db.query(QuotaReservationModel)
            .filter(
                QuotaReservationModel.status == "RESERVED",
                QuotaReservationModel.created_at < cutoff,
            )
            .all()
        )
        for res in stale:
            res.status = "TIMED_OUT_CONSERVATIVE"
            res.reconciled_at = now
            logger.warning(f"Conservatively reconciled stale quota reservation {res.id} ({res.quota_scope}/{res.model}).")

    def _get_or_create_day_window(
        self, db, provider: str, workload: str, quota_scope: str, model: str, now: datetime.datetime
    ) -> QuotaUsageWindowModel:
        day_key = f"{quota_scope}:{model}:{now.strftime('%Y-%m-%d')}"[:80]
        win = (
            db.query(QuotaUsageWindowModel)
            .filter(
                QuotaUsageWindowModel.window_type == "DAY",
                QuotaUsageWindowModel.window_key == day_key,
            )
            .first()
        )
        if not win:
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + datetime.timedelta(days=1)
            win = QuotaUsageWindowModel(
                provider=provider,
                workload=workload,
                quota_scope=quota_scope,
                model=model,
                window_type="DAY",
                window_key=day_key,
                window_start=start,
                window_end=end,
                requests_used=0,
                requests_reserved=0,
                tokens_used=0,
                tokens_reserved=0,
            )
            db.add(win)
            db.flush()
        return win

    def check_and_reserve(
        self,
        provider: str,
        model: str,
        agent_role: str,
        task_type: str,
        estimated_input_tokens: int,
        reserved_output_tokens: int,
        job_id: Optional[str] = None,
        request_id: Optional[str] = None,
        workload: str = "FORGER",
        quota_scope: Optional[str] = None,
        is_retry: bool = False,
    ) -> Tuple[bool, Optional[str], Dict[str, Any]]:
        """
        Atomically check circuit breakers, oversized-request guard, RPM, provider-specific TPM,
        RPD (including FORGER retry reserve), and TPD for the specified workload/quota_scope.
        """
        p = provider.strip().lower()
        w = workload.strip().upper()
        scope = quota_scope or self.resolve_scope(p, w)
        req_id = request_id if request_id and len(request_id) <= 36 else str(uuid.uuid4())
        is_gemini_scope = p in ("gemini", "gemini_chat", "gemini_forger") or scope.startswith("gemini:")
        reserved_tpm_tokens = max(1, estimated_input_tokens) if is_gemini_scope else max(1, estimated_input_tokens + reserved_output_tokens)
        reserved_total = max(1, estimated_input_tokens + reserved_output_tokens)

        with self._lock:
            with self._session_factory() as db:
                now = self._now()
                self._expire_stale_reservations(db, now)

                # 1. Check circuit breaker (scoped per provider/workload)
                circuit = (
                    db.query(ProviderCircuitStateModel)
                    .filter(ProviderCircuitStateModel.provider == scope)
                    .first()
                )
                if circuit and circuit.circuit_state == "OPEN":
                    if circuit.last_error_category == "AUTH_ERROR" and p != "groq":
                        return False, None, {
                            "reason": "AUTH_ERROR",
                            "message": f"Scope '{scope}' blocked due to authentication failure. Update credentials to reset.",
                            "retry_after_seconds": None,
                        }
                    if circuit.cooldown_until and now < circuit.cooldown_until:
                        wait_s = max(1.0, (circuit.cooldown_until - now).total_seconds())
                        return False, None, {
                            "reason": "CIRCUIT_OPEN",
                            "message": f"Circuit breaker open for '{scope}' until {circuit.cooldown_until.isoformat()}Z.",
                            "retry_after_seconds": round(wait_s, 1),
                        }
                    circuit.circuit_state = "HALF_OPEN"

                # 2. Load workload-specific limits
                limits = settings.get_provider_quota_config(p, workload=w)
                rpm_cap = self._effective_limit(limits.get("rpm"))
                rpd_cap = self._effective_limit(limits.get("rpd"))
                tpm_cap = self._effective_limit(limits.get("tpm"))
                tpd_cap = self._effective_limit(limits.get("tpd"))

                # Oversized single-request guard (never defer indefinitely if request can never fit)
                if (tpm_cap is not None and reserved_tpm_tokens > tpm_cap) or (
                    tpd_cap is not None and reserved_total > tpd_cap
                ):
                    return False, None, {
                        "reason": "REQUEST_TOO_LARGE",
                        "message": (
                            f"Single request ({reserved_tpm_tokens} TPM-counted / {reserved_total} total tokens) exceeds effective {scope} "
                            f"TPM/TPD cap ({tpm_cap}/{tpd_cap}); reduce chunk or output budget."
                        ),
                        "retry_after_seconds": None,
                    }

                # Rolling 60s window for this scope
                one_min_ago = now - datetime.timedelta(seconds=60)
                recent_rows = (
                    db.query(QuotaReservationModel)
                    .filter(
                        QuotaReservationModel.quota_scope == scope,
                        QuotaReservationModel.created_at >= one_min_ago,
                        QuotaReservationModel.status.in_(["RESERVED", "RECONCILED", "TIMED_OUT_CONSERVATIVE"]),
                    )
                    .all()
                )
                min_reqs = len(recent_rows)
                if is_gemini_scope:
                    # Gemini TPM applies to input tokens (prompt_token_count)
                    min_tokens = sum(
                        (r.actual_input_tokens if r.actual_input_tokens is not None else r.estimated_input_tokens)
                        if r.status == "RECONCILED"
                        else (r.estimated_input_tokens or r.reserved_total_tokens)
                        for r in recent_rows
                    )
                else:
                    min_tokens = sum(
                        (r.actual_input_tokens if r.actual_input_tokens is not None else r.estimated_input_tokens)
                        + (r.actual_output_tokens if r.actual_output_tokens is not None else r.reserved_output_tokens)
                        + (r.reasoning_tokens or 0)
                        if r.status == "RECONCILED"
                        else r.reserved_total_tokens
                        for r in recent_rows
                    )

                if rpm_cap is not None and min_reqs + 1 > rpm_cap:
                    oldest = min((r.created_at for r in recent_rows), default=now)
                    wait_s = max(1.0, 60.0 - (now - oldest).total_seconds())
                    db.commit()
                    return False, None, {
                        "reason": "RPM_LIMIT",
                        "message": f"{scope} RPM cap reached ({min_reqs}/{rpm_cap} effective).",
                        "retry_after_seconds": round(wait_s, 1),
                    }

                if tpm_cap is not None and min_tokens + reserved_tpm_tokens > tpm_cap:
                    oldest = min((r.created_at for r in recent_rows), default=now)
                    wait_s = max(1.0, 60.0 - (now - oldest).total_seconds())
                    db.commit()
                    return False, None, {
                        "reason": "TPM_LIMIT",
                        "message": f"{scope} TPM cap reached ({min_tokens}+{reserved_tpm_tokens}>{tpm_cap} effective).",
                        "retry_after_seconds": round(wait_s, 1),
                    }

                # Rolling 24h window for this scope
                day_ago = now - datetime.timedelta(hours=24)
                day_rows = (
                    db.query(QuotaReservationModel)
                    .filter(
                        QuotaReservationModel.quota_scope == scope,
                        QuotaReservationModel.created_at >= day_ago,
                        QuotaReservationModel.status.in_(["RESERVED", "RECONCILED", "TIMED_OUT_CONSERVATIVE"]),
                    )
                    .all()
                )
                day_reqs = len(day_rows)
                day_tokens = sum(
                    (r.actual_input_tokens if r.actual_input_tokens is not None else r.estimated_input_tokens)
                    + (r.actual_output_tokens if r.actual_output_tokens is not None else r.reserved_output_tokens)
                    + (r.reasoning_tokens or 0)
                    if r.status == "RECONCILED"
                    else r.reserved_total_tokens
                    for r in day_rows
                )

                if rpd_cap is not None and day_reqs + 1 > rpd_cap:
                    oldest = min((r.created_at for r in day_rows), default=now)
                    wait_s = max(60.0, 86400.0 - (now - oldest).total_seconds())
                    db.commit()
                    return False, None, {
                        "reason": "RPD_LIMIT",
                        "message": f"{scope} daily request cap reached ({day_reqs}/{rpd_cap} effective).",
                        "retry_after_seconds": round(wait_s, 1),
                    }

                # Reserve essential retry capacity for FORGER when daily cap is configured
                if w == "FORGER" and rpd_cap is not None and rpd_cap >= 4 and not is_retry:
                    retry_reserve = max(1, min(2, rpd_cap // 8))
                    if day_reqs + 1 > (rpd_cap - retry_reserve):
                        oldest = min((r.created_at for r in day_rows), default=now)
                        wait_s = max(60.0, 86400.0 - (now - oldest).total_seconds())
                        db.commit()
                        return False, None, {
                            "reason": "RPD_RETRY_RESERVE",
                            "message": (
                                f"{scope} daily non-retry budget reached ({day_reqs}/{rpd_cap - retry_reserve}; "
                                f"{retry_reserve} reserved for retries)."
                            ),
                            "retry_after_seconds": round(wait_s, 1),
                        }

                if tpd_cap is not None and day_tokens + reserved_total > tpd_cap:
                    oldest = min((r.created_at for r in day_rows), default=now)
                    wait_s = max(60.0, 86400.0 - (now - oldest).total_seconds())
                    db.commit()
                    return False, None, {
                        "reason": "TPD_LIMIT",
                        "message": f"{scope} daily token budget reached ({day_tokens}+{reserved_total}>{tpd_cap} effective).",
                        "retry_after_seconds": round(wait_s, 1),
                    }

                # 3. Create reservation atomically (ensure unique reservation PK across fallbacks/retries)
                if db.get(QuotaReservationModel, req_id) is not None:
                    req_id = str(uuid.uuid4())
                win = self._get_or_create_day_window(db, p, w, scope, model, now)
                win.requests_reserved += 1
                win.tokens_reserved += reserved_total

                reservation = QuotaReservationModel(
                    id=req_id,
                    provider=p,
                    workload=w,
                    quota_scope=scope,
                    model=model,
                    agent_role=agent_role,
                    job_id=job_id,
                    task_type=task_type,
                    estimated_input_tokens=estimated_input_tokens,
                    reserved_output_tokens=reserved_output_tokens,
                    reserved_total_tokens=reserved_total,
                    status="RESERVED",
                    created_at=now,
                )
                db.add(reservation)
                db.commit()

                return True, req_id, {
                    "reason": "OK",
                    "quota_scope": scope,
                    "reserved_total_tokens": reserved_total,
                    "day_requests_after": day_reqs + 1,
                    "day_tokens_after": day_tokens + reserved_total,
                }

    def reconcile(
        self,
        reservation_id: str,
        status: str,
        actual_input_tokens: Optional[int] = None,
        actual_output_tokens: Optional[int] = None,
        reasoning_tokens: Optional[int] = None,
        error_category: str = "NONE",
        error_message: Optional[str] = None,
        rate_limit_headers: Optional[Dict[str, Any]] = None,
        duration_ms: int = 0,
        retry_count: int = 0,
        request_purpose: Optional[str] = None,
    ) -> None:
        with self._lock:
            with self._session_factory() as db:
                now = self._now()
                res = db.query(QuotaReservationModel).filter(QuotaReservationModel.id == reservation_id).first()
                if not res:
                    return

                res.reconciled_at = now
                scope = res.quota_scope or self.resolve_scope(res.provider, res.workload or "FORGER")
                win = self._get_or_create_day_window(
                    db, res.provider, res.workload or "FORGER", scope, res.model, res.created_at
                )
                win.requests_reserved = max(0, win.requests_reserved - 1)
                win.tokens_reserved = max(0, win.tokens_reserved - res.reserved_total_tokens)

                if status == "RELEASED":
                    res.status = "RELEASED"
                elif status == "TIMED_OUT_CONSERVATIVE":
                    res.status = "TIMED_OUT_CONSERVATIVE"
                    win.requests_used += 1
                    win.tokens_used += res.reserved_total_tokens
                else:
                    res.status = "RECONCILED"
                    in_tok = actual_input_tokens if actual_input_tokens is not None else res.estimated_input_tokens
                    out_tok = actual_output_tokens if actual_output_tokens is not None else res.reserved_output_tokens
                    reas_tok = reasoning_tokens or 0
                    res.actual_input_tokens = in_tok
                    res.actual_output_tokens = out_tok
                    res.reasoning_tokens = reas_tok
                    win.requests_used += 1
                    win.tokens_used += max(1, in_tok + out_tok + reas_tok)

                hdrs = rate_limit_headers or {}
                if "remaining_requests" in hdrs and hdrs["remaining_requests"] is not None:
                    win.provider_remaining_requests = int(hdrs["remaining_requests"])
                if "remaining_tokens" in hdrs and hdrs["remaining_tokens"] is not None:
                    win.provider_remaining_tokens = int(hdrs["remaining_tokens"])
                reset_sec = _parse_reset_seconds(hdrs.get("reset_requests") or hdrs.get("retry_after"))
                if reset_sec is not None:
                    win.provider_reset_at = now + datetime.timedelta(seconds=reset_sec)

                circuit = (
                    db.query(ProviderCircuitStateModel)
                    .filter(ProviderCircuitStateModel.provider == scope)
                    .first()
                )
                if not circuit:
                    circuit = ProviderCircuitStateModel(
                        provider=scope,
                        workload=res.workload or "FORGER",
                        model=res.model,
                        circuit_state="CLOSED",
                        consecutive_failures=0,
                    )
                    db.add(circuit)

                circuit.model = res.model
                cur_failures = circuit.consecutive_failures or 0
                if error_category in ("NONE", ""):
                    circuit.circuit_state = "CLOSED"
                    circuit.consecutive_failures = 0
                    circuit.last_success_at = now
                    circuit.last_error_category = None
                    circuit.last_error_message = None
                    circuit.cooldown_until = None
                elif error_category == "AUTH_ERROR":
                    circuit.circuit_state = "OPEN"
                    circuit.consecutive_failures = cur_failures + 1
                    circuit.last_error_category = "AUTH_ERROR"
                    circuit.last_error_message = (error_message or "Authentication failed")[:500]
                    circuit.cooldown_until = (
                        now + datetime.timedelta(seconds=self.CIRCUIT_COOLDOWN_SECONDS)
                        if res.provider == "groq" else None
                    )
                elif error_category == "RATE_LIMITED":
                    circuit.consecutive_failures = cur_failures + 1
                    circuit.last_rate_limit_at = now
                    circuit.last_error_category = "RATE_LIMITED"
                    circuit.last_error_message = (error_message or "Rate limited")[:500]
                    if res.provider != "ollama":
                        retry_sec = _parse_reset_seconds(hdrs.get("retry_after"))
                        cooldown = retry_sec if retry_sec is not None else (reset_sec or 60.0)
                        circuit.circuit_state = "OPEN"
                        circuit.cooldown_until = now + datetime.timedelta(seconds=max(5.0, cooldown))
                elif error_category == "INVALID_RESPONSE" and res.provider == "ollama":
                    circuit.last_error_category = "INVALID_RESPONSE"
                    circuit.last_error_message = (error_message or "")[:500]
                else:
                    circuit.consecutive_failures = cur_failures + 1
                    circuit.last_error_category = error_category
                    circuit.last_error_message = (error_message or "")[:500]
                    if circuit.consecutive_failures >= self.CIRCUIT_FAILURE_THRESHOLD:
                        circuit.circuit_state = "OPEN"
                        circuit.cooldown_until = now + datetime.timedelta(seconds=self.CIRCUIT_COOLDOWN_SECONDS)

                db.add(
                    AIRequestLogModel(
                        request_id=res.id,
                        provider=res.provider,
                        workload=res.workload or "FORGER",
                        quota_scope=scope,
                        model=res.model,
                        agent_role=res.agent_role,
                        job_id=res.job_id,
                        task_type=res.task_type,
                        request_purpose=request_purpose,
                        input_token_estimate=res.estimated_input_tokens,
                        actual_input_tokens=res.actual_input_tokens,
                        actual_output_tokens=res.actual_output_tokens,
                        reasoning_tokens=res.reasoning_tokens,
                        execution_duration_ms=duration_ms,
                        status=status,
                        error_category=error_category,
                        error_message=(error_message or "")[:500] if error_message else None,
                        retry_count=retry_count,
                    )
                )
                db.commit()

    def reset_circuit(self, provider: str, workload: str = "FORGER") -> None:
        scope = self.resolve_scope(provider, workload)
        with self._lock:
            with self._session_factory() as db:
                circuit = db.query(ProviderCircuitStateModel).filter(ProviderCircuitStateModel.provider == scope).first()
                if circuit:
                    circuit.circuit_state = "CLOSED"
                    circuit.consecutive_failures = 0
                    circuit.last_error_category = None
                    circuit.last_error_message = None
                    circuit.cooldown_until = None
                    db.commit()

    def get_workload_status(self, workload: str) -> Dict[str, Any]:
        w = workload.strip().upper()
        readiness = settings.evaluate_workload_readiness(w)
        limits = settings.get_workload_quota_config(w)
        scope = f"gemini:{w}"
        return self._build_scope_status(scope=scope, provider="gemini", workload=w, readiness=readiness, limits=limits)

    def get_provider_status(self, provider: str, workload: Optional[str] = None) -> Dict[str, Any]:
        p = provider.strip().lower()
        if p in ("gemini_chat", "chat") or (p == "gemini" and (workload or "").upper() == "CHAT"):
            return self.get_workload_status("CHAT")
        if p in ("gemini_forger", "forger") or (p == "gemini" and (workload or "").upper() == "FORGER"):
            return self.get_workload_status("FORGER")
        if p == "gemini":
            return self.get_workload_status("CHAT")
        readiness = settings.evaluate_provider_readiness(p)
        limits = settings.get_provider_quota_config(p)
        return self._build_scope_status(scope=self.resolve_scope(p, "FORGER"), provider=p, workload="FORGER", readiness=readiness, limits=limits)

    def get_inference_activity(self) -> Dict[str, Any]:
        now = self._now()
        reservation = QuotaReservationModel
        log = AIRequestLogModel
        with self._session_factory() as db:
            active = db.query(reservation.provider, reservation.model, reservation.task_type).filter(
                reservation.status == "RESERVED",
                reservation.created_at >= now - datetime.timedelta(minutes=self.STALE_RESERVATION_MINUTES),
            ).order_by(reservation.created_at.desc()).limit(20).all()
            last = db.query(log.provider, log.model, log.error_category, log.created_at).filter(
                log.task_type == "EXTRACTION",
            ).order_by(log.created_at.desc()).first()
            usage = db.query(
                log.provider, log.model, func.count(log.id),
                func.sum(log.actual_input_tokens), func.sum(log.actual_output_tokens),
                func.sum(log.reasoning_tokens),
            ).filter(log.created_at >= now - datetime.timedelta(hours=24)).group_by(
                log.provider, log.model,
            ).order_by(log.provider, log.model).all()
        return {
            "active": [{"provider": p, "model": m, "task": task} for p, m, task in active],
            "last_extraction": {
                "provider": last[0], "model": last[1], "result": last[2], "at": last[3],
            } if last else None,
            "usage": [
                {"provider": p, "model": m, "requests": count, "tokens": sum(n or 0 for n in (inp, out, reasoning))}
                for p, m, count, inp, out, reasoning in usage
            ],
        }

    def _build_scope_status(
        self,
        scope: str,
        provider: str,
        workload: str,
        readiness: Dict[str, Any],
        limits: Dict[str, Optional[int]],
    ) -> Dict[str, Any]:
        with self._session_factory() as db:
            now = self._now()
            one_min_ago = now - datetime.timedelta(seconds=60)
            day_ago = now - datetime.timedelta(hours=24)

            q_filter = QuotaReservationModel.quota_scope == scope
            min_rows = (
                db.query(QuotaReservationModel)
                .filter(
                    q_filter,
                    QuotaReservationModel.created_at >= one_min_ago,
                    QuotaReservationModel.status.in_(["RESERVED", "RECONCILED", "TIMED_OUT_CONSERVATIVE"]),
                )
                .all()
            )
            day_rows = (
                db.query(QuotaReservationModel)
                .filter(
                    q_filter,
                    QuotaReservationModel.created_at >= day_ago,
                    QuotaReservationModel.status.in_(["RESERVED", "RECONCILED", "TIMED_OUT_CONSERVATIVE"]),
                )
                .all()
            )
            active_reserved = (
                db.query(QuotaReservationModel)
                .filter(q_filter, QuotaReservationModel.status == "RESERVED")
                .count()
            )

            day_reqs = len(day_rows)
            day_tokens = sum(
                (r.actual_input_tokens if r.actual_input_tokens is not None else r.estimated_input_tokens)
                + (r.actual_output_tokens if r.actual_output_tokens is not None else r.reserved_output_tokens)
                + (r.reasoning_tokens or 0)
                if r.status == "RECONCILED"
                else r.reserved_total_tokens
                for r in day_rows
            )
            min_reqs = len(min_rows)
            min_tokens = sum(
                (r.actual_input_tokens if r.actual_input_tokens is not None else r.estimated_input_tokens)
                + (r.actual_output_tokens if r.actual_output_tokens is not None else r.reserved_output_tokens)
                + (r.reasoning_tokens or 0)
                if r.status == "RECONCILED"
                else r.reserved_total_tokens
                for r in min_rows
            )

            # Budget breakdown for FORGER
            allocation = None
            if workload == "FORGER":
                by_task = {}
                for r in day_rows:
                    by_task[r.task_type] = by_task.get(r.task_type, 0) + 1
                allocation = {
                    "targets_rpd": {
                        "RESEARCH_PLANNING": settings.FORGER_BUDGET_PLANNING_RPD,
                        "EXTRACTION": settings.FORGER_BUDGET_EXTRACTION_RPD,
                        "VALIDATION_REVIEW": settings.FORGER_BUDGET_VALIDATION_RPD,
                        "OUTCOME_EVALUATION": settings.FORGER_BUDGET_EVALUATION_RPD,
                    },
                    "used_today": by_task,
                }

            circuit = (
                db.query(ProviderCircuitStateModel)
                .filter(ProviderCircuitStateModel.provider == scope)
                .first()
            )
            latest_win = (
                db.query(QuotaUsageWindowModel)
                .filter(QuotaUsageWindowModel.quota_scope == scope)
                .order_by(QuotaUsageWindowModel.updated_at.desc())
                .first()
            )
            err_filter = AIRequestLogModel.quota_scope == scope
            recent_errors = (
                db.query(AIRequestLogModel)
                .filter(err_filter, AIRequestLogModel.error_category != "NONE")
                .order_by(AIRequestLogModel.created_at.desc())
                .limit(5)
                .all()
            )
            last_ok = (
                db.query(AIRequestLogModel)
                .filter(err_filter, AIRequestLogModel.error_category == "NONE")
                .order_by(AIRequestLogModel.created_at.desc())
                .first()
            )

        rpd_eff = self._effective_limit(limits.get("rpd"))
        tpd_eff = self._effective_limit(limits.get("tpd"))
        rpm_eff = self._effective_limit(limits.get("rpm"))
        tpm_eff = self._effective_limit(limits.get("tpm"))

        return {
            **readiness,
            "quota_scope": scope,
            "last_successful_request": (
                last_ok.created_at.isoformat() if last_ok and last_ok.created_at else None
            ),
            "usage_estimates": {
                "requests_last_minute": min_reqs,
                "tokens_last_minute": min_tokens,
                "requests_last_24h": day_reqs,
                "tokens_last_24h": day_tokens,
                "active_reservations": active_reserved,
                "effective_caps": {
                    "rpm": rpm_eff,
                    "rpd": rpd_eff,
                    "tpm": tpm_eff,
                    "tpd": tpd_eff,
                    "safety_reserve_percent": settings.API_QUOTA_SAFETY_RESERVE_PERCENT,
                },
                "estimated_remaining": {
                    "requests_day": max(0, rpd_eff - day_reqs) if rpd_eff is not None else None,
                    "tokens_day": max(0, tpd_eff - day_tokens) if tpd_eff is not None else None,
                },
            },
            "budget_allocation": allocation,
            "provider_reported": {
                "remaining_requests": latest_win.provider_remaining_requests if latest_win else None,
                "remaining_tokens": latest_win.provider_remaining_tokens if latest_win else None,
                "reset_at": latest_win.provider_reset_at.isoformat() if latest_win and latest_win.provider_reset_at else None,
                "note": ("Most recently stored Groq rate-limit headers." if provider == "groq"
                         else "Provider quota headers may be unavailable. Use application estimates."),
            },
            "circuit_breaker": {
                "state": circuit.circuit_state if circuit else "CLOSED",
                "consecutive_failures": circuit.consecutive_failures if circuit else 0,
                "last_error_category": circuit.last_error_category if circuit else None,
                "last_error_message": circuit.last_error_message if circuit else None,
                "cooldown_until": circuit.cooldown_until.isoformat() if circuit and circuit.cooldown_until else None,
                "last_success_at": circuit.last_success_at.isoformat() if circuit and circuit.last_success_at else None,
            },
            "recent_errors": [
                {
                    "request_id": e.request_id,
                    "model": e.model,
                    "error_category": e.error_category,
                    "error_message": e.error_message,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in recent_errors
            ],
        }


quota_manager = PersistentQuotaManager()
