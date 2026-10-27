import logging
import threading
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any

from app.core.config import settings
from app.database.session import SessionLocal

logger = logging.getLogger("enterprise_document_intelligence.scheduler")


class DeadlineScheduler:
    """
    Maintainable, standalone background scheduler running deadline checks periodically
    without relying on external cron dependencies or request-triggered pseudo-schedulers.
    """

    def __init__(self, interval_seconds: Optional[int] = None):
        # Default to configured minutes in seconds, min 10 seconds for testing/dev
        if interval_seconds is not None:
            self.interval_seconds = interval_seconds
        else:
            self.interval_seconds = max(10, settings.DEADLINE_SCHEDULER_INTERVAL_MINUTES * 60)

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self.last_run_at: Optional[datetime] = None
        self.next_run_at: Optional[datetime] = None
        self.run_count: int = 0
        self.last_run_stats: Dict[str, Any] = {}

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Starts the background scheduler thread."""
        with self._lock:
            if not settings.ENABLE_DEADLINE_SCHEDULER:
                logger.info("DeadlineScheduler is disabled via settings (ENABLE_DEADLINE_SCHEDULER=False).")
                return

            if self._thread is not None and self._thread.is_alive():
                logger.info("DeadlineScheduler is already running.")
                return

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._worker_loop,
                name="DeadlineSchedulerThread",
                daemon=True,
            )
            self._thread.start()
            self.next_run_at = datetime.now(timezone.utc) + timedelta(seconds=self.interval_seconds)
            logger.info(
                f"DeadlineScheduler started. Periodic interval: {self.interval_seconds}s "
                f"(Next run at: {self.next_run_at.isoformat()})."
            )

    def stop(self, timeout: float = 5.0) -> None:
        """Signals the background scheduler thread to terminate cleanly."""
        with self._lock:
            if self._thread is None:
                return

            logger.info("Stopping DeadlineScheduler...")
            self._stop_event.set()
            thread = self._thread
            self._thread = None

        if thread and thread.is_alive():
            thread.join(timeout=timeout)
            logger.info("DeadlineScheduler stopped cleanly.")

    def _worker_loop(self) -> None:
        """Background thread execution loop with stop event waiting."""
        logger.info("DeadlineScheduler worker thread initialized.")
        while not self._stop_event.is_set():
            # Wait for next interval or early exit on stop event
            interrupted = self._stop_event.wait(timeout=self.interval_seconds)
            if interrupted or self._stop_event.is_set():
                break

            self.trigger_now()

    def trigger_now(self, db_session=None) -> Dict[str, Any]:
        """
        Executes a scheduled deadline verification sweep immediately.
        Can be invoked manually, on-demand via API, or by the periodic worker loop.
        """
        from app.services.deadline.service import deadline_service

        logger.info("Executing scheduled deadline verification sweep...")
        run_start = datetime.now(timezone.utc)
        stats: Dict[str, Any] = {}

        if db_session:
            # External session provided (e.g., test or request context)
            try:
                stats = deadline_service.check_and_dispatch_reminders(db=db_session)
            except Exception as exc:
                logger.error(f"Error during manual deadline sweep: {exc}", exc_info=True)
                stats = {"error": str(exc)}
        else:
            # Standalone session managed by scheduler
            session = SessionLocal()
            try:
                stats = deadline_service.check_and_dispatch_reminders(db=session)
            except Exception as exc:
                logger.error(f"Error during periodic deadline sweep: {exc}", exc_info=True)
                stats = {"error": str(exc)}
            finally:
                session.close()

        with self._lock:
            self.last_run_at = run_start
            self.run_count += 1
            self.last_run_stats = stats
            self.next_run_at = datetime.now(timezone.utc) + timedelta(seconds=self.interval_seconds)

        return stats

    def check_now(self, db_session=None) -> Dict[str, Any]:
        """Convenience alias for trigger_now ensuring status field is present."""
        res = dict(self.trigger_now(db_session=db_session))
        if "error" not in res and "status" not in res:
            res["status"] = "success"
        return res

    def get_status(self) -> Dict[str, Any]:
        """Returns current scheduler operational metrics."""
        with self._lock:
            return {
                "is_running": self._thread is not None and self._thread.is_alive(),
                "interval_seconds": self.interval_seconds,
                "interval_minutes": round(self.interval_seconds / 60, 1),
                "run_count": self.run_count,
                "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
                "next_run_at": self.next_run_at.isoformat() if self.next_run_at else None,
                "last_run_stats": self.last_run_stats,
            }


# Global singleton instance
deadline_scheduler = DeadlineScheduler()
