"""In-memory sliding-window limiter shared by the bearer token strategies."""

from __future__ import annotations

import time
from collections import defaultdict

from orb.infrastructure.logging.logger import get_logger


class RateLimiter:
    """Simple in-memory rate limiter for token validation.

    Note: This implementation stores attempt counters in process memory.
    With ServerConfig.workers > 1, each worker process maintains independent
    counters, so the effective per-IP limit is multiplied by the worker count.
    For multi-worker deployments a shared backend (e.g. Redis) would be needed
    to enforce a single global limit. The current default is single-worker
    (ServerConfig.workers=1), so this implementation is correct for that case.
    """

    def __init__(self, max_attempts: int = 10, window_seconds: int = 60) -> None:
        """
        Initialize rate limiter.

        Args:
            max_attempts: Maximum attempts per window
            window_seconds: Time window in seconds
        """
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = defaultdict(list)
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._logger = get_logger(__name__)

    def is_rate_limited(self, identifier: str) -> bool:
        """
        Check if identifier is rate limited.

        Args:
            identifier: IP address or user identifier

        Returns:
            True if rate limited
        """
        current_time = time.time()
        cutoff_time = current_time - self._window_seconds

        # Clean old attempts
        self._attempts[identifier] = [t for t in self._attempts[identifier] if t > cutoff_time]

        # Check if rate limited
        if len(self._attempts[identifier]) >= self._max_attempts:
            self._logger.warning("Rate limit exceeded for %s", identifier)
            return True

        # Record attempt
        self._attempts[identifier].append(current_time)
        return False

    def record_failure(self, identifier: str) -> None:
        """Record one failed attempt for *identifier*."""
        self._failures[identifier].append(time.time())

    def is_blocked(self, identifier: str) -> bool:
        """Return True once *identifier* has reached the failed-attempt limit in the window.

        Unlike ``is_rate_limited`` this counts only recorded failures and does not
        record an attempt itself.
        """
        cutoff_time = time.time() - self._window_seconds
        recent = [t for t in self._failures.get(identifier, ()) if t > cutoff_time]
        if recent:
            self._failures[identifier] = recent
        else:
            self._failures.pop(identifier, None)
        return len(recent) >= self._max_attempts
