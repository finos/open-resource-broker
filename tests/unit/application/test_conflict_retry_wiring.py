"""Each write that is retried on a version conflict re-reads and lands exactly once.

The first save is rejected as stale after another writer changed the row. The
write must read the row again, apply its change on top of the fresh copy and
save once more, and no event may be published twice.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.application.commands.machine_handlers import (
    CleanupMachineResourcesHandler,
    UpdateMachineProviderDataHandler,
    UpdateMachineStatusHandler,
)
from orb.application.machine.commands import (
    CleanupMachineResourcesCommand,
    UpdateMachineProviderDataCommand,
    UpdateMachineStatusCommand,
)
from orb.application.services.provisioning_startup_recovery import StartupRecovery
from orb.application.services.return_machine_writes import (
    clear_return_request_ids,
    mark_machines_shutting_down,
    persist_return_request,
)
from orb.domain.base.exceptions import ConcurrencyError
from orb.domain.base.operations import OperationResult
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.aggregate import Request
from orb.domain.request.request_types import RequestStatus
from orb.domain.request.value_objects import RequestType

pytestmark = pytest.mark.unit


def _machine(machine_id: str = "i-1", **fields: Any) -> Machine:
    return Machine(
        machine_id=machine_id,
        template_id="tpl",
        provider_type="aws",
        provider_name="aws",
        provider_api="RunInstances",
        instance_type="t3.small",
        image_id="ami-1",
        status=fields.pop("status", MachineStatus.RUNNING),
        **fields,
    )


def _request(**fields: Any) -> Request:
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="tpl",
        machine_count=1,
        provider_type="aws",
        provider_name="aws",
    )
    return request.model_copy(update=fields)


class _Rows:
    """A store whose first ``conflicts`` saves lose to a concurrent writer.

    The concurrent writer's change (``concurrent``) lands on the stored row before
    the rejection, so a retry that does not re-read would drop it.
    """

    def __init__(
        self,
        rows: list[Any],
        *,
        key: str,
        conflicts: int = 0,
        concurrent: Optional[dict[str, Any]] = None,
    ) -> None:
        self.rows = {str(getattr(r, key)): r for r in rows}
        self.key = key
        self.conflicts = conflicts
        self.concurrent = concurrent or {}
        self.reads = 0
        self.saved: list[Any] = []

    def get(self, row_id: Any) -> Any:
        self.reads += 1
        return self.rows.get(str(row_id))

    find_by_id = get_by_id = get

    def save(self, row: Any) -> list[Any]:
        if self.conflicts:
            self.conflicts -= 1
            current = self.rows[str(getattr(row, self.key))]
            self.rows[str(getattr(row, self.key))] = current.model_copy(update=self.concurrent)
            raise ConcurrencyError("stale")
        self.rows[str(getattr(row, self.key))] = row
        self.saved.append(row)
        return [f"event-{len(self.saved)}"]

    def find_by_status(self, status: RequestStatus) -> list[Any]:
        return [r for r in self.rows.values() if r.status == status]


def _factory(machines: _Rows, requests: Optional[_Rows] = None) -> MagicMock:
    uow = MagicMock()
    uow.machines = machines
    uow.requests = requests if requests is not None else MagicMock()

    @contextmanager
    def create():
        yield uow

    factory = MagicMock()
    factory.create_unit_of_work.side_effect = create
    return factory


def _ports() -> dict[str, Any]:
    return {"event_publisher": MagicMock(), "logger": MagicMock(), "error_handler": MagicMock()}


class TestMachineHandlers:
    @pytest.mark.asyncio
    async def test_status_update_retries_on_fresh_state_and_publishes_once(self):
        machines = _Rows(
            [_machine()], key="machine_id", conflicts=1, concurrent={"image_id": "ami-2"}
        )
        ports = _ports()
        handler = UpdateMachineStatusHandler(machine_repository=machines, **ports)

        await handler.execute_command(
            UpdateMachineStatusCommand(machine_id="i-1", status=MachineStatus.STOPPING.value)
        )

        assert machines.reads == 2
        assert len(machines.saved) == 1
        assert machines.saved[0].status == MachineStatus.STOPPING
        assert machines.saved[0].image_id == "ami-2"  # the concurrent change is kept
        ports["event_publisher"].publish.assert_called_once_with("event-1")

    @pytest.mark.asyncio
    async def test_provider_data_update_retries_on_fresh_state(self):
        machines = _Rows(
            [_machine(provider_data={"a": 1})],
            key="machine_id",
            conflicts=1,
            concurrent={"provider_data": {"a": 1, "other": 2}},
        )
        handler = UpdateMachineProviderDataHandler(machine_repository=machines, **_ports())

        await handler.execute_command(
            UpdateMachineProviderDataCommand(machine_id="i-1", updates={"b": 3})
        )

        assert machines.reads == 2
        assert len(machines.saved) == 1
        assert machines.saved[0].provider_data == {"a": 1, "other": 2, "b": 3}

    @pytest.mark.asyncio
    async def test_cleanup_retries_the_write_without_repeating_the_provider_call(self):
        machines = _Rows(
            [_machine()], key="machine_id", conflicts=1, concurrent={"image_id": "ami-2"}
        )
        registry = MagicMock()
        registry.execute_operation = AsyncMock(
            return_value=OperationResult(success=True, data={}, error_message=None)
        )
        handler = CleanupMachineResourcesHandler(
            machine_repository=machines, provider_registry_service=registry, **_ports()
        )

        await handler.execute_command(
            CleanupMachineResourcesCommand(machine_ids=["i-1"], force_cleanup=False)
        )

        registry.execute_operation.assert_awaited_once()
        assert len(machines.saved) == 1
        assert machines.saved[0].status == MachineStatus.TERMINATED
        assert machines.saved[0].image_id == "ami-2"


class TestReturnMachineWrites:
    def test_mark_shutting_down_retries_on_fresh_state(self):
        machines = _Rows(
            [_machine()], key="machine_id", conflicts=1, concurrent={"image_id": "ami-2"}
        )

        mark_machines_shutting_down(_factory(machines), ["i-1"])

        assert machines.reads == 2
        assert len(machines.saved) == 1
        assert machines.saved[0].status == MachineStatus.SHUTTING_DOWN
        assert machines.saved[0].image_id == "ami-2"

    def test_clear_return_request_ids_retries_on_fresh_state(self):
        machines = _Rows(
            [_machine(return_request_id="ret-1")],
            key="machine_id",
            conflicts=1,
            concurrent={"image_id": "ami-2"},
        )

        clear_return_request_ids(_factory(machines), ["i-1"], "ret-1")

        assert machines.reads == 2
        assert len(machines.saved) == 1
        assert machines.saved[0].return_request_id is None
        assert machines.saved[0].image_id == "ami-2"

    def test_claim_retries_on_fresh_state(self):
        machines = _Rows(
            [_machine()], key="machine_id", conflicts=1, concurrent={"image_id": "ami-2"}
        )
        requests = _Rows([], key="request_id")
        new_request = _request()

        persist_return_request(
            _factory(machines, requests), MagicMock(), ["i-1"], new_request, False
        )

        assert len(machines.saved) == 1
        assert machines.saved[0].return_request_id == str(new_request.request_id)
        assert machines.saved[0].image_id == "ami-2"
        assert requests.saved == [new_request]  # the new request is saved once, not retried

    def test_cancel_of_a_stuck_return_request_is_retried_not_swallowed(self):
        stuck = _request(status=RequestStatus.IN_PROGRESS)
        machines = _Rows([_machine(return_request_id=str(stuck.request_id))], key="machine_id")
        requests = _Rows([stuck], key="request_id", conflicts=1, concurrent={"status_message": "x"})
        logger = MagicMock()
        new_request = _request()

        persist_return_request(_factory(machines, requests), logger, ["i-1"], new_request, True)

        cancelled = requests.rows[str(stuck.request_id)]
        assert cancelled.status == RequestStatus.CANCELLED
        assert [r.status for r in requests.saved] == [RequestStatus.CANCELLED, new_request.status]
        logger.warning.assert_not_called()
        assert machines.rows["i-1"].return_request_id == str(new_request.request_id)


class TestStartupRecovery:
    def test_a_conflicting_request_is_skipped_and_the_sweep_continues(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        old = now - timedelta(days=2)
        first = _request(status=RequestStatus.ACQUIRING, created_at=old, deadline_at=None)
        second = _request(status=RequestStatus.ACQUIRING, created_at=old, deadline_at=None)
        requests = _Rows([first, second], key="request_id", conflicts=1)
        state_machine = MagicMock()
        state_machine.now.return_value = now
        state_machine.apply.side_effect = lambda request, event, now: request
        recovery = StartupRecovery()
        recovery._uow_factory = _factory(MagicMock(), requests)
        recovery._state_machine = state_machine
        recovery._event_publisher = None
        recovery._logger = MagicMock()

        assert recovery.recover_stuck_acquiring_requests() == 1

        assert len(requests.saved) == 1
        assert requests.saved[0].status == RequestStatus.FAILED
        recovery._logger.warning.assert_not_called()
