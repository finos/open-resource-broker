"""Request status service for business logic.

Acquire path (fulfilment-based)
---------------------------------
The application layer trusts the provider's ``ProviderFulfilment`` verdict
exclusively.  No count math.  No provider-specific key inspection.

Every provider's ``check_hosts_status`` MUST return a ``CheckHostsStatusResult``
with a ``ProviderFulfilment``.  If the fulfilment is missing the service raises
``ProviderContractError`` — a hard error, not a silent fallback.

Return path
-----------
``determine_status_from_machines`` still uses the existing machine-status
counting for return requests because termination is observable via instance
states (shutting-down → terminated) without a fleet-level capacity concept.
The return path is unchanged.
"""

import dataclasses
from datetime import datetime
from typing import Optional, Tuple

from orb.application.services.deadline_release_service import DeadlineReleaseService
from orb.application.services.machine_sync_service import (
    PROVIDER_FETCH_FAILED,
    FailedProviderFetch,
)
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.exceptions import ConcurrencyError, ProviderContractError
from orb.domain.base.ports import EventPublisherPort
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.provider_fulfilment import ProviderFulfilment
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.aggregate import Request
from orb.domain.request.fulfilment_state_machine import (
    FulfilmentEvent,
    FulfilmentStateMachine,
)
from orb.domain.request.request_types import RequestStatus, RequestType

# Default grace period used only when no FulfilmentStateMachine is injected
# (e.g. lightweight unit-test construction). Production always injects the
# config-driven machine via DI.
_DEFAULT_GRACE_PERIOD_SECONDS = 3600

# One initial attempt plus one re-read-and-reapply after a concurrent write.
_WRITE_ATTEMPTS = 2


class RequestStatusService:
    """Business logic for request status management."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        logger: LoggingPort,
        state_machine: Optional[FulfilmentStateMachine] = None,
        event_publisher: Optional[EventPublisherPort] = None,
        deadline_release: Optional[DeadlineReleaseService] = None,
    ) -> None:
        self.uow_factory = uow_factory
        self.logger = logger
        self._event_publisher = event_publisher
        self._deadline_release = deadline_release
        self._state_machine = state_machine or FulfilmentStateMachine(
            grace_period_seconds=_DEFAULT_GRACE_PERIOD_SECONDS
        )

    def determine_status_from_machines(
        self,
        db_machines: list[Machine],
        provider_machines: list[Machine],
        request: Request,
        provider_metadata: dict,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Determine request status from machine states.

        For acquire requests the provider MUST supply a ``ProviderFulfilment``
        via ``provider_metadata["provider_fulfilment"]``.  Any legacy
        ``fleet_capacity_fulfilment`` key is ignored — the provider contract
        is the only truth.

        For return requests the existing machine-state counting logic is used.
        """
        try:
            if request.request_type.value == "return":
                return self._determine_return_status(
                    db_machines, provider_machines, request, provider_metadata
                )
            elif provider_metadata.get(PROVIDER_FETCH_FAILED):
                self.logger.warning(
                    "Provider describe failed for request %s; keeping stored state",
                    request.request_id,
                )
                return None, None
            else:
                return self._determine_acquire_status(
                    db_machines, provider_machines, request, provider_metadata
                )
        except ProviderContractError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to determine status from machines: {e}")
            return RequestStatus.IN_PROGRESS.value, "Status determination failed — will retry"

    # ------------------------------------------------------------------
    # Acquire path — trusts ProviderFulfilment exclusively
    # ------------------------------------------------------------------

    def _determine_acquire_status(
        self,
        db_machines: list[Machine],
        provider_machines: list[Machine],
        request: Request,
        provider_metadata: dict,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Map ProviderFulfilment state to RequestStatus for acquire requests."""
        fulfilment: Optional[ProviderFulfilment] = provider_metadata.get("provider_fulfilment")

        if fulfilment is None:
            raise ProviderContractError(
                f"Provider {getattr(request, 'provider_name', 'unknown')} did not emit "
                "ProviderFulfilment for acquire request. Every provider's "
                "check_hosts_status must return CheckHostsStatusResult with fulfilment."
            )

        state_map: dict[str, str] = {
            "fulfilled": RequestStatus.COMPLETED.value,
            "in_progress": RequestStatus.IN_PROGRESS.value,
            "partial": RequestStatus.PARTIAL.value,
            "failed": RequestStatus.FAILED.value,
        }
        mapped = state_map.get(fulfilment.state)
        if mapped is None:
            # Unknown state — treat as in_progress to be safe
            self.logger.warning(
                "Unknown fulfilment state '%s', treating as in_progress", fulfilment.state
            )
            return RequestStatus.IN_PROGRESS.value, fulfilment.message

        return mapped, fulfilment.message

    # ------------------------------------------------------------------
    # Return path — machine-state counting (unchanged)
    # ------------------------------------------------------------------

    def _determine_return_status(
        self,
        db_machines: list[Machine],
        provider_machines: list[Machine],
        request: Request,
        provider_metadata: dict,
    ) -> Tuple[Optional[str], Optional[str]]:
        """Determine return request status from machine termination states."""
        db_machine_count = len(db_machines)

        # For return requests: empty provider_machines *with* DB records means all
        # instances are gone from AWS — genuinely terminated.  But if we have
        # neither DB records nor provider records we cannot distinguish "all gone"
        # from a transient gap (e.g. provider API hiccup before any machines were
        # ever stored).  Treat that ambiguous case as IN_PROGRESS to avoid
        # prematurely stamping COMPLETED when provider_machines came back empty
        # before the instances ever appeared.
        if not provider_machines:
            if db_machines:
                # We had machines on record, now provider reports none — genuinely terminated.
                return (
                    RequestStatus.COMPLETED.value,
                    f"Return request completed: all machines terminated "
                    f"(no longer visible in provider) (total in DB: {db_machine_count})",
                )
            # Neither our records nor the provider have any machines.  This is not
            # sufficient evidence of termination — could be a transient DB/provider
            # gap.  Await further polls before flipping to a terminal state.
            return (
                RequestStatus.IN_PROGRESS.value,
                "Awaiting provider confirmation of termination",
            )

        shutting_down_count = sum(
            1 for m in provider_machines if m.status.value in ["shutting-down", "stopping"]
        )
        terminated_count = sum(
            1 for m in provider_machines if m.status.value in ["terminated", "stopped"]
        )
        running_count = sum(1 for m in provider_machines if m.status.value == "running")
        failed_count = sum(1 for m in provider_machines if m.status.value == "failed")

        # Compare against the number of machines the caller submitted for return.
        completion_target = request.requested_count

        effectively_done_count = terminated_count
        if effectively_done_count >= completion_target and running_count == 0:
            return (
                RequestStatus.COMPLETED.value,
                f"Return request completed: {terminated_count} terminated, "
                f"{shutting_down_count} shutting down "
                f"(total in DB: {db_machine_count})",
            )
        elif running_count > 0:
            return (
                RequestStatus.IN_PROGRESS.value,
                f"Return in progress: {running_count} machines still running, "
                f"awaiting termination (total in DB: {db_machine_count})",
            )
        elif failed_count > 0:
            unreadable = self._timed_out_unreadable_ids(provider_metadata)
            invalid = self._invalid_placement_ids(provider_metadata)
            detail = (
                f"; could not confirm termination of: {', '.join(unreadable)}" if unreadable else ""
            ) + (f"; invalid stored placement: {', '.join(invalid)}" if invalid else "")
            return (
                RequestStatus.FAILED.value,
                f"Return request failed: {failed_count} machines failed to terminate "
                f"(total in DB: {db_machine_count}){detail}",
            )
        else:
            return RequestStatus.IN_PROGRESS.value, "Instances terminating"

    @staticmethod
    def _timed_out_unreadable_ids(provider_metadata: Optional[dict]) -> list[str]:
        """Machine ids a provider gave up reading when it ended a return, else empty."""
        if not provider_metadata or not provider_metadata.get("return_unreadable_timed_out"):
            return []
        return [str(i) for i in provider_metadata.get("unreadable_resource_ids") or []]

    @staticmethod
    def _invalid_placement_ids(provider_metadata: Optional[dict]) -> list[str]:
        """Machine ids a provider could not place for reading, else empty."""
        return [
            str(i) for i in (provider_metadata or {}).get("invalid_placement_resource_ids") or []
        ]

    def _publish_events(self, events: Optional[list]) -> None:
        """Publish the events a saved request returned.

        Called after the unit of work has committed and outside any optimistic
        concurrency retry, so a retried write never emits a transition twice. The
        publisher never raises into the caller; a failure here is only logged.
        """
        if self._event_publisher is None or not events:
            return
        for event in events:
            try:
                self._event_publisher.publish(event)
            except Exception as exc:
                self.logger.warning("Failed to publish %s: %s", event.event_type, exc)

    def sweep_expired_deadline(self, request: Request) -> Request:
        """Resolve a request whose deadline has passed, without any provider call.

        A request the create flow never recorded resources for (its process died
        mid-provisioning) is skipped by every status sync, so this is the only
        thing that can still end it. The state machine decides whether the
        deadline applies; the flip is applied to a fresh read taken inside the
        write, with one re-read on a concurrent write.
        """
        now = self._state_machine.now()
        for attempt in range(_WRITE_ATTEMPTS):
            try:
                with self.uow_factory.create_unit_of_work() as uow:
                    current = uow.requests.get_by_id(request.request_id)
                    if current is None or current.status.is_terminal():
                        return current or request
                    swept = self._state_machine.evaluate_deadline(current, now=now)
                    if swept is current or swept.status == current.status:
                        return current
                    swept = swept.model_copy(update={"version": current.version + 1})
                    events = uow.requests.save(swept)
                self._publish_events(events)
                self.logger.info(
                    "Request %s passed its deadline and is now %s",
                    request.request_id.value,
                    swept.status.value,
                )
                return swept
            except ConcurrencyError:
                if attempt + 1 >= _WRITE_ATTEMPTS:
                    raise
        return request

    async def update_request_status(
        self,
        request: Request,
        status: str,
        message: str,
        provider_metadata: Optional[dict] = None,
        provider_machines: Optional[list[Machine]] = None,
    ) -> Request:
        """Route a status update through the fulfilment state machine and persist.

        The state machine is the single write authority for ``Request.status``.
        The ``PARTIAL_PENDING`` holding state and the deadline sweep replace the
        old terminal-``PARTIAL`` upgrade hack: an illegal transition (e.g. any
        write to an already-terminal request other than an allowed upgrade) is
        rejected by the state machine and surfaces here as a no-op — the request
        is returned unchanged and nothing is persisted.

        When ``provider_metadata`` carries a ``provider_fulfilment`` the verdict
        is fed to the machine as a ``PROVIDER_VERDICT`` event (the machine owns
        the state mapping, including the deadline-dependent partial resolution)
        and the fulfilment snapshot is cached in ``metadata["last_fulfilment"]``
        so ``RequestDTO.from_domain`` can surface capacity fields.

        ``provider_machines`` are the machines of the provider read the caller just
        made. When the deadline has passed they decide the outcome (see
        :meth:`_fresh_running_count`); a request that owes a release because of it
        has that release started after the save and the events are published.
        """
        from orb.domain.request.exceptions import InvalidRequestStateError

        now = self._state_machine.now()
        fulfilment: Optional[ProviderFulfilment] = (
            provider_metadata.get("provider_fulfilment") if provider_metadata else None
        )
        if fulfilment is None and self._synthesise_fulfilment(status, message) is None:
            self.logger.debug(
                "Unknown status %r for request %s; leaving unchanged",
                status,
                request.request_id.value,
            )
            return request

        # The request passed in was loaded before the caller's provider call,
        # which can take a long time. The new state is therefore always built
        # from a fresh read taken inside the write, never from that copy, so a
        # cancel (or any other change) made meanwhile is neither undone nor
        # saved over with an older version.
        updated_request: Request = request
        events: Optional[list] = None
        for attempt in range(_WRITE_ATTEMPTS):
            try:
                with self.uow_factory.create_unit_of_work() as uow:
                    current = uow.requests.get_by_id(request.request_id)
                    if current is None:
                        return request
                    try:
                        updated_request, changed = self._build_status_update(
                            current,
                            status,
                            message,
                            fulfilment,
                            now,
                            provider_machines,
                            self._timed_out_unreadable_ids(provider_metadata),
                            self._invalid_placement_ids(provider_metadata),
                        )
                    except InvalidRequestStateError as exc:
                        # Illegal transition (e.g. terminal request, backward
                        # step): the state machine refusing an out-of-order
                        # write is not an error. Leave the request untouched.
                        self.logger.debug(
                            "State machine rejected transition for request %s: %s",
                            request.request_id.value,
                            exc,
                        )
                        return current
                    if not changed:
                        return current
                    # One logical write is one version step: the mutators the
                    # build above chains each bump the version, and a
                    # version-checked store accepts only stored + 1.
                    updated_request = updated_request.model_copy(
                        update={"version": current.version + 1}
                    )
                    events = uow.requests.save(updated_request)
                break
            except ConcurrencyError as exc:
                # Another writer saved between our read and our save. Re-read
                # and re-apply once; never save the copy we already built.
                if attempt + 1 >= _WRITE_ATTEMPTS:
                    self.logger.error(
                        "Request %s changed concurrently; status update not persisted: %s",
                        request.request_id.value,
                        exc,
                    )
                    raise
                self.logger.debug(
                    "Concurrent write on request %s; re-reading and re-applying",
                    request.request_id.value,
                )
            except Exception as e:
                self.logger.error(f"Failed to persist request status update: {e}")
                raise

        self._publish_events(events)
        # After the save and the publication, outside the retry loop: the release
        # runs in the background and never holds up the caller.
        if self._deadline_release is not None:
            self._deadline_release.enqueue_if_owed(updated_request)
        self.logger.info(
            "Updated request %s status to %s",
            request.request_id.value,
            updated_request.status.value,
        )
        return updated_request

    @staticmethod
    def _fresh_running_count(
        request: Request,
        fulfilment: Optional[ProviderFulfilment],
        provider_machines: Optional[list[Machine]],
    ) -> Optional[int]:
        """Count the request's running machines in the provider read just made.

        The count comes from the machines the read returned for the request's own
        ids, and only when it returned at least one of them: an empty, failed or
        placeholder read says nothing, and None (unknown) is returned. Providers
        report ``running_count=0`` while a lookup is still failing, so the verdict's
        count is used only as a fallback when it is above zero. A ``fulfilled``
        verdict counts as the requested count.
        """
        if fulfilment is not None and fulfilment.state == "fulfilled":
            return request.requested_count
        if provider_machines and not isinstance(provider_machines, FailedProviderFetch):
            ours = set(request.machine_ids)
            mine = [m for m in provider_machines if m.machine_id.value in ours]
            if mine:
                return sum(1 for m in mine if m.status == MachineStatus.RUNNING)
        if fulfilment is not None and fulfilment.running_count and fulfilment.running_count > 0:
            return fulfilment.running_count
        return None

    def _build_status_update(
        self,
        request: Request,
        status: str,
        message: str,
        fulfilment: Optional[ProviderFulfilment],
        now: datetime,
        provider_machines: Optional[list[Machine]] = None,
        unreadable_ids: Optional[list[str]] = None,
        invalid_ids: Optional[list[str]] = None,
    ) -> Tuple[Request, bool]:
        """Apply the state machine to ``request``; return (new request, changed).

        Raises ``InvalidRequestStateError`` when the machine refuses the move.
        """
        fresh_read = provider_machines is not None
        running_count = self._fresh_running_count(request, fulfilment, provider_machines)
        if fulfilment is not None:
            updated_request = self._state_machine.apply(
                request,
                FulfilmentEvent.PROVIDER_VERDICT,
                now=now,
                fulfilment=fulfilment,
                message=message,
                running_count=running_count,
                fresh_read=fresh_read,
            )
        else:
            # No provider fulfilment (return path, or explicit status set):
            # synthesise a verdict from the requested status string so the
            # same state-machine policy applies uniformly.
            synthetic = self._synthesise_fulfilment(status, message)
            if synthetic is None:  # callers screen out unknown statuses first
                raise ValueError(f"Unknown request status: {status!r}")
            updated_request = self._state_machine.apply(
                request,
                FulfilmentEvent.PROVIDER_VERDICT,
                now=now,
                fulfilment=synthetic,
                message=message,
                running_count=running_count,
                fresh_read=fresh_read,
            )

        # Reconcile the persisted ``successful_count`` against the authoritative
        # machine_ids count for still-progressing/terminal-success states. The
        # state machine does not touch successful_count; instant-fulfilment
        # providers (EC2Fleet instant) report "fulfilled" without emitting
        # instance_ids, so machine_ids is the source of truth. This runs even on
        # an idempotent status re-application so a lagging counter still heals.
        changed = updated_request is not request
        if updated_request.status in (
            RequestStatus.COMPLETED,
            RequestStatus.PARTIAL,
            RequestStatus.PARTIAL_PENDING,
            RequestStatus.IN_PROGRESS,
        ):
            actual_count = len(updated_request.machine_ids)
            if actual_count and actual_count != updated_request.successful_count:
                updated_request = updated_request.model_copy(
                    update={"successful_count": actual_count}
                )
                changed = True

        # A return that ended because machines could not be read, or have an
        # invalid stored placement, records which ones so the operator can check
        # the cluster for them.
        unread = {
            "unreadable_resource_ids": list(unreadable_ids or []),
            "invalid_placement_resource_ids": list(invalid_ids or []),
        }
        unread = {k: v for k, v in unread.items() if v}
        if unread and updated_request.status == RequestStatus.FAILED:
            updated_request = updated_request.update_metadata(unread)
            changed = True

        # Cache the latest ProviderFulfilment snapshot so DTO callers can surface it.
        if fulfilment is not None:
            snapshot = dataclasses.asdict(fulfilment)
            # ``diagnostic`` is a pydantic value object inside a frozen dataclass;
            # dataclasses.asdict leaves it as a nested value — drop it from the
            # metadata snapshot (the structured diagnostic lives on the request
            # aggregate itself, not in the capacity snapshot).
            snapshot.pop("diagnostic", None)
            updated_request = updated_request.with_last_fulfilment(snapshot)
            changed = True

        return updated_request, changed

    @staticmethod
    def _synthesise_fulfilment(status: str, message: str) -> Optional[ProviderFulfilment]:
        """Build a ProviderFulfilment verdict from a plain status string.

        Used for the return path (machine-count based) and any caller that
        supplies a status without a provider verdict, so all writes flow through
        the same state-machine policy. Returns None for unknown statuses.
        """
        try:
            target = RequestStatus(status)
        except ValueError:
            return None

        state_map: dict[RequestStatus, str] = {
            RequestStatus.COMPLETED: "fulfilled",
            RequestStatus.IN_PROGRESS: "in_progress",
            RequestStatus.ACQUIRING: "in_progress",
            RequestStatus.PARTIAL: "partial",
            RequestStatus.PARTIAL_PENDING: "partial",
            RequestStatus.FAILED: "failed",
        }
        mapped = state_map.get(target)
        if mapped is None:
            return None
        return ProviderFulfilment(state=mapped, message=message)  # type: ignore[arg-type]  # __init__ declares state as FulfilmentState; the value passed is str

    def map_machine_status_to_result(self, status: str, request_type: RequestType) -> str:
        """Map machine status to result code."""
        if request_type == RequestType.RETURN:
            if status in ["terminated", "stopped"]:
                return "succeed"
            elif status in ["pending", "terminating", "shutting-down", "stopping", "running"]:
                return "executing"
            else:
                return "fail"
        elif status == "running":
            return "succeed"
        elif status in ["pending", "launching"]:
            return "executing"
        else:
            return "fail"
