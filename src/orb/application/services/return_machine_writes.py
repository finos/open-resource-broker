"""Machine and request writes the return flow makes inside one unit of work.

Each per-machine write re-reads the machine and re-applies its change when the
store rejects the write as stale.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from orb.application.services.provisioning_writes import retry_on_concurrency
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.exceptions import ConcurrencyError
from orb.domain.base.ports import LoggingPort
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.request_identifiers import RequestId
from orb.domain.request.request_types import RequestStatus


def _each(machine_ids: Iterable[str], write: Callable[[str], None]) -> None:
    for machine_id in machine_ids:
        retry_on_concurrency(lambda machine_id=machine_id: write(machine_id))


def persist_return_request(
    uow_factory: UnitOfWorkFactory,
    logger: LoggingPort,
    machine_ids: list[str],
    request: Any,
    force_return: bool,
) -> list[Any]:
    """Cancel stale return requests, claim the machines and save the new return request.

    Returns the events the save released; the caller publishes them after commit.
    """
    with uow_factory.create_unit_of_work() as uow:

        def release_stuck_return(machine_id: str) -> None:
            """Cancel the stuck return request holding the machine and release it."""
            machine = uow.machines.get_by_id(machine_id)
            if not machine:
                return

            # Cancel any stuck return request if force_return is set
            if machine.return_request_id and force_return:
                stuck_request = uow.requests.get_by_id(RequestId(value=machine.return_request_id))
                if stuck_request:
                    try:
                        uow.requests.save(stuck_request.cancel("Superseded by new return request"))
                        logger.info(
                            "Cancelled stuck return request %s for machine %s",
                            machine.return_request_id,
                            machine_id,
                        )
                    except ConcurrencyError:
                        raise  # let retry_on_concurrency re-read and re-apply
                    except Exception as e:
                        logger.warning(
                            "Could not cancel stuck return request %s: %s",
                            machine.return_request_id,
                            e,
                        )
                # Clear return_request_id so the new request can claim the machine
                uow.machines.save(machine.model_copy(update={"return_request_id": None}))

        def claim_machine(machine_id: str) -> None:
            """Point the machine at the new return request."""
            machine = uow.machines.get_by_id(machine_id)
            if machine:
                uow.machines.save(
                    machine.model_copy(update={"return_request_id": str(request.request_id)})
                )

        _each(machine_ids, release_stuck_return)

        # The id is new, so a retry would collide with its own first write: this save
        # is not retried.
        events = uow.requests.save(request)

        # Update machine records with the new return_request_id
        _each(machine_ids, claim_machine)
    return list(events or [])


def mark_machines_shutting_down(
    uow_factory: UnitOfWorkFactory, machine_ids: list[str]
) -> list[Any]:
    """Mark machines that are not yet terminal as shutting down.

    Returns the events the saves released; the caller publishes them after commit.
    """
    events: list[Any] = []
    with uow_factory.create_unit_of_work() as uow:

        def mark(machine_id: str) -> None:
            """Mark one machine as shutting down."""
            machine = uow.machines.get_by_id(machine_id)
            if machine and not machine.status.is_terminal:
                events.extend(
                    uow.machines.save(
                        machine.update_status(
                            MachineStatus.SHUTTING_DOWN, "Termination in progress"
                        )
                    )
                    or []
                )

        _each(machine_ids, mark)
    return events


def clear_return_request_ids(
    uow_factory: UnitOfWorkFactory, machine_ids: list[str], request_id: str | None = None
) -> None:
    """Clear return_request_id on machines still held by ``request_id`` (or any when None)."""
    with uow_factory.create_unit_of_work() as uow:

        def clear(machine_id: str) -> None:
            """Clear the return request id on one machine."""
            machine = uow.machines.get_by_id(machine_id)
            if machine and (
                request_id is None
                or getattr(machine, "return_request_id", None) in (None, request_id)
            ):
                uow.machines.save(machine.model_copy(update={"return_request_id": None}))

        _each(machine_ids, clear)


def force_request_failed(uow_factory: UnitOfWorkFactory, request_id: Any) -> list[Any]:
    """Save the request as failed whatever state it is in; return the events to publish."""
    with uow_factory.create_unit_of_work() as uow:

        def force_failed() -> list[Any]:
            """Re-read the request and save it as failed."""
            stuck_request = uow.requests.get_by_id(request_id)
            if not stuck_request:
                return []
            return list(
                uow.requests.save(
                    stuck_request.update_status(
                        RequestStatus.FAILED,
                        "System error: failed to update status after double failure",
                        force=True,
                    )
                )
                or []
            )

        return retry_on_concurrency(force_failed)
