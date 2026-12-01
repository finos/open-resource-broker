"""Build typed operation outcomes from the raw values AWS handlers produce.

Every builder delegates the decision to ``orb.domain.base.operation_outcome_rules``;
nothing here constructs ``Completed``, ``Accepted`` or ``Failed`` itself.

Acquire, cancel and status outcomes carry the handler's original value, unchanged
and uncopied, under ``HANDLER_RESULT_KEY`` so callers read back exactly what the
handler produced. Release outcomes wrap a ``None`` return and carry no key.
"""

from typing import Any

from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.operation_outcome_rules import (
    cancel_outcome,
    create_failure,
    create_outcome,
    status_outcome,
)
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult, ProviderFulfilment
from orb.domain.request.aggregate import Request

HANDLER_RESULT_KEY = "orb_handler_result"

_OUTCOME_TYPES = (Accepted, Completed, Failed)


def acquire_outcome(request_id: str, raw: dict[str, Any]) -> Completed | Accepted | Failed:
    """Outcome of an ``acquire_hosts`` result dict."""
    metadata = {HANDLER_RESULT_KEY: raw}
    if not raw.get("success", True):
        return create_failure(raw.get("error_message"), metadata)
    return create_outcome(
        request_id,
        raw.get("resource_ids", []),
        metadata,
        raw.get("provider_data"),
        None,
    )


def cancel_outcome_from_dict(resource_id: str, request_id: str, raw: Any) -> Accepted | Failed:
    """Outcome of a ``cancel_resource`` result; a non-dict result fails the cancel."""
    status = raw.get("status") if isinstance(raw, dict) else None
    message = raw.get("message") if isinstance(raw, dict) else None
    return cancel_outcome(resource_id, request_id, status, message, {HANDLER_RESULT_KEY: raw})


def status_outcome_for(
    request: Request, result: CheckHostsStatusResult
) -> Completed | Accepted | Failed:
    """Outcome of a ``check_hosts_status`` result for the request's resources."""
    return status_outcome(
        str(request.request_id),
        list(request.resource_ids or []),
        result.fulfilment,
        {HANDLER_RESULT_KEY: result},
    )


def handler_result_of(outcome: Any) -> Any:
    """Return the handler's original value from an acquire, cancel or status outcome.

    Raises:
        TypeError: ``outcome`` is not an outcome, or carries no handler result
            (release outcomes carry none). Never a silent wrong value.
    """
    if not isinstance(outcome, _OUTCOME_TYPES):
        raise TypeError(f"expected an operation outcome, got {type(outcome).__name__}")
    if HANDLER_RESULT_KEY not in outcome.metadata:
        raise TypeError(f"{type(outcome).__name__} outcome carries no handler result")
    return outcome.metadata[HANDLER_RESULT_KEY]


def status_payload(outcome: Any) -> tuple[list[dict], ProviderFulfilment]:
    """Return the instance details and fulfilment verdict a status outcome carries."""
    result: CheckHostsStatusResult = handler_result_of(outcome)
    return result.instances, result.fulfilment
