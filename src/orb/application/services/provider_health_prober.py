"""Bounded, TTL-cached provider health prober shared by health queries and selection."""

from __future__ import annotations

import asyncio
import concurrent.futures
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Optional

from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort

HEALTH_PROBE_TIMEOUT_SECONDS = 5.0
HEALTH_PROBE_TTL_SECONDS = 30.0


@dataclass(frozen=True)
class ProviderHealthSnapshot:
    """Outcome of a provider health probe.

    ``status`` is ``healthy``, ``unhealthy`` (probe failed, timed out, or the
    provider reported itself unhealthy) or ``unknown`` (no strategy to probe).
    ``message`` is deliberately generic: provider health text can embed account
    identifiers or raw exception text, which is logged server-side instead.
    ``sample_count`` is the number of live probes run for this provider since
    process start.
    """

    provider_name: str
    status: str
    message: str
    response_time_ms: Optional[float] = None
    sample_count: int = 0
    checked_at: float = 0.0


@dataclass
class _InFlightProbe:
    """Tracks one active worker-thread probe for a provider instance."""

    future: concurrent.futures.Future[Any]
    started_at: float
    timed_out: bool = False
    snapshot: Optional[ProviderHealthSnapshot] = None


class ProviderHealthProber:
    """Time-bounded, TTL-cached health prober for provider strategies.

    ``strategy.check_health()`` performs blocking network I/O, so each live
    probe runs in a dedicated daemon thread (``orb-health-probe-<provider>``)
    rather than the default asyncio executor. Results younger than ``ttl``
    seconds are served from memory, concurrent sync/async callers share a
    single in-flight probe, and a hung provider API never spawns a second
    thread while the previous call is still blocked.
    """

    def __init__(
        self,
        registry: ProviderRegistryPort,
        logger: Optional[Any] = None,
    ) -> None:
        """Initialize the prober with a provider registry port and optional logger."""
        self._registry = registry
        self._logger = logger
        self._lock = threading.Lock()
        self._cache: dict[str, ProviderHealthSnapshot] = {}
        self._samples: dict[str, int] = {}
        self._active_probes: dict[str, _InFlightProbe] = {}

    def invalidate(self, provider_id: Optional[str] = None) -> None:
        """Evict cached health snapshot(s) for *provider_id* (or all providers when ``None``)."""
        with self._lock:
            if provider_id is None:
                self._cache.clear()
            else:
                self._cache.pop(provider_id, None)

    async def probe_async(
        self,
        provider_id: str,
        *,
        timeout: float = HEALTH_PROBE_TIMEOUT_SECONDS,
        ttl: float = HEALTH_PROBE_TTL_SECONDS,
    ) -> ProviderHealthSnapshot:
        """Probe *provider_id* without blocking the running event loop. Never raises."""
        cached = self._get_cached(provider_id, ttl)
        if cached is not None:
            return cached

        immediate, probe = self._acquire_or_start_probe(provider_id, ttl)
        if immediate is not None:
            return immediate
        if probe is None:
            return ProviderHealthSnapshot(
                provider_name=provider_id,
                status="unknown",
                message="Provider health could not be determined",
                checked_at=time.monotonic(),
            )

        remaining = self._remaining_timeout(probe, timeout)
        try:
            health = await asyncio.wait_for(
                asyncio.shield(asyncio.wrap_future(probe.future)),
                timeout=remaining,
            )
            return self._finalize_probe(provider_id, probe, health=health)
        except asyncio.TimeoutError:
            return self._finalize_probe(provider_id, probe, timed_out=True, timeout_seconds=timeout)
        except asyncio.CancelledError:
            with self._lock:
                current = self._active_probes.get(provider_id)
                if current is probe and probe.future.done() and probe.snapshot is None:
                    self._active_probes.pop(provider_id, None)
            raise
        except Exception as exc:
            return self._finalize_probe(provider_id, probe, error=exc)

    def probe_sync(
        self,
        provider_id: str,
        *,
        timeout: float = HEALTH_PROBE_TIMEOUT_SECONDS,
        ttl: float = HEALTH_PROBE_TTL_SECONDS,
    ) -> ProviderHealthSnapshot:
        """Synchronously probe *provider_id* under *timeout* and *ttl*. Never raises."""
        return self.probe_many_sync([provider_id], timeout=timeout, ttl=ttl)[provider_id]

    def probe_many_sync(
        self,
        provider_ids: Sequence[str],
        *,
        timeout: float = HEALTH_PROBE_TIMEOUT_SECONDS,
        ttl: float = HEALTH_PROBE_TTL_SECONDS,
    ) -> dict[str, ProviderHealthSnapshot]:
        """Probe several providers concurrently within one shared *timeout* budget.

        Uncached providers start their dedicated daemon threads before any
        result is awaited, so *N* slow or hung providers cost at most one
        ``timeout`` window in total rather than ``N * timeout``.
        """
        unique_ids = list(dict.fromkeys(provider_ids))
        results: dict[str, ProviderHealthSnapshot] = {}
        pending: list[tuple[str, _InFlightProbe]] = []

        for provider_id in unique_ids:
            cached = self._get_cached(provider_id, ttl)
            if cached is not None:
                results[provider_id] = cached
                continue
            immediate, probe = self._acquire_or_start_probe(provider_id, ttl)
            if immediate is not None:
                results[provider_id] = immediate
            elif probe is not None:
                pending.append((provider_id, probe))

        if not pending:
            return results

        batch_deadline = time.monotonic() + max(0.0, timeout)
        for provider_id, probe in pending:
            probe_deadline = probe.started_at + max(0.0, timeout)
            wait_seconds = max(0.0, min(batch_deadline, probe_deadline) - time.monotonic())
            try:
                health = probe.future.result(timeout=wait_seconds)
                results[provider_id] = self._finalize_probe(provider_id, probe, health=health)
            except concurrent.futures.TimeoutError:
                results[provider_id] = self._finalize_probe(
                    provider_id, probe, timed_out=True, timeout_seconds=timeout
                )
            except Exception as exc:
                results[provider_id] = self._finalize_probe(provider_id, probe, error=exc)

        return results

    def _get_cached(self, provider_id: str, ttl: float) -> Optional[ProviderHealthSnapshot]:
        if ttl <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(provider_id)
            if cached is not None and now - cached.checked_at < ttl:
                return cached
        return None

    def _remaining_timeout(self, probe: _InFlightProbe, timeout: float) -> float:
        elapsed = max(0.0, time.monotonic() - probe.started_at)
        return max(0.0, timeout - elapsed)

    def _check_existing_locked(
        self, provider_id: str, ttl: float
    ) -> tuple[bool, Optional[ProviderHealthSnapshot], Optional[_InFlightProbe]]:
        if ttl > 0:
            cached = self._cache.get(provider_id)
            if cached is not None and time.monotonic() - cached.checked_at < ttl:
                return True, cached, None

        existing = self._active_probes.get(provider_id)
        if existing is not None:
            if existing.timed_out:
                if not existing.future.done():
                    return (
                        True,
                        ProviderHealthSnapshot(
                            provider_name=provider_id,
                            status="unhealthy",
                            message="Provider health check timed out",
                            sample_count=self._samples.get(provider_id, 0),
                            checked_at=time.monotonic(),
                        ),
                        None,
                    )
                self._active_probes.pop(provider_id, None)
            elif not existing.future.done() or existing.snapshot is None:
                return True, None, existing

        return False, None, None

    def _acquire_or_start_probe(
        self, provider_id: str, ttl: float
    ) -> tuple[Optional[ProviderHealthSnapshot], Optional[_InFlightProbe]]:
        with self._lock:
            found, snap, existing = self._check_existing_locked(provider_id, ttl)
        if found:
            if (
                snap is not None
                and snap.message == "Provider health check timed out"
                and (snap.response_time_ms is None)
            ):
                self._warn(
                    "Health probe for provider %s skipped: the previous probe is still running",
                    provider_id,
                )
            return snap, existing

        try:
            strategy = self._registry.get_or_create_strategy(provider_id)
        except Exception as exc:
            self._warn("Health probe for provider %s errored: %s", provider_id, exc)
            return (
                ProviderHealthSnapshot(
                    provider_name=provider_id,
                    status="unknown",
                    message="Provider health could not be determined",
                    checked_at=time.monotonic(),
                ),
                None,
            )

        if strategy is None:
            with self._lock:
                samples = self._samples.get(provider_id, 0)
            return (
                ProviderHealthSnapshot(
                    provider_name=provider_id,
                    status="unknown",
                    message="Provider not found",
                    checked_at=time.monotonic(),
                    sample_count=samples,
                ),
                None,
            )

        skipped_due_to_hung = False
        with self._lock:
            found, snap, existing = self._check_existing_locked(provider_id, ttl)
            if found:
                skipped_due_to_hung = (
                    snap is not None
                    and snap.message == "Provider health check timed out"
                    and snap.response_time_ms is None
                )
            else:
                existing = self._start_probe_locked(provider_id, strategy)

        if skipped_due_to_hung:
            self._warn(
                "Health probe for provider %s skipped: the previous probe is still running",
                provider_id,
            )
        return snap, existing

    def _start_probe_locked(self, provider_id: str, strategy: Any) -> _InFlightProbe:
        future: concurrent.futures.Future[Any] = concurrent.futures.Future()
        probe = _InFlightProbe(future=future, started_at=time.monotonic())
        self._active_probes[provider_id] = probe

        def _cleanup(done: concurrent.futures.Future[Any]) -> None:
            with self._lock:
                current = self._active_probes.get(provider_id)
                # Keep the probe registered until at least one waiter finalizes and
                # caches its snapshot; timed-out probes already have a snapshot set.
                if current is not None and current.future is done and current.snapshot is not None:
                    self._active_probes.pop(provider_id, None)

        future.add_done_callback(_cleanup)

        def _run() -> None:
            if not future.set_running_or_notify_cancel():
                return
            try:
                future.set_result(strategy.check_health())
            except Exception as exc:
                future.set_exception(exc)

        threading.Thread(target=_run, name=f"orb-health-probe-{provider_id}", daemon=True).start()
        return probe

    def _finalize_probe(
        self,
        provider_id: str,
        probe: _InFlightProbe,
        *,
        health: Any = None,
        timed_out: bool = False,
        timeout_seconds: float = HEALTH_PROBE_TIMEOUT_SECONDS,
        error: Optional[BaseException] = None,
    ) -> ProviderHealthSnapshot:
        log_action: Optional[tuple[str, tuple[Any, ...]]] = None
        with self._lock:
            if probe.snapshot is not None:
                if probe.future.done() and self._active_probes.get(provider_id) is probe:
                    self._active_probes.pop(provider_id, None)
                return probe.snapshot

            status = "unhealthy"
            message = "Provider health check failed"
            if timed_out:
                probe.timed_out = True
                message = "Provider health check timed out"
                log_action = (
                    "Health probe for provider %s timed out after %.1fs",
                    (provider_id, timeout_seconds),
                )
            elif error is not None:
                log_action = (
                    "Health probe for provider %s failed: %s",
                    (provider_id, error),
                )
            elif health is not None and getattr(health, "is_healthy", False):
                status = "healthy"
                message = "Provider is healthy"
            else:
                log_action = (
                    "Provider %s reported unhealthy: %s",
                    (provider_id, getattr(health, "status_message", None)),
                )

            elapsed_ms = (time.monotonic() - probe.started_at) * 1000
            self._samples[provider_id] = self._samples.get(provider_id, 0) + 1
            snapshot = ProviderHealthSnapshot(
                provider_name=provider_id,
                status=status,
                message=message,
                response_time_ms=round(elapsed_ms, 1),
                sample_count=self._samples[provider_id],
                checked_at=time.monotonic(),
            )
            probe.snapshot = snapshot
            self._cache[provider_id] = snapshot
            if probe.future.done() and self._active_probes.get(provider_id) is probe:
                self._active_probes.pop(provider_id, None)

        if log_action is not None:
            self._warn(log_action[0], *log_action[1])
        return snapshot

    def _warn(self, msg: str, *args: Any) -> None:
        if self._logger is not None:
            self._logger.warning(msg, *args)
