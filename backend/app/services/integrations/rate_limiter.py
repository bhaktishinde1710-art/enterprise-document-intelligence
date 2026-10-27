import time
import threading
from typing import Tuple, Dict, List
import logging

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Sliding window rate limiter tracking request frequencies per identifier (tenant, API key, or IP).
    Thread-safe and lightweight for integration API endpoints.
    """

    def __init__(self, default_limit: int = 120, window_seconds: int = 60):
        self.default_limit = default_limit
        self.window_seconds = window_seconds
        self._history: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def check_rate_limit(
        self,
        key: str,
        limit: int = None,
    ) -> Tuple[bool, int, int]:
        """
        Evaluates whether a request with the given key is permitted.
        Returns:
            (is_allowed: bool, remaining_requests: int, reset_seconds: int)
        """
        max_requests = limit if limit is not None else self.default_limit
        now = time.time()
        window_start = now - self.window_seconds

        with self._lock:
            timestamps = self._history.get(key, [])
            # Filter timestamps within active window
            valid_timestamps = [t for t in timestamps if t > window_start]

            if len(valid_timestamps) >= max_requests:
                oldest_in_window = valid_timestamps[0]
                reset_seconds = max(1, int(oldest_in_window + self.window_seconds - now))
                self._history[key] = valid_timestamps
                return False, 0, reset_seconds

            valid_timestamps.append(now)
            self._history[key] = valid_timestamps

            remaining = max(0, max_requests - len(valid_timestamps))
            reset_seconds = self.window_seconds
            return True, remaining, reset_seconds

    def reset(self, key: str = None) -> None:
        """Resets tracked counts for testing or administrative override."""
        with self._lock:
            if key:
                self._history.pop(key, None)
            else:
                self._history.clear()


# Default singleton instance: 120 requests/minute
integration_rate_limiter = RateLimiter(default_limit=120, window_seconds=60)
