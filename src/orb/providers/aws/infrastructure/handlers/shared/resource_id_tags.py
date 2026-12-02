"""Tag resources with ``orb:resource-id`` after the call that created them.

EC2 Fleet, Spot Fleet and RunInstances return their resource ids only in the
create response, so the tag cannot be part of the create call. The tagging call
that follows must never undo a launch whose resources already exist: it is
warn-only in every ``on_tag_failure`` mode, and its outcome is returned so the
caller can record it in the request result.

Instances of maintain and request EC2 Fleets and of Spot Fleets launch after the
create call returns, so no create-time step can see them, and the EBS volumes of
every instance ORB launches only exist once it runs. ``tag_launched_resources``
tags them from the command-side request sync, never from a status read.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from orb.providers.aws.resilience.call_executor import EVENTUAL_CONSISTENCY_ERRORS
from orb.providers.aws.resilience.retry_classifier import error_code

RESOURCE_ID_TAG_KEY = "orb:resource-id"

# CreateTags accepts a limited number of resources per call.
CREATE_TAGS_BATCH_SIZE = 500

# Ids just returned by a create call can be briefly unknown to CreateTags.
TAG_PROPAGATION_ERRORS = EVENTUAL_CONSISTENCY_ERRORS | {"InvalidSpotInstanceRequestID.NotFound"}

# A missing permission fails on the first attempt instead of using up the retries.
_PERMISSION_ERRORS = ["AccessDenied", "UnauthorizedOperation"]


def tag_after_launch(
    handler: Any, resource_ids: list[Optional[str]], resource_id: str
) -> Optional[dict[str, Any]]:
    """Tag ``resource_ids`` with ``orb:resource-id=<resource_id>``; never raise.

    ``handler`` is an AWS handler (it supplies the EC2 client, the retry helper,
    the logger and the ``on_tag_failure`` mode). Ids are de-duplicated, missing
    values are skipped, and the call is chunked. Each chunk is tried through the
    ``read_only`` retry policy, so a persistently unknown id costs one backoff
    sleep per chunk (0.5 s with the default two attempts); chunks after a failed
    one are still tried.

    Returns:
        None when everything was tagged, else ``{"resource_ids": [...untagged],
        "error": <first error code or type>}``.
    """
    ids = list(dict.fromkeys(i for i in resource_ids if i))
    if not ids:
        return None

    tags = [{"Key": RESOURCE_ID_TAG_KEY, "Value": str(resource_id)}]
    untagged: list[str] = []
    first_error = ""
    for start in range(0, len(ids), CREATE_TAGS_BATCH_SIZE):
        chunk = ids[start : start + CREATE_TAGS_BATCH_SIZE]
        try:
            handler._retry_with_backoff(
                lambda chunk=chunk: handler.aws_client.ec2_client.create_tags(
                    Resources=chunk, Tags=tags
                ),
                operation_type="read_only",
                operation_name="create_tags",
                retryable_errors=TAG_PROPAGATION_ERRORS,
                non_retryable_errors=_PERMISSION_ERRORS,
                preserve_client_error=True,
            )
        except Exception as e:
            untagged.extend(chunk)
            code = error_code(e) or type(e).__name__
            first_error = first_error or code
            log = (
                handler._logger.error
                if handler._get_tag_failure_mode() == "fail"
                else handler._logger.warning
            )
            log(
                "Failed to tag %d resource(s) with %s (%s); the launch is kept: %s",
                len(chunk),
                RESOURCE_ID_TAG_KEY,
                code,
                chunk,
            )
    return {"resource_ids": untagged, "error": first_error} if untagged else None


FLEET_PROVIDER_APIS = ("EC2Fleet", "SpotFleet")
_VOLUME_PROVIDER_APIS = (*FLEET_PROVIDER_APIS, "ASG", "RunInstances")
_TERMINAL_STATES = ("shutting-down", "terminated")
_DENIED_ERRORS = ("AccessDenied", "AccessDeniedException", "UnauthorizedOperation")
_MAX_DENIED = 1024

# (region, resource id) pairs whose tagging was refused for lack of permission. A
# read-only role would otherwise fail the same call on every sync, so the step
# is attempted once per process. Process-wide on purpose: handlers are rebuilt.
_denied: set[tuple[str, str]] = set()

# (region, resource id) -> instance ids that were all found tagged. While the
# instance set is unchanged the describe calls are skipped on later syncs.
_tagged: dict[tuple[str, str], frozenset[str]] = {}

# Resources whose lookup failed for a reason other than permission, already warned.
_lookup_warned: set[tuple[str, str]] = set()


def _remember(store: Any, key: tuple[str, str], value: Any = None) -> None:
    """Add to a process-wide store, clearing it first when it is full."""
    if len(store) >= _MAX_DENIED and key not in store:
        store.clear()
    if isinstance(store, dict):
        store[key] = value
    else:
        store.add(key)


def tag_launched_resources(
    handler: Any, provider_api: str, instance_details: list[dict[str, Any]]
) -> None:
    """Tag the instances of fleets and the EBS volumes of launched instances.

    ``instance_details`` are the instances as reported by the status call
    (``instance_id`` and ``resource_id`` per entry). Instances of EC2 Fleets and
    Spot Fleets that lack the tag get it after their volumes, so an instance that
    carries the tag has tagged volumes; a failed volume call leaves the instance
    untagged for the next sync. The other APIs tag their instances at launch, so
    only volumes still missing the tag are tagged. Terminated instances are
    skipped and tagged resources are not touched, so a second pass makes no
    ``create_tags`` call. Never raises.
    """
    if provider_api not in _VOLUME_PROVIDER_APIS:
        return
    by_resource: dict[str, list[str]] = {}
    for detail in instance_details:
        if detail.get("resource_id") and detail.get("instance_id"):
            by_resource.setdefault(detail["resource_id"], []).append(detail["instance_id"])
    region = handler.aws_client.region_name
    for resource_id, instance_ids in by_resource.items():
        key = (region, resource_id)
        if key in _denied:
            handler._logger.debug(
                "Skipping %s tagging for %s: not permitted", RESOURCE_ID_TAG_KEY, resource_id
            )
            continue
        if _tagged.get(key) == frozenset(instance_ids):
            continue
        try:
            failure, settled = _tag_untagged(
                handler, resource_id, instance_ids, provider_api in FLEET_PROVIDER_APIS
            )
        except Exception as e:
            code = error_code(e) or type(e).__name__
            if code in _DENIED_ERRORS:
                _remember(_denied, key)
            log = handler._logger.debug if key in _lookup_warned else handler._logger.warning
            _remember(_lookup_warned, key)
            log("Could not look up the resources of %s to tag them (%s): %s", resource_id, code, e)
            continue
        if failure is None and settled:
            _remember(_tagged, key, frozenset(instance_ids))
        elif failure and failure["error"] in _DENIED_ERRORS:
            _remember(_denied, key)


def _read_in_chunks(
    handler: Any, describe: Callable[[list[str]], dict[str, Any]], ids: list[str], name: str
) -> list[dict[str, Any]]:
    """Run a describe call over ``ids`` in chunks; returns the responses."""
    return [
        handler._retry_with_backoff(
            lambda chunk=ids[start : start + CREATE_TAGS_BATCH_SIZE]: describe(chunk),
            operation_type="read_only",
            operation_name=name,
            retryable_errors=EVENTUAL_CONSISTENCY_ERRORS,
            non_retryable_errors=_PERMISSION_ERRORS,
            preserve_client_error=True,
        )
        for start in range(0, len(ids), CREATE_TAGS_BATCH_SIZE)
    ]


def _lacks_tag(resource: dict[str, Any]) -> bool:
    return RESOURCE_ID_TAG_KEY not in {t["Key"] for t in resource.get("Tags", [])}


def _tag_untagged(
    handler: Any, resource_id: str, instance_ids: list[str], tag_instances: bool
) -> tuple[Optional[dict[str, Any]], bool]:
    """Tag what is missing; returns ``(failure, settled)``.

    ``settled`` is False while an instance is still pending: its block device
    mappings are not reported yet, so it is left alone and nothing is cached.
    """
    ec2 = handler.aws_client.ec2_client
    seen = [
        instance
        for response in _read_in_chunks(
            handler,
            lambda chunk: ec2.describe_instances(InstanceIds=chunk),
            instance_ids,
            "describe_instances",
        )
        for reservation in response.get("Reservations", [])
        for instance in reservation.get("Instances", [])
        if instance["State"]["Name"] not in _TERMINAL_STATES
    ]
    live = [i for i in seen if i["State"]["Name"] != "pending"]
    settled = len(live) == len(seen)
    # An instance with the tag has had its volumes tagged first, so only the
    # instances still lacking it can have untagged volumes.
    pending = [i for i in live if _lacks_tag(i)] if tag_instances else live
    volume_ids = [
        mapping["Ebs"]["VolumeId"]
        for instance in pending
        for mapping in instance.get("BlockDeviceMappings", [])
        if "VolumeId" in mapping.get("Ebs", {})
    ]
    if not tag_instances:
        volume_ids = [
            volume["VolumeId"]
            for response in _read_in_chunks(
                handler,
                lambda chunk: ec2.describe_volumes(VolumeIds=chunk),
                volume_ids,
                "describe_volumes",
            )
            for volume in response.get("Volumes", [])
            if _lacks_tag(volume)
        ]
    failure = tag_after_launch(handler, volume_ids, resource_id)
    if failure or not tag_instances:
        return failure, settled
    failure = tag_after_launch(handler, [i["InstanceId"] for i in pending], resource_id)
    return failure, settled
