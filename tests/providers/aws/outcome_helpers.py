"""Build the typed outcome an AWS handler returns from the raw value it used to return."""

from types import SimpleNamespace
from typing import Any

from orb.domain.base.operation_outcome import OperationOutcome
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import (
    acquire_outcome,
    cancel_outcome_from_dict,
    status_outcome_for,
)


def outcome_for_test(raw: Any, resource_ids: list[str] | None = None) -> OperationOutcome:
    """Wrap a handler's raw value in the outcome the public handler method returns.

    A ``CheckHostsStatusResult`` (or any object with a ``fulfilment``) becomes a status outcome, a dict with a ``status``
    key a cancel outcome, any other dict an acquire outcome.
    """
    if isinstance(raw, CheckHostsStatusResult) or hasattr(raw, "fulfilment"):
        request = SimpleNamespace(request_id="req-test", resource_ids=resource_ids or [])
        return status_outcome_for(request, raw)  # type: ignore[arg-type]
    if isinstance(raw, dict) and "status" in raw:
        return cancel_outcome_from_dict("res-test", "req-test", raw)
    return acquire_outcome("req-test", raw)
