"""Phase 7: Shared Cross-Process & Priority-Aware Resource Scheduler for Local Ollama Inference."""

import os
import errno
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import BASE_DIR, settings
from app.core.logging_config import logger


PRIORITY_CHAT = 1
PRIORITY_USER_DISCOVERY = 2
PRIORITY_FORGER_BACKGROUND = 3


class SharedInferenceScheduler:
    """
    Coordinates local Ollama inference across interactive Conversational AI (Priority 1),
    User-Directed Discovery (Priority 2), and Forger Background Agents (Priority 3).
    - Enforces OLLAMA_MAX_CONCURRENT_REQUESTS=1 across threads AND separate processes
      via a lockfile + in-process priority condition variable.
    - Checks system RAM/CPU availability when RESOURCE_AWARE_SCHEDULING=true.
    """

    def __init__(self, lock_path: Optional[Path] = None):
        default_lock = (
            Path("/tmp/chainreaction/storage/cache/ollama_inference.lock")
            if settings.is_vercel
            else (BASE_DIR / "storage" / "cache" / "ollama_inference.lock")
        )
        self._lock_path = lock_path or default_lock
        self._cond = threading.Condition()
        self._active_count = 0
        self._waiting_chat = 0
        self._waiting_user = 0
        self._waiting_forger = 0
        self._current_task: Optional[Dict[str, Any]] = None

    def check_system_resources(self) -> Dict[str, Any]:
        """Inspect actual RAM and CPU availability before admitting local inference."""
        info: Dict[str, Any] = {"ok": True, "reasons": []}
        if not settings.RESOURCE_AWARE_SCHEDULING:
            return info
        try:
            import psutil  # type: ignore
            vm = psutil.virtual_memory()
            avail_mb = vm.available / (1024 * 1024)
            info["available_ram_mb"] = round(avail_mb, 1)
            info["ram_percent"] = vm.percent
            info["cpu_percent"] = psutil.cpu_percent(interval=0.05)
            # Fail-closed only under severe memory pressure (< 200 MB available)
            if avail_mb < 200:
                info["ok"] = False
                info["reasons"].append(f"Low available system RAM ({avail_mb:.0f} MB < 200 MB threshold).")
        except ImportError:
            pass
        return info

    def get_status(self) -> Dict[str, Any]:
        with self._cond:
            return {
                "active_requests": self._active_count,
                "max_concurrent": max(1, settings.OLLAMA_MAX_CONCURRENT_REQUESTS),
                "waiting": {
                    "chat": self._waiting_chat,
                    "user_discovery": self._waiting_user,
                    "forger_background": self._waiting_forger,
                },
                "current_task": self._current_task,
                "resources": self.check_system_resources(),
            }

    def _acquire_file_lock(self, timeout_s: float) -> Optional[int]:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + timeout_s
        # Retain the file and let the OS release its lock when a process exits.
        # Deleting the file could let two workers hold locks on different files.
        fd = os.open(self._lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        acquired = False
        try:
            while True:
                try:
                    if os.name == "nt":
                        from msvcrt import LK_NBLCK, locking

                        locking(fd, LK_NBLCK, 1)
                    else:
                        from fcntl import LOCK_EX, LOCK_NB, flock

                        flock(fd, LOCK_EX | LOCK_NB)
                    acquired = True
                    return fd
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    time.sleep(min(0.15, remaining))
        finally:
            if not acquired:
                os.close(fd)

    def _release_file_lock(self, fd: Optional[int]) -> None:
        if fd is not None:
            os.close(fd)

    @contextmanager
    def acquire(self, priority: int = PRIORITY_FORGER_BACKGROUND, task_label: str = "ollama_inference", timeout_s: float = 120.0):
        """Acquire the shared inference slot respecting CHAT > USER_DISCOVERY > FORGER priority."""
        max_conc = max(1, settings.OLLAMA_MAX_CONCURRENT_REQUESTS)
        deadline = time.monotonic() + timeout_s
        acquired_in_proc = False
        file_fd: Optional[int] = None

        with self._cond:
            if priority == PRIORITY_CHAT:
                self._waiting_chat += 1
            elif priority == PRIORITY_USER_DISCOVERY:
                self._waiting_user += 1
            else:
                self._waiting_forger += 1

            try:
                while True:
                    higher_waiting = (
                        (priority > PRIORITY_CHAT and self._waiting_chat > 0)
                        or (priority > PRIORITY_USER_DISCOVERY and self._waiting_user > 0)
                    )
                    if self._active_count < max_conc and not higher_waiting:
                        self._active_count += 1
                        self._current_task = {"priority": priority, "label": task_label}
                        acquired_in_proc = True
                        break
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(f"Inference scheduler busy for '{task_label}' (priority {priority}).")
                    self._cond.wait(timeout=min(remaining, 1.0))
            finally:
                if priority == PRIORITY_CHAT:
                    self._waiting_chat = max(0, self._waiting_chat - 1)
                elif priority == PRIORITY_USER_DISCOVERY:
                    self._waiting_user = max(0, self._waiting_user - 1)
                else:
                    self._waiting_forger = max(0, self._waiting_forger - 1)

        try:
            file_fd = self._acquire_file_lock(timeout_s=min(timeout_s, 60.0))
            if file_fd is None:
                raise TimeoutError("Cross-process Ollama inference lock busy.")
            yield
        finally:
            self._release_file_lock(file_fd)
            if acquired_in_proc:
                with self._cond:
                    self._active_count = max(0, self._active_count - 1)
                    if self._active_count == 0:
                        self._current_task = None
                    self._cond.notify_all()


inference_scheduler = SharedInferenceScheduler()

