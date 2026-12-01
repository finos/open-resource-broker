"""Base class for fleet release managers.

Captures the shared release-teardown flow used by both EC2Fleet and SpotFleet
release managers so new fleet types (e.g. a hypothetical Spot Block type)
have a tested template to follow without duplicating decision logic.

The flow implemented here:

0. Take the per-fleet release lock (see ``fleet_release_lock``).
1. Fetch fresh fleet details under the lock; details supplied by the caller may
   predate a concurrent return and are used only when the fetch raises.
2. Extract fleet_type, target_capacity, and weighted-capacity sum from details.
3. Build a FleetCapacityInput and call compute_fleet_release_decision.
4. Optionally reduce capacity (maintain-type only).
5. Terminate instances.
6. Decide whether to cancel/delete the fleet:
   - Request-type: call _fleet_has_no_remaining_instances as an
     eventual-consistency guard before deleting.
   - Maintain-type: is_full_return=True → delete only when
     _fleet_has_no_remaining_instances confirms nothing outside the returned
     set is still running (the delete terminates every member); the same
     check is the fallback for the weighted-capacity edge case.
   - Instant-type (has_fleet_record=False): delete only on a full return
     (deleting an instant fleet terminates every instance it still holds).
7. Clean up the associated ORB launch template. For instant fleets this runs
   on every return; the cleanup keeps the template while other instances of
   the request are live and removes it on the return of the last one.

Parts that differ between fleet types (AWS API shape, API calls, tag keys) are
delegated to abstract methods implemented by each subclass.
"""

from abc import ABC, abstractmethod
from typing import Any, Callable, Iterable, Optional

from orb.domain.base.ports import LoggingPort
from orb.infrastructure.adapters.ports.request_adapter_port import RequestAdapterPort
from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError
from orb.providers.aws.infrastructure.aws_client import AWSClient
from orb.providers.aws.infrastructure.handlers.fleet_release_lock import (
    DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    fleet_release_lock,
)
from orb.providers.aws.infrastructure.handlers.fleet_release_policy import (
    FleetCapacityInput,
    FleetReleaseDecision,
    compute_fleet_release_decision,
)
from orb.providers.aws.infrastructure.handlers.shared.delete_outcome import (
    emit_alert,
    region_of,
    unwrap_aws_error,
)
from orb.providers.aws.infrastructure.handlers.shared.fleet_partial_terminate import (
    empty_fleet_fallback,
    restore_capacity,
    terminate_members,
)
from orb.providers.aws.utilities.aws_operations import AWSOperations
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError


class BaseFleetReleaseManager(ABC):
    """Abstract base for EC2Fleet and SpotFleet release managers.

    Subclasses implement the AWS-API-specific abstract methods; this class
    owns the shared orchestration flow so the two concrete managers stay thin.
    """

    def __init__(
        self,
        aws_client: AWSClient,
        aws_ops: AWSOperations,
        request_adapter: Optional[RequestAdapterPort],
        cleanup_on_zero_capacity_fn: Callable[..., None],
        logger: LoggingPort,
        retry_fn: Callable[..., Any],
    ) -> None:
        self._aws_client = aws_client
        self._aws_ops = aws_ops
        self._request_adapter = request_adapter
        self._cleanup_on_zero_capacity = cleanup_on_zero_capacity_fn
        self._logger = logger
        self._retry = retry_fn
        self._lock_timeout = DEFAULT_ACQUIRE_TIMEOUT_SECONDS

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def release(
        self,
        fleet_id: str,
        instance_ids: list[str],
        fleet_details: dict[str, Any],
        request_id: str = "",
    ) -> bool:
        """Release hosts for a single fleet with proper fleet lifecycle management.

        Releases of the same fleet are serialised, so each capacity reduction is
        computed from the target the previous return left behind. The fleet is
        described again once the lock is held and that description, not
        ``fleet_details``, decides capacity, because ``fleet_details`` may predate a
        return that finished while this one waited. An empty description means the
        fleet no longer exists.

        The serialisation holds within one process only. The EC2 API offers no
        compare-and-set, so returns made from another process (another server
        worker, or ``orb return`` beside a server) can still interleave; after
        lowering the target the new value is read back and a warning is logged if
        it is not the value just set.

        A fleet that is already deleted or cancelled is never modified or deleted
        again: capacity reduction and the fleet delete are skipped, the named
        instances are still terminated and the launch template is still tidied.

        Args:
            fleet_id: The fleet identifier (EC2 Fleet ID or Spot Fleet request ID).
            instance_ids: Instance IDs to terminate within this fleet.  Pass an
                empty list to cancel/delete the entire fleet unconditionally.
            fleet_details: Fleet description known to the caller. Used only when
                describing the fleet under the lock raises.
            request_id: ORB request ID used for launch-template cleanup when
                the fleet record is no longer available (instant-fleet case).

        Returns:
            True when the fleet was already deleted or cancelled before this call.

        Raises:
            FleetReleaseBusyError: Another release of this fleet did not finish
                within the lock timeout; the return can be retried.
        """
        with fleet_release_lock(fleet_id, self._lock_timeout):
            return self._release_locked(
                fleet_id,
                instance_ids,
                self._fleet_details_under_lock(fleet_id, fleet_details),
                request_id,
            )

    def _fleet_details_under_lock(self, fleet_id: str, supplied: dict[str, Any]) -> dict[str, Any]:
        """Describe the fleet now that the lock is held.

        A describe that succeeds is authoritative, including an empty result: the
        fleet is gone, and the release must see that. The caller's description is
        used only when the describe raises, so a failing describe does not by
        itself block a return that the supplied details would have allowed.
        """
        try:
            fresh = self._fetch_fleet_details(fleet_id)
        except Exception as exc:
            if not supplied:
                raise
            self._logger.warning(
                "Could not describe %s %s under the release lock (%s); using the details "
                "the caller supplied",
                self._fleet_label(),
                fleet_id,
                exc,
            )
            return supplied
        return fresh if isinstance(fresh, dict) else supplied

    def _release_locked(
        self,
        fleet_id: str,
        instance_ids: list[str],
        fleet_details: dict[str, Any],
        request_id: str,
    ) -> bool:
        """Release body; runs with the fleet's release lock held and fresh *fleet_details*."""
        fleet_label = self._fleet_label()
        self._logger.info(
            "Processing %s %s with %d instances", fleet_label, fleet_id, len(instance_ids)
        )

        try:
            request_id = self._resolve_request_id(fleet_details, request_id)
            already_gone = self._is_fleet_terminal(fleet_details)

            if already_gone:
                self._release_from_terminal_fleet(
                    fleet_id, instance_ids, fleet_details, request_id, fleet_label
                )
                return True

            capacity_input, extra = self._extract_capacity_input(
                fleet_id, fleet_details, instance_ids
            )

            if instance_ids:
                decision = compute_fleet_release_decision(capacity_input)

                if decision.requires_capacity_reduction:
                    self._reduce_capacity(fleet_id, capacity_input, extra, decision)

                try:
                    self._terminate_instances(fleet_id, instance_ids)
                except PartialTerminateError as partial:
                    restore_capacity(self, decision, fleet_id, fleet_details, partial, extra)
                    raise
                self._logger.info(
                    "Terminated %s %s instances: %s", fleet_label, fleet_id, instance_ids
                )

                should_teardown = self._compute_teardown_flag(
                    fleet_id, instance_ids, decision, fleet_label
                )

                self._handle_post_terminate(
                    fleet_id,
                    fleet_details,
                    decision,
                    should_teardown,
                    extra,
                    request_id,
                    fleet_label,
                    instance_ids,
                )
            else:
                # No specific instances — cancel/delete the entire fleet. The
                # members are read first: the cancel terminates them
                # asynchronously, and the launch template in-use check must not
                # mistake them for live instances.
                member_ids = self._list_fleet_instance_ids(fleet_id)
                self._cancel_or_delete_fleet(fleet_id, terminate_instances=True)
                self._logger.info("Cancelled entire %s: %s", fleet_label, fleet_id)
                if member_ids is None:
                    # Members unknown: leave the template for the cleanup on the
                    # later return rather than keep or delete it blindly.
                    self._logger.warning(
                        "Skipping launch template cleanup for %s %s (members unknown)",
                        fleet_label,
                        fleet_id,
                    )
                else:
                    self._cleanup_launch_template(fleet_details, request_id, member_ids)
            return False

        except Exception as exc:
            self._logger.error("Failed to terminate %s %s: %s", fleet_label, fleet_id, exc)
            raise

    def _release_from_terminal_fleet(
        self,
        fleet_id: str,
        instance_ids: list[str],
        fleet_details: dict[str, Any],
        request_id: str,
        fleet_label: str,
    ) -> None:
        """Release instances of a fleet that is already deleted or cancelled.

        The fleet must not be modified or deleted again: a modify on a deleted
        fleet fails, and the delete has already happened. The named instances
        are terminated directly and the launch template is tidied.
        """
        self._logger.info(
            "%s %s is already deleted or cancelled; skipping capacity reduction and fleet deletion",
            fleet_label,
            fleet_id,
        )
        if instance_ids:
            self._terminate_instances(fleet_id, instance_ids)
            self._logger.info("Terminated %s %s instances: %s", fleet_label, fleet_id, instance_ids)
            self._cleanup_launch_template(fleet_details, request_id, instance_ids)
            return
        member_ids = self._list_fleet_instance_ids(fleet_id)
        if self._fleet_instances_still_running(fleet_details):
            # The fleet was deleted without terminating its instances, so they keep
            # running and billing. Ask for them to be terminated again, then terminate
            # the members directly in case the repeated request is ignored.
            try:
                self._cancel_or_delete_fleet(fleet_id, terminate_instances=True)
            except Exception as exc:
                self._logger.warning(
                    "Could not re-issue the delete of %s %s with termination: %s",
                    fleet_label,
                    fleet_id,
                    exc,
                )
            if member_ids is None:
                raise AWSInfrastructureError(
                    f"{fleet_label} {fleet_id} was deleted without terminating its instances "
                    "and they could not be listed; they may still be running"
                )
            if member_ids:
                terminate_members(self, fleet_id, member_ids, fleet_label)
                self._logger.info(
                    "Terminated instances of %s %s left running: %s",
                    fleet_label,
                    fleet_id,
                    member_ids,
                )
        if member_ids is None:
            self._logger.warning(
                "Skipping launch template cleanup for %s %s (members unknown)",
                fleet_label,
                fleet_id,
            )
        else:
            self._cleanup_launch_template(fleet_details, request_id, member_ids)

    # ------------------------------------------------------------------
    # Shared helpers (non-abstract)
    # ------------------------------------------------------------------

    def _compute_teardown_flag(
        self,
        fleet_id: str,
        instance_ids: list[str],
        decision: FleetReleaseDecision,
        fleet_label: str,
    ) -> bool:
        """Determine whether the fleet should be cancelled/deleted after instance termination.

        For request-type fleets (requires_capacity_reduction=False, has_fleet_record=True)
        the _fleet_has_no_remaining_instances guard is consulted to prevent
        stranding running instances due to AWS API eventual-consistency lag.

        For maintain-type fleets the same guard gates a full return, since the
        maintain delete terminates every member and the target can be below the
        live count. It is also used when capacity arithmetic alone says partial
        (is_full_return=False) but the fleet may be physically empty — a
        weighted-capacity edge case.

        Instant fleets (has_fleet_record=False) use the capacity arithmetic alone:
        the fleet is only deleted on a full return, because deleting an instant
        fleet terminates every instance it still holds.
        """
        should_teardown = decision.is_full_return

        if (
            should_teardown
            and not decision.requires_capacity_reduction
            and decision.has_fleet_record
        ):
            # Request-type: verify no instances remain before cancelling/deleting.
            should_teardown = self._fleet_has_no_remaining_instances(fleet_id, set(instance_ids))
            if should_teardown:
                self._logger.info(
                    "%s %s has no remaining active instances; cancelling/deleting request-type fleet",
                    fleet_label,
                    fleet_id,
                )
        elif should_teardown and decision.has_fleet_record and decision.requires_capacity_reduction:
            # Maintain-type full return by arithmetic. The target can sit below the
            # live count (no-termination capacity reductions, returned instances the
            # fleet no longer lists), and the maintain delete terminates every member,
            # so only delete when nothing outside the returned set is still running.
            # Otherwise the fleet stays at its reduced target, which keeps the other
            # instances and launches nothing; their own return deletes the fleet.
            should_teardown = self._fleet_has_no_remaining_instances(fleet_id, set(instance_ids))
            if not should_teardown:
                self._logger.warning(
                    "%s %s still has instances outside the returned set; "
                    "keeping the maintain fleet instead of deleting it",
                    fleet_label,
                    fleet_id,
                )
        elif not should_teardown and decision.has_fleet_record:
            should_teardown = empty_fleet_fallback(
                self, fleet_id, set(instance_ids), decision, fleet_label
            )

        return should_teardown

    def _handle_post_terminate(
        self,
        fleet_id: str,
        fleet_details: dict[str, Any],
        decision: FleetReleaseDecision,
        should_teardown: bool,
        extra: dict[str, Any],
        request_id: str,
        fleet_label: str,
        released_instance_ids: Optional[Iterable[str]] = None,
    ) -> None:
        """Handle fleet-level teardown and launch-template cleanup after instance termination."""
        if should_teardown and decision.has_fleet_record:
            self._logger.info("%s %s is empty, cancelling/deleting fleet", fleet_label, fleet_id)
            # Instances were already terminated above; pass terminate_instances=False.
            # Implementations that need different termination semantics (e.g. EC2Fleet
            # maintain fleets that use TerminateInstances=True as a safety net) handle
            # this distinction inside their _cancel_or_delete_fleet override via is_maintain.
            try:
                self._cancel_or_delete_fleet(
                    fleet_id,
                    terminate_instances=False,
                    is_maintain=decision.requires_capacity_reduction,
                )
            except Exception as exc:
                # Instances are gone, so the release itself succeeded; the
                # leftover fleet object is surfaced as an alert instead.
                maintain = decision.requires_capacity_reduction
                self._alert_fleet_delete_failed(
                    fleet_id, fleet_label, request_id, exc, may_relaunch=maintain
                )
                if maintain:
                    # A maintain fleet that survives can relaunch instances, so
                    # the release must not look successful.
                    raise AWSInfrastructureError(
                        f"Could not delete maintain {fleet_label} {fleet_id} after "
                        f"terminating its instances; it may relaunch instances: "
                        f"{unwrap_aws_error(exc)}"
                    ) from exc
                return
            self._cleanup_launch_template(fleet_details, request_id, released_instance_ids)
        elif not decision.has_fleet_record:
            if should_teardown:
                # Instant fleet fully returned — AWS may not have auto-deleted the
                # fleet record. Attempt an explicit delete; "already gone" responses
                # count as success and any other failure is alerted without failing
                # the release. The returned instances are already terminated, so the
                # delete must not terminate anything else.
                try:
                    self._cancel_or_delete_fleet(
                        fleet_id,
                        terminate_instances=False,
                        is_maintain=False,
                    )
                    self._logger.info(
                        "Deleted instant %s %s (instances already terminated)",
                        fleet_label,
                        fleet_id,
                    )
                except Exception as exc:
                    self._alert_fleet_delete_failed(fleet_id, fleet_label, request_id, exc)
            else:
                # Deleting an instant fleet terminates every instance it still
                # holds, so a partial return leaves the fleet alone.
                self._logger.info(
                    "Partial return from instant %s %s; keeping the fleet",
                    fleet_label,
                    fleet_id,
                )
            # Runs on every return: the cleanup keeps the template while other
            # instances of the request are live, so the return of the last one
            # removes it even when the capacity arithmetic never reads as full.
            self._cleanup_launch_template(fleet_details, request_id, released_instance_ids)

    def _alert_fleet_delete_failed(
        self,
        fleet_id: str,
        fleet_label: str,
        request_id: str,
        exc: BaseException,
        may_relaunch: bool = False,
    ) -> None:
        """Emit the alertable record for a fleet object left behind after release."""
        reason = str(unwrap_aws_error(exc))
        consequence = (
            "it is a maintain fleet and may relaunch instances"
            if may_relaunch
            else "it counts against account quotas"
        )
        emit_alert(
            self._logger,
            "aws.fleet_delete_failed",
            f"Could not delete {fleet_label} {fleet_id}; the fleet object is left behind "
            f"and {consequence}: {reason}",
            resource_type=self._fleet_label().lower().replace(" ", "_"),
            resource_id=fleet_id,
            request_id=request_id,
            region=region_of(self._aws_client),
            reason=reason,
        )

    def _warn_if_target_changed(
        self, fleet_id: str, expected: int, observed: Optional[int]
    ) -> None:
        """Log a warning when the target read back after a reduction is not the value set.

        Concurrent returns from another process are not serialised, so this is the
        only trace such an interleaving leaves. *observed* is None when the read
        failed, which says nothing.
        """
        if observed is not None and observed != expected:
            self._logger.warning(
                "%s %s target capacity reads %s after being set to %s; another release or "
                "modification of this fleet may have run at the same time (returns are "
                "serialised within one process only)",
                self._fleet_label(),
                fleet_id,
                observed,
                expected,
            )

    def _zero_capacity_before_teardown(self, fleet_id: str) -> None:
        """Attempt to zero fleet capacity before cancellation to prevent replacement launches.

        Called from _compute_teardown_flag for the maintain-type weighted-capacity
        edge case where is_full_return was False from arithmetic but the live
        describe confirms no instances remain.  Errors are logged as warnings so
        that teardown continues even if the capacity-zero call fails.
        """
        try:
            self._zero_capacity(fleet_id)
        except Exception as exc:
            self._logger.warning(
                "Failed to zero %s %s capacity before cancellation: %s",
                self._fleet_label(),
                fleet_id,
                exc,
            )

    # ------------------------------------------------------------------
    # Abstract methods — implemented by each concrete subclass
    # ------------------------------------------------------------------

    @abstractmethod
    def _fleet_label(self) -> str:
        """Return a human-readable fleet type label for log messages (e.g. "Spot Fleet")."""

    def _is_fleet_terminal(self, fleet_details: dict[str, Any]) -> bool:
        """Return True when the described fleet is already deleted or cancelled.

        Fleet types override this; the default treats every fleet as live.
        """
        return False

    def _fleet_instances_still_running(self, fleet_details: dict[str, Any]) -> bool:
        """Return True when the fleet was deleted or cancelled but kept its instances running."""
        return False

    @abstractmethod
    def _fetch_fleet_details(self, fleet_id: str) -> dict[str, Any]:
        """Fetch the current fleet description from AWS (an empty dict when not found).

        Returns:
            The raw fleet details dict (the structure varies by fleet type).
        """

    @abstractmethod
    def _extract_capacity_input(
        self,
        fleet_id: str,
        fleet_details: dict[str, Any],
        instance_ids: list[str],
    ) -> tuple[FleetCapacityInput, dict[str, Any]]:
        """Extract fleet_type, capacity numbers, and weighted sum from fleet details.

        Args:
            fleet_id: The fleet identifier; needed for the weighted-capacity
                describe API call to look up per-instance weights.
            fleet_details: Raw fleet description dict.
            instance_ids: Instance IDs being returned.

        Returns:
            A ``(FleetCapacityInput, extra)`` pair where *extra* carries any
            fleet-type-specific data needed by _reduce_capacity or
            _cancel_or_delete_fleet (e.g. on-demand capacity for SpotFleet).
        """

    @abstractmethod
    def _reduce_capacity(
        self,
        fleet_id: str,
        capacity_input: FleetCapacityInput,
        extra: dict[str, Any],
        decision: FleetReleaseDecision,
    ) -> None:
        """Reduce the fleet's target capacity before terminating instances.

        Only called when decision.requires_capacity_reduction is True (maintain
        fleets).  Prevents AWS from launching replacement instances to fill the
        capacity that is about to be freed by instance termination.
        """

    @abstractmethod
    def _terminate_instances(self, fleet_id: str, instance_ids: list[str]) -> None:
        """Terminate the specified instances that belong to this fleet."""

    @abstractmethod
    def _cancel_or_delete_fleet(
        self,
        fleet_id: str,
        terminate_instances: bool,
        is_maintain: bool = False,
    ) -> None:
        """Cancel (SpotFleet) or delete (EC2Fleet) the fleet record.

        Args:
            fleet_id: Fleet identifier.
            terminate_instances: Whether the API call should also terminate any
                remaining instances (True for full-fleet teardown; False when
                instances have already been terminated).
            is_maintain: True when the fleet is a maintain-type fleet.  Some
                implementations use different deletion semantics for maintain
                vs request fleets (e.g. EC2Fleet uses _delete_fleet for maintain
                to get TerminateInstances=True behaviour).
        """

    @staticmethod
    def _resolve_request_id(fleet_details: dict[str, Any], request_id: str = "") -> str:
        """Return the ORB request ID, falling back to the fleet's ``orb:request-id`` tag.

        Return paths do not know the originating request; the fleet's tags (EC2
        Fleet ``Tags`` or Spot Fleet request ``TagSpecifications``) carry it.
        """
        if request_id or not fleet_details:
            return request_id
        tags: list[Any] = list(fleet_details.get("Tags") or [])
        for spec in (fleet_details.get("SpotFleetRequestConfig") or {}).get(
            "TagSpecifications"
        ) or []:
            tags.extend(spec.get("Tags") or [])
        for tag in tags:
            if isinstance(tag, dict) and tag.get("Key") == "orb:request-id":
                return str(tag.get("Value") or "")
        return ""

    def _list_fleet_instance_ids(self, fleet_id: str) -> Optional[list[str]]:
        """Return the ids of the fleet's current instances, or None when unknown."""
        return None

    @abstractmethod
    def _fleet_has_no_remaining_instances(self, fleet_id: str, excluded_ids: set[str]) -> bool:
        """Return True when no active instances outside *excluded_ids* remain in the fleet.

        Implementations must use the appropriate AWS describe call for the fleet
        type.  Should return False on any error (safe default — assume non-empty).

        Args:
            fleet_id: Fleet identifier.
            excluded_ids: Instance IDs already submitted for termination; treat
                these as gone when checking for remaining instances.
        """

    @abstractmethod
    def _zero_capacity(self, fleet_id: str) -> None:
        """Set the fleet's target capacity to zero before cancellation.

        Called for the maintain-type weighted-capacity fallback path to prevent
        AWS from launching replacement instances during the cancellation window.
        """

    @abstractmethod
    def _cleanup_launch_template(
        self,
        fleet_details: dict[str, Any],
        request_id: str = "",
        released_instance_ids: Optional[Iterable[str]] = None,
    ) -> None:
        """Delete the ORB-managed launch template associated with this fleet.

        Args:
            fleet_details: Raw fleet description dict.
            request_id: Fallback ORB request ID when the fleet record is
                unavailable or lacks the orb:request-id tag.
            released_instance_ids: Instances just submitted for termination;
                ignored when checking whether the request still has live ones.
        """
