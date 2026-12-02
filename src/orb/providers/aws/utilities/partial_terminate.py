"""Compare the instances AWS accepted for termination with the instances requested.

A terminate call that raises nothing is not proof that every requested instance
was stopped: EC2 can echo back fewer ids than it was given. The helpers here turn
that mismatch into a ``PartialTerminateError`` that names both sides, so callers
mark only accepted instances as terminating.
"""

from typing import Any, Callable, Iterable, Optional

from orb.domain.base.ports import LoggingPort
from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError
from orb.providers.base.strategy import ProviderResult

PARTIAL_ERROR_CODE = "TERMINATE_INSTANCES_PARTIAL"


class PartialTerminateError(Exception):
    """Some requested instances were not accepted for termination.

    Deliberately not an ``AWSInfrastructureError``: handlers re-raise that type
    at once and would skip the groups that still have to be released.
    """

    def __init__(
        self,
        successful_ids: Iterable[str],
        failed_ids: Iterable[str],
        reasons: Optional[dict[str, str]] = None,
    ) -> None:
        self.successful_ids = list(dict.fromkeys(successful_ids))
        self.failed_ids = list(dict.fromkeys(failed_ids))
        self.reasons = reasons or {}
        detail = "; ".join(sorted({r for r in self.reasons.values() if r}))
        super().__init__(
            f"{len(self.successful_ids)} of "
            f"{len(self.successful_ids) + len(self.failed_ids)} requested instances accepted "
            f"for termination; not terminated: {', '.join(self.failed_ids)}"
            + (f" ({detail})" if detail else "")
        )


def partial_error_result(method: str, successful: list[str], failed: list[str]) -> ProviderResult:
    """Build the error result that names which instances EC2 did and did not stop."""
    return ProviderResult.error_result(
        f"EC2 terminated {len(successful)} of {len(successful) + len(failed)} requested "
        f"instances; not terminated: {', '.join(failed)}",
        PARTIAL_ERROR_CODE,
        {
            "method": method,
            "provider_data": {
                "successful_instance_ids": successful,
                "failed_instance_ids": failed,
            },
        },
    )


def _item_id(item: Any) -> Optional[str]:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return item.get("InstanceId") or item.get("instance_id")
    return None


def unaccepted_ids(
    requested: list[str], result: Any, logger: Optional[LoggingPort] = None
) -> list[str]:
    """Return the requested ids (de-duplicated, order kept) the result does not accept.

    Accepted ids are those echoed in ``TerminatingInstances`` (client shape) or
    ``terminated_instances`` (request adapter shape), plus ``already_terminated``.
    A result of neither shape is treated as accepted, with a warning: both real
    producers always carry one of the keys, so this only happens with a stand-in.
    """
    keys = [
        k
        for k in ("TerminatingInstances", "terminated_instances")
        if isinstance(result, dict) and k in result
    ]
    if not keys:
        if logger:
            logger.warning("terminate result shape not recognised; acceptance not verified")
        return []
    accepted: set[Optional[str]] = {_item_id(i) for k in keys for i in result[k] or []}
    accepted |= {_item_id(i) for i in result.get("already_terminated") or []}
    return [i for i in dict.fromkeys(requested) if i not in accepted]


def raise_if_unaccepted(
    requested: list[str], result: Any, logger: Optional[LoggingPort] = None
) -> None:
    """Raise ``PartialTerminateError`` when *result* does not accept every requested id."""
    failed = unaccepted_ids(requested, result, logger)
    if failed:
        raise PartialTerminateError(
            [i for i in dict.fromkeys(requested) if i not in failed], failed
        )


class GroupOutcomes:
    """Collects the outcome of releasing several groups of instances.

    Every group runs even when an earlier one failed. A group that raises
    anything other than ``PartialTerminateError`` has all its ids reported as not
    terminated, so no running instance is ever reported as terminating.
    """

    def __init__(self) -> None:
        self.accepted: list[str] = []
        self.failed: list[str] = []
        self.reasons: dict[str, str] = {}
        self._errors: list[Exception] = []

    def run(self, ids: list[str], release: Callable[[], Any]) -> None:
        try:
            release()
        except PartialTerminateError as partial:
            self.accepted.extend(partial.successful_ids)
            self.failed.extend(partial.failed_ids)
            self.reasons.update(partial.reasons)
            self._errors.append(partial)
        except Exception as exc:
            self.failed.extend(ids)
            self.reasons.update({i: str(exc) for i in ids})
            self._errors.append(exc)
        else:
            self.accepted.extend(ids)

    def release_groups(
        self,
        groups: dict[Any, dict[str, Any]],
        release_group: Callable[[Any, dict[str, Any]], Any],
        release_ungrouped: Callable[[list[str]], Any],
    ) -> None:
        """Run every group; the ``None`` key holds instances that belong to no fleet or ASG."""
        for key, data in groups.items():
            ids = data["instance_ids"]
            if key is not None:
                self.run(ids, lambda k=key, d=data: release_group(k, d))
            elif ids:
                self.run(ids, lambda i=ids: release_ungrouped(i))

    def finish(self, requested: list[str]) -> None:
        """Return when every group succeeded, otherwise raise the combined failure."""
        seen = set(self.accepted) | set(self.failed)
        for missing in (i for i in dict.fromkeys(requested) if i not in seen):
            self.failed.append(missing)
            self.reasons[missing] = "not matched to any release group"
        if not self.failed:
            return
        if (
            self.accepted
            or not self._errors
            or any(isinstance(e, PartialTerminateError) for e in self._errors)
        ):
            raise PartialTerminateError(self.accepted, self.failed, self.reasons)
        if len(self._errors) == 1:
            raise self._errors[0]
        raise AWSInfrastructureError(
            f"Failed to release {len(self._errors)} group(s): {[str(e) for e in self._errors]}"
        )
