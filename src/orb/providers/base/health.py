"""Shared health-check flow for provider health services."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from orb.domain.base.ports import LoggingPort
from orb.infrastructure.mocking.dry_run_context import is_dry_run_active
from orb.providers.base.strategy import ProviderHealthStatus

T = TypeVar("T")


def _elapsed_ms(start: float) -> float:
    return (time.time() - start) * 1000


def _unhealthy(
    exc: Exception,
    start: float,
    failure_message: str,
    failure_details: dict[str, Any] | None,
    logger: LoggingPort | None,
    log_label: str | None,
) -> ProviderHealthStatus:
    if logger is not None:
        logger.warning("%s failed: %s", log_label or "Health check", exc, exc_info=True)
    return ProviderHealthStatus.unhealthy(
        f"{failure_message}: {exc!s}",
        {"error": str(exc), **(failure_details or {}), "response_time_ms": _elapsed_ms(start)},
    )


def run_health_check(
    probe: Callable[[], T],
    *,
    dry_run_message: str,
    healthy_message: Callable[[T, float], str],
    failure_message: str = "Health check error",
    failure_details: dict[str, Any] | None = None,
    logger: LoggingPort | None = None,
    log_label: str | None = None,
) -> ProviderHealthStatus:
    """Time ``probe`` and report healthy, dry-run healthy, or unhealthy with the error."""
    start = time.time()
    try:
        if is_dry_run_active():
            return ProviderHealthStatus.healthy(dry_run_message, _elapsed_ms(start))
        result = probe()
        elapsed = _elapsed_ms(start)
        return ProviderHealthStatus.healthy(healthy_message(result, elapsed), elapsed)
    except Exception as exc:
        return _unhealthy(exc, start, failure_message, failure_details, logger, log_label)


async def run_health_check_async(
    probe: Callable[[], Awaitable[T]],
    *,
    dry_run_message: str,
    healthy_message: Callable[[T, float], str],
    failure_message: str = "Health check error",
    failure_details: dict[str, Any] | None = None,
    logger: LoggingPort | None = None,
    log_label: str | None = None,
) -> ProviderHealthStatus:
    """Async form of :func:`run_health_check`."""
    start = time.time()
    try:
        if is_dry_run_active():
            return ProviderHealthStatus.healthy(dry_run_message, _elapsed_ms(start))
        result = await probe()
        elapsed = _elapsed_ms(start)
        return ProviderHealthStatus.healthy(healthy_message(result, elapsed), elapsed)
    except Exception as exc:
        return _unhealthy(exc, start, failure_message, failure_details, logger, log_label)
