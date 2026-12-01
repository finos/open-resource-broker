"""Decision rules that turn provider results into typed operation outcomes.

The orchestrators act on these decisions and the provider strategies' typed
``acquire`` / ``return_machines`` methods return them, so both read one rule set.

Return success maps to ``Accepted`` with the requested ids: termination is
confirmed later by status polling, never by the terminate call itself.

The decision reads only ``result.success``. An AWS direct-client terminate that
handled fewer instances than requested reports ``success`` True with
``data["success"]`` False, so those machines count as terminating (#1033).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, cast

from orb.domain.base.exceptions import OperationNotSupportedError, ProviderNotReadyError, QuotaError
from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.provider_fulfilment import ProviderFulfilment


def create_outcome(
    request_id: str,
    resource_ids: list[str],
    metadata: dict[str, Any] | None,
    data_provider_data: Any,
    routing_info: dict[str, Any] | None,
) -> Completed | Accepted:
    """Decide the outcome of a successful create result.

    ``metadata`` is ``result.metadata`` and ``data_provider_data`` is the raw
    ``result.data.get("provider_data")``. Handler provider_data is flat-merged into
    metadata; the data sub-key is only a fallback for handlers that have not
    migrated, so metadata wins. Routing info wins over both.
    """
    metadata_dict: dict[str, Any] = dict(metadata or {})
    legacy_pd = data_provider_data or {}
    if isinstance(legacy_pd, dict):
        for k, v in legacy_pd.items():
            metadata_dict.setdefault(k, v)

    # Defaults to False so handlers that do not set the key behave as complete.
    requires_async_polling = bool(metadata_dict.get("requires_async_polling", False))
    has_capacity_error = bool(metadata_dict.get("capacity_constrained", False))

    merged: dict[str, Any] = dict(metadata_dict)
    if routing_info:
        merged.update(routing_info)
    merged["capacity_constrained"] = has_capacity_error

    if not requires_async_polling:
        return Completed(resource_ids=resource_ids, metadata=merged)
    return Accepted(request_id=request_id, pending_resource_ids=resource_ids, metadata=merged)


def create_failure(error_message: str | None, metadata: dict[str, Any] | None = None) -> Failed:
    """Decide the outcome of a create result that reports failure."""
    return Failed(
        error=error_message or "Provider returned failure",
        recoverable=False,
        metadata=dict(metadata or {}),
    )


def create_exception_failure(
    exc: BaseException,
    timeout_seconds: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> Failed:
    """Decide the outcome of a create call that raised.

    Timeouts and a provider that is not ready are recoverable; an unsupported
    operation, a quota error and any other exception are not. ``timeout_seconds``
    only adds the elapsed limit to the timeout text; callers without a dispatch
    timeout omit it. The caller must handle exceptions that are not failures of the
    create itself (such as an open circuit breaker) before calling this.
    """
    recoverable = False
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        suffix = "" if timeout_seconds is None else f" after {timeout_seconds:.0f}s"
        error = f"Dispatch timed out{suffix}"
        recoverable = True
    elif isinstance(exc, ProviderNotReadyError):
        error = f"Provider not ready: {exc.message}"
        recoverable = True
    elif isinstance(exc, OperationNotSupportedError):
        error = f"Operation not supported: {exc.message}"
    elif isinstance(exc, QuotaError):
        error = f"Quota exceeded: {exc}"
    else:
        error = f"Provisioning failed: {exc}"
    return Failed(error=error, recoverable=recoverable, metadata=dict(metadata or {}))


def reconcile_ids(
    requested: list[str], reported_ok: list[str] | None, reported_failed: list[str] | None
) -> tuple[list[str], list[str]]:
    """Reconcile provider-reported instance IDs with the requested set.

    Matching is exact string equality: ``machine_id.value`` is the contract and
    providers must echo it verbatim. A provider that normalises IDs gets its
    machines treated as failed, which is the safe direction.

    Returns ``(succeeded, failed)`` where both are subsets of ``requested``,
    de-duplicated, in requested order, and disjoint. An ID reported in both
    lists is failed. Requested IDs that are reported in neither list are failed.
    When only a failed list is reported, the remaining requested IDs are
    inferred to have succeeded, provided the list names at least one requested ID.
    """
    requested_set = set(requested)
    failed_reported = {iid for iid in (reported_failed or []) if iid in requested_set}

    if reported_ok is not None:
        ok_reported = {iid for iid in reported_ok if iid in requested_set}
    elif failed_reported:
        ok_reported = requested_set - failed_reported
    else:
        ok_reported = set()

    unique_requested = list(dict.fromkeys(requested))
    succeeded = [
        iid for iid in unique_requested if iid in ok_reported and iid not in failed_reported
    ]
    succeeded_set = set(succeeded)
    failed = [iid for iid in unique_requested if iid not in succeeded_set]
    return succeeded, failed


@dataclass(frozen=True)
class TerminationDecision:
    """Which requested machines the provider terminated and which it did not.

    Attributes:
        success: The provider reported the whole operation succeeded.
        partial: Some requested machines succeeded and some failed.
        successful_ids: Machines now terminating.
        failed_ids: Machines left as they were.
        foreign_ids: Ids the provider reported that were not requested; ignored.
        assumed_all_failed: The result said failure but named no failed machine,
            so every requested machine is treated as failed.
    """

    success: bool
    partial: bool
    successful_ids: list[str]
    failed_ids: list[str]
    foreign_ids: list[str] = field(default_factory=list)
    assumed_all_failed: bool = False


def _reported_ids(raw: Any) -> list[str] | None:
    return [str(iid) for iid in raw] if isinstance(raw, (list, tuple)) else None


def decide_termination(
    requested: list[str],
    success: bool,
    error_message: str | None,
    metadata: dict[str, Any] | None,
) -> TerminationDecision:
    """Decide which requested machines a terminate result covers.

    ``success`` is ``result.success`` and the only success signal read. On success
    every requested id is terminating, duplicates and order kept. On failure the ids
    the provider reports in ``metadata["provider_data"]`` are reconciled with the
    request. A failure that reports no failed machine is trusted: all requested ids
    are failed. ``error_message`` is not part of the decision.
    """
    if success:
        return TerminationDecision(
            success=True, partial=False, successful_ids=list(requested), failed_ids=[]
        )

    provider_data: dict[str, Any] = {}
    if isinstance(metadata, dict):
        raw_provider_data = metadata.get("provider_data")
        if isinstance(raw_provider_data, dict):
            provider_data = raw_provider_data

    reported_ok = _reported_ids(provider_data.get("successful_instance_ids"))
    reported_failed = _reported_ids(provider_data.get("failed_instance_ids"))
    successful_ids, failed_ids = reconcile_ids(requested, reported_ok, reported_failed)

    reported: list[str] = [*(reported_ok or []), *(reported_failed or [])]
    foreign = [iid for iid in dict.fromkeys(reported) if iid not in set(requested)]

    if successful_ids and failed_ids:
        return TerminationDecision(
            success=False,
            partial=True,
            successful_ids=successful_ids,
            failed_ids=failed_ids,
            foreign_ids=foreign,
        )

    assumed = not failed_ids
    if assumed:
        # The result says failure yet reports every machine as done. Trust the
        # failure: a machine is never marked terminating on a failed result.
        failed_ids = list(dict.fromkeys(requested))
    return TerminationDecision(
        success=False,
        partial=False,
        successful_ids=[],
        failed_ids=failed_ids,
        foreign_ids=foreign,
        assumed_all_failed=assumed,
    )


def decide_termination_exception(requested: list[str]) -> TerminationDecision:
    """Decide a terminate call that raised: nothing was terminated, every id failed."""
    return TerminationDecision(
        success=False, partial=False, successful_ids=[], failed_ids=list(requested)
    )


def termination_outcome(
    decision: TerminationDecision,
    request_id: str,
    error_message: str | None,
    metadata: dict[str, Any] | None,
) -> Accepted | Failed:
    """Express a termination decision as a typed outcome."""
    if decision.success:
        return Accepted(
            request_id=request_id,
            pending_resource_ids=decision.successful_ids,
            metadata=metadata or {},
        )
    return Failed(
        error=error_message or "Termination failed",
        recoverable=False,
        metadata={
            "successful_instance_ids": decision.successful_ids,
            "failed_instance_ids": decision.failed_ids,
            "partial": decision.partial,
        },
    )


CANCEL_FAILED_FALLBACK = "Cancel failed"
STATUS_FAILED_FALLBACK = "Provider reported the request as failed"


def cancel_outcome(
    resource_id: str,
    request_id: str,
    status: Any,
    message: Any,
    metadata: dict[str, Any] | None,
) -> Accepted | Failed:
    """Decide the outcome of cancelling one provider resource.

    Only ``status == "success"`` is accepted; every other value (an error, a missing
    status, an unknown string) fails the cancel, so a cancel is never reported as done
    on a status the provider did not state.
    """
    if status == "success":
        return Accepted(
            request_id=request_id,
            pending_resource_ids=[resource_id],
            metadata=dict(metadata or {}),
        )
    return Failed(
        error=message if isinstance(message, str) and message else CANCEL_FAILED_FALLBACK,
        recoverable=False,
        metadata=dict(metadata or {}),
    )


def release_outcome(machine_ids: list[str], request_id: str) -> Accepted | Completed:
    """Decide the outcome of a release call that returned without raising.

    A release that fails raises, so a return means every id is terminating. An empty
    id list has nothing pending and is complete.
    """
    if not machine_ids:
        return Completed(resource_ids=[])
    decision = decide_termination(machine_ids, True, None, None)
    # A success decision always gives Accepted.
    return cast(Accepted, termination_outcome(decision, request_id, None, None))


def status_outcome(
    request_id: str,
    resource_ids: list[str],
    fulfilment: ProviderFulfilment,
    metadata: dict[str, Any] | None,
) -> Completed | Accepted | Failed:
    """Express a provider fulfilment verdict as a coarse typed outcome.

    ``fulfilled`` is Completed; ``in_progress`` and ``partial`` are both Accepted;
    ``failed`` is Failed. The class is a coarse view: consumers must read the
    fulfilment state and its ``final`` flag from the metadata and never poll on
    Accepted alone.
    """
    meta = dict(metadata or {})
    state = fulfilment.state
    if state == "fulfilled":
        return Completed(resource_ids=list(resource_ids), metadata=meta)
    if state == "failed":
        return Failed(
            error=fulfilment.message or STATUS_FAILED_FALLBACK, recoverable=False, metadata=meta
        )
    return Accepted(request_id=request_id, pending_resource_ids=list(resource_ids), metadata=meta)
