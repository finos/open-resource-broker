"""Fleet release behaviour when AWS accepts only some of the instances for termination.

The functions take the release manager as ``mgr`` and use its fleet-type hooks.
"""

from typing import Any

from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError
from orb.providers.aws.infrastructure.handlers.shared.delete_outcome import emit_alert
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError

_LEAVING_STATES = {"shutting-down", "terminated"}


def restore_capacity(
    mgr: Any,
    decision: Any,
    fleet_id: str,
    fleet_details: dict[str, Any],
    error: Exception,
    extra: dict[str, Any],
) -> None:
    """Give back the capacity taken before a terminate call that did not finish.

    A maintain fleet's target was lowered for every returned id before the terminate
    call. The unaccepted instances still run and the fleet still counts them, so the
    target goes back up by their weight (``mgr._raise_target_capacity``); otherwise the
    retry lowers it for them a second time. When this restore call itself fails, the
    retry does lower it a second time: an alert is raised, and the empty-fleet guard in
    ``_compute_teardown_flag`` stops the early full return from deleting a fleet that
    still has other members.

    *error* is the terminate failure. A ``PartialTerminateError`` restores the weight of
    its unaccepted ids; any other error means the whole call failed and the full amount
    subtracted is restored.

    Cost window: if a timed-out terminate was in fact processed by AWS, the restore
    raises the target for instances that are already gone. A maintain fleet can launch
    paid replacements before the retry lowers the target again, and ``noTermination``
    means those extras are not reaped. The restore is kept because leaving the target
    lowered is the worse outcome; it is not free of side effects.
    """
    if not decision.requires_capacity_reduction:
        return
    failed_ids = error.failed_ids if isinstance(error, PartialTerminateError) else None
    if failed_ids is None and "capacity_reduced_by" not in extra:
        return
    try:
        if failed_ids is None:
            weight = extra["capacity_reduced_by"]
        else:
            weight = mgr._extract_capacity_input(fleet_id, fleet_details, failed_ids)[1][
                "weighted_capacity_to_return"
            ]
            weight = min(weight, extra.get("capacity_reduced_by", weight))
        mgr._raise_target_capacity(fleet_id, weight, extra)
    except Exception as exc:
        emit_alert(
            mgr._logger,
            "aws.fleet_capacity_restore_failed",
            f"Could not restore {mgr._fleet_label()} {fleet_id} target capacity after a partial "
            f"terminate; a retry lowers it again for "
            f"{failed_ids if failed_ids is not None else 'the whole call'}: {exc}",
            resource_type="fleet",
            resource_id=fleet_id,
            request_id=mgr._resolve_request_id(fleet_details),
            reason=str(exc),
        )


def terminate_members(mgr: Any, fleet_id: str, member_ids: list[str], fleet_label: str) -> None:
    """Terminate fleet members that are not the caller's ids; a partial result is a plain failure."""
    try:
        mgr._terminate_instances(fleet_id, member_ids)
    except PartialTerminateError as partial:
        raise AWSInfrastructureError(
            f"{fleet_label} {fleet_id} was deleted without terminating its instances; "
            f"still running: {', '.join(partial.failed_ids)}"
        ) from partial


def empty_fleet_fallback(
    mgr: Any, fleet_id: str, excluded_ids: set[str], decision: Any, fleet_label: str
) -> bool:
    """Decide teardown when the capacity arithmetic says partial but the fleet may be empty.

    Maintain fleets (weighted-capacity edge case) use the plain empty-fleet guard. Request
    fleets are only torn down when the member listing is demonstrably current (it still
    names a returned id) and every other member is shutting down or gone: a lagging, empty
    listing must not delete a fleet whose instances still run, and the retry of a partial
    terminate has to see the first call's accepted ids as leaving, not as live.
    """
    maintain = decision.requires_capacity_reduction
    if maintain:
        empty = mgr._fleet_has_no_remaining_instances(fleet_id, excluded_ids)
    else:
        empty = _members_all_leaving(mgr, fleet_id, excluded_ids)
    if empty:
        mgr._logger.info(
            "%s %s has no remaining active instances; treating as full return",
            fleet_label,
            fleet_id,
        )
        if maintain:
            mgr._zero_capacity_before_teardown(fleet_id)
    return bool(empty)


def _members_all_leaving(mgr: Any, fleet_id: str, excluded_ids: set[str]) -> bool:
    members = mgr._list_fleet_instance_ids(fleet_id)
    if members is None or not excluded_ids.intersection(members):
        # Ambiguous listing: teardown is skipped, so a fleet that is really empty is
        # left behind. Make that visible.
        emit_alert(
            mgr._logger,
            "aws.fleet_teardown_skipped",
            f"Skipped teardown of {mgr._fleet_label()} {fleet_id}: its member listing is "
            f"ambiguous for the returned instances {sorted(excluded_ids)}; "
            "the fleet may be left behind",
            resource_type="fleet",
            resource_id=fleet_id,
            reason="ambiguous member listing",
            level="warning",
        )
        return False
    remaining = [i for i in members if i not in excluded_ids]
    if not remaining:
        return True
    try:
        reservations = mgr._retry(
            mgr._aws_client.ec2_client.describe_instances,
            operation_type="read_only",
            InstanceIds=remaining,
        ).get("Reservations", [])
        states = [
            (i.get("State") or {}).get("Name") for r in reservations for i in r.get("Instances", [])
        ]
    except Exception as exc:
        mgr._logger.warning("Could not read states of %s members: %s", fleet_id, exc)
        return False
    return len(states) == len(remaining) and all(s in _LEAVING_STATES for s in states)
