"""
Centralized thread management for Jarvis.

Provides a single shared ThreadPoolExecutor and background service tracking
so every part of the system uses bounded, monitored concurrency instead of
ad-hoc Thread() spawns.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, Future, as_completed
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Any

logger = logging.getLogger("J.A.R.V.I.S")

# ── Defaults ────────────────────────────────────────────────────────────────
_DEFAULT_IO_WORKERS = 8      # IO-bound tasks (LLM calls, file reads, network)
_DEFAULT_CPU_WORKERS = 4     # CPU-bound tasks (NLP, embedding, hashing)


@dataclass
class _BackgroundTask:
    name: str
    thread: threading.Thread
    started_at: float
    alive: bool = True
    oneshot: bool = False


class ThreadManager:
    """
    Singleton that owns all thread pools and tracks background services.

    Usage:
        tm = ThreadManager.get()
        tm.submit_io(fn, *args)                     # IO-bound work
        tm.submit_cpu(fn, *args)                     # CPU-bound work
        tm.run_parallel([fn1, fn2, fn3], timeout=5)  # Fan-out, collect results
        tm.register_daemon("name", thread)           # Track a background thread
        tm.health_report()                           # System-wide thread status
    """

    _instance: Optional["ThreadManager"] = None
    _class_lock = threading.Lock()

    def __init__(self):
        self._io_pool = ThreadPoolExecutor(
            max_workers=_DEFAULT_IO_WORKERS,
            thread_name_prefix="jarvis-io",
        )
        self._cpu_pool = ThreadPoolExecutor(
            max_workers=_DEFAULT_CPU_WORKERS,
            thread_name_prefix="jarvis-cpu",
        )
        self._daemons: Dict[str, _BackgroundTask] = {}
        self._lock = threading.Lock()
        self._started_at = time.time()
        logger.info(
            "ThreadManager initialised (IO=%d, CPU=%d workers)",
            _DEFAULT_IO_WORKERS, _DEFAULT_CPU_WORKERS,
        )

    @classmethod
    def get(cls) -> "ThreadManager":
        if cls._instance is None:
            with cls._class_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ── Submit work ─────────────────────────────────────────────────────────

    def submit_io(self, fn: Callable, *args, **kwargs) -> Future:
        """Submit an IO-bound task (LLM call, file I/O, HTTP request)."""
        return self._io_pool.submit(fn, *args, **kwargs)

    def submit_cpu(self, fn: Callable, *args, **kwargs) -> Future:
        """Submit a CPU-bound task (NLP processing, embedding, hashing)."""
        return self._cpu_pool.submit(fn, *args, **kwargs)

    def run_parallel(
        self,
        callables: List[Callable],
        timeout: float = 10.0,
        pool: str = "io",
    ) -> List[Any]:
        """
        Run multiple callables in parallel and return results in order.
        Failed callables return None instead of raising.
        """
        executor = self._io_pool if pool == "io" else self._cpu_pool
        futures = [executor.submit(fn) for fn in callables]
        results = [None] * len(futures)
        for i, f in enumerate(futures):
            try:
                results[i] = f.result(timeout=timeout)
            except Exception as e:
                logger.debug("Parallel task %d failed: %s", i, e)
                results[i] = None
        return results

    def fire_and_forget(self, fn: Callable, *args, pool: str = "io", **kwargs):
        """Submit work without caring about the result."""
        executor = self._io_pool if pool == "io" else self._cpu_pool
        future = executor.submit(fn, *args, **kwargs)
        future.add_done_callback(self._log_forgotten)

    @staticmethod
    def _log_forgotten(future: Future):
        exc = future.exception()
        if exc:
            logger.debug("Fire-and-forget task failed: %s", exc)

    # ── Background daemon tracking ──────────────────────────────────────────

    def register_daemon(self, name: str, thread: threading.Thread, oneshot: bool = False):
        """Register a background thread for monitoring.
        
        Args:
            oneshot: If True, the thread is expected to finish; won't fail health checks.
        """
        with self._lock:
            self._daemons[name] = _BackgroundTask(
                name=name,
                thread=thread,
                started_at=time.time(),
                oneshot=oneshot,
            )

    def _refresh_daemons_unlocked(self):
        """Update daemon alive flags. Caller MUST already hold self._lock."""
        for task in self._daemons.values():
            task.alive = task.thread.is_alive()

    # ── Health report ───────────────────────────────────────────────────────

    def health_report(self) -> Dict:
        """Full concurrency health report for /health/deep."""
        with self._lock:
            self._refresh_daemons_unlocked()
            daemons = {
                name: {
                    "alive": t.alive,
                    "uptime_s": round(time.time() - t.started_at),
                }
                for name, t in self._daemons.items()
            }

        all_threads = threading.enumerate()
        return {
            "uptime_s": round(time.time() - self._started_at),
            "io_pool_workers": _DEFAULT_IO_WORKERS,
            "cpu_pool_workers": _DEFAULT_CPU_WORKERS,
            "total_active_threads": threading.active_count(),
            "thread_names": [t.name for t in all_threads],
            "background_daemons": daemons,
            "daemons_healthy": all(
                d["alive"] for name, d in daemons.items()
                if not self._daemons[name].oneshot
            ),
        }

    # ── Shutdown ────────────────────────────────────────────────────────────

    def shutdown(self, wait: bool = False):
        """Gracefully shut down all pools."""
        logger.info("ThreadManager shutting down pools...")
        self._io_pool.shutdown(wait=wait)
        self._cpu_pool.shutdown(wait=wait)
        logger.info("ThreadManager pools shut down.")
