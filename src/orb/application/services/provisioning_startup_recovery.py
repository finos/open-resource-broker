"""Startup and scheduled recovery of requests a previous process left active."""

from datetime import datetime, timedelta
from typing import Any

from orb.domain.base.exceptions import ConcurrencyError
from orb.domain.request.aggregate import Request
from orb.domain.request.fulfilment_state_machine import FulfilmentEvent
from orb.domain.request.request_types import RequestStatus


class StartupRecovery:
    """Sweeps for ``ProvisioningOrchestrationService``; uses its unit of work, state machine and logger."""

    _uow_factory: Any
    _state_machine: Any
    _event_publisher: Any
    _logger: Any

    def recover_stuck_acquiring_requests(self, timeout_seconds: int = 3600) -> int:
        """Sweep active requests that have blown their deadline to a terminal state.

        Covers every non-terminal status that the deadline sweep governs —
        ACQUIRING, IN_PROGRESS and PARTIAL_PENDING — not just ACQUIRING.  Without
        this, a client that stops polling would leave an IN_PROGRESS or
        PARTIAL_PENDING request active forever because the lazy per-poll sweep
        never fires.

        Called at startup (and any scheduled recovery path) to clean up rows
        left active by a previous ORB process that crashed or by a client that
        stopped polling.  A row is considered expired when EITHER its
        ``deadline_at`` has passed OR — for legacy rows without a deadline_at —
        its ``created_at`` is older than ``timeout_seconds``.  Resource IDs
        already recorded on the row are preserved so operators can investigate
        orphaned provider resources.

        Each expired row is routed through the state machine's DEADLINE_SWEEP so
        the authoritative classification applies (COMPLETED / PARTIAL / TIMEOUT);
        legacy rows with neither deadline_at nor a terminal sweep result fall
        back to a forced FAILED.

        Note: this is startup/scheduled recovery, not a continuous background
        scheduler. A request created between startup sweeps whose owner stops
        polling still relies on the next sweep (or a poll) to terminate; a full
        periodic scheduler remains out of scope here.

        Args:
            timeout_seconds: Age threshold in seconds for legacy rows that carry
                no ``deadline_at``.  Defaults to 3600 s (one hour) which matches
                the ``request.default_timeout`` config default.

        Returns:
            The number of requests that were transitioned to a terminal state.
        """
        from orb.domain.request.repository import RequestRepository

        now: datetime = self._state_machine.now()
        cutoff: datetime = now - timedelta(seconds=timeout_seconds)
        failed_count = self._recover_abandoned_pending(now)

        # Statuses the deadline sweep can resolve. IN_PROGRESS/PARTIAL_PENDING are
        # included so a client that stops polling cannot leave them active forever.
        _SWEEPABLE_STATUSES = (
            RequestStatus.ACQUIRING,
            RequestStatus.IN_PROGRESS,
            RequestStatus.PARTIAL_PENDING,
        )

        def _is_expired(r: Request) -> bool:
            # Prefer the authoritative deadline_at when present; otherwise fall
            # back to the created_at age heuristic for legacy rows.
            if r.deadline_at is not None:
                return now >= r.deadline_at
            return r.created_at is not None and r.created_at < cutoff

        try:
            uow_factory = self._uow_factory
            with uow_factory.create_unit_of_work() as uow:
                repo: RequestRepository = uow.requests  # type: ignore[assignment]
                active: list[Request] = []
                for status in _SWEEPABLE_STATUSES:
                    active.extend(repo.find_by_status(status))

            expired = [r for r in active if _is_expired(r)]

            if not active:
                self._logger.debug(
                    "startup scan: no active (acquiring/in_progress/partial_pending) "
                    "requests found — nothing to recover."
                )
                return failed_count

            if not expired:
                self._logger.debug(
                    "startup scan: %d active request(s) found, none past deadline — "
                    "leaving untouched.",
                    len(active),
                )
                return failed_count

            self._logger.info(
                "startup scan: %d active request(s) found; %d past deadline "
                "and will be swept to a terminal state.",
                len(active),
                len(expired),
            )

            for request in expired:
                try:
                    # Prefer the state machine's lazy deadline sweep when the
                    # request carries a deadline_at (post-cutover rows). It
                    # resolves to PARTIAL (if any capacity was met) or TIMEOUT.
                    # Legacy rows without a deadline_at fall back to a forced
                    # FAILED so a crashed-mid-provision request is not left
                    # stuck forever.
                    swept = self._state_machine.apply(
                        request, FulfilmentEvent.DEADLINE_SWEEP, now=now
                    )
                    if swept.status.is_terminal() and swept is not request:
                        failed_request = swept
                    elif request.deadline_at is not None:
                        # The state machine decided to wait for a provider read
                        # (or the deadline has not really passed): leave it be.
                        continue
                    else:
                        failed_request = request.update_status(
                            RequestStatus.FAILED,
                            "Request abandoned in active state (timeout exceeded)",
                            force=True,
                        )
                    uow_factory2 = self._uow_factory
                    with uow_factory2.create_unit_of_work() as uow2:
                        events = uow2.requests.save(failed_request)
                    self._publish_events(events)
                    failed_count += 1
                    self._logger.info(
                        "startup scan: swept active request %s to %s "
                        "(created_at=%s, resource_ids=%s)",
                        request.request_id,
                        failed_request.status.value,
                        request.created_at.isoformat() if request.created_at else "unknown",
                        request.resource_ids,
                    )
                except ConcurrencyError:
                    # Another writer saved newer state, possibly terminal; the next
                    # sweep re-evaluates this request.
                    self._logger.debug(
                        "startup scan: request %s changed during the sweep; skipping",
                        request.request_id,
                    )
                except Exception as exc:
                    self._logger.warning(
                        "startup scan: could not recover active request %s: %s",
                        request.request_id,
                        exc,
                    )

        except Exception as exc:
            self._logger.warning("startup scan: active-request recovery scan failed: %s", exc)

        return failed_count

    def _recover_abandoned_pending(self, now: datetime) -> int:
        """Fail PENDING requests whose create flow died before recording anything.

        Only the state machine decides: a request is failed once it is older than
        its own abandonment bound, which already accounts for per-request
        overrides. The age-based fallback used for active rows is deliberately not
        applied here, because a create still running on another server may
        legitimately outlive it.
        """
        from orb.domain.request.repository import RequestRepository

        swept_count = 0
        try:
            with self._uow_factory.create_unit_of_work() as uow:
                repo: RequestRepository = uow.requests  # type: ignore[assignment]
                pending = [r for r in repo.find_by_status(RequestStatus.PENDING)]
            for request in pending:
                if not request.awaiting_resources:
                    continue
                try:
                    swept = self._state_machine.evaluate_deadline(request, now=now)
                    if swept is request or not swept.status.is_terminal():
                        continue
                    with self._uow_factory.create_unit_of_work() as uow2:
                        events = uow2.requests.save(swept)
                    self._publish_events(events)
                    swept_count += 1
                    self._logger.info(
                        "startup scan: failed abandoned pending request %s (created_at=%s)",
                        request.request_id,
                        request.created_at.isoformat() if request.created_at else "unknown",
                    )
                except ConcurrencyError:
                    self._logger.debug(
                        "startup scan: request %s changed during the sweep; skipping",
                        request.request_id,
                    )
                except Exception as exc:
                    self._logger.warning(
                        "startup scan: could not recover pending request %s: %s",
                        request.request_id,
                        exc,
                    )
        except Exception as exc:
            self._logger.warning("startup scan: pending-request recovery scan failed: %s", exc)
        return swept_count

    def _publish_events(self, events: "list[Any] | None") -> None:
        """Publish the events returned by a committed save; never raises."""
        if self._event_publisher is None:
            return
        for event in events or []:
            try:
                self._event_publisher.publish(event)
            except Exception as exc:
                self._logger.warning(
                    "startup scan: could not publish %s: %s", event.event_type, exc
                )
