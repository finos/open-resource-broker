"""Real request and machine lifecycles leave their history in the event log.

Real JSON storage, the real bus and publisher and the real recorder; nothing in
the event path is mocked. The publisher delivers on the loop, so every test
drains it before reading rows.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.api.dependencies import get_event_log_repository, get_request_status_orchestrator
from orb.application.commands.machine_handlers import UpdateMachineStatusHandler
from orb.application.events.bus.event_bus import EventBus
from orb.application.events.handlers.event_log_recorder import (
    RECORDED_EVENT_TYPES,
    EventLogRecorder,
)
from orb.application.machine.commands import UpdateMachineStatusCommand
from orb.application.services.machine_sync_service import MachineSyncService
from orb.application.services.orchestration.dtos import GetRequestStatusOutput
from orb.application.services.return_machine_writes import (
    force_request_failed,
    mark_machines_shutting_down,
)
from orb.domain.base.value_objects import InstanceType
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.machine_identifiers import MachineId
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestType
from orb.infrastructure.events.publisher import ConfigurableEventPublisher
from orb.infrastructure.storage.json.strategy import JSONStorageStrategy
from orb.infrastructure.storage.repositories.event_log_repository import StorageEventLogRepository
from orb.infrastructure.storage.repositories.machine_repository import StorageMachineRepository
from orb.infrastructure.storage.repositories.request_repository import StorageRequestRepository


class _Uow:
    def __init__(self, requests, machines) -> None:
        self.requests = requests
        self.machines = machines

    def __enter__(self) -> "_Uow":
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


class _Stack:
    """Storage, bus, publisher and recorder wired the way the application wires them."""

    def __init__(self, tmp_path: Path) -> None:
        self.requests = StorageRequestRepository(
            JSONStorageStrategy(str(tmp_path / "requests.json"), entity_type="requests")
        )
        self.machines = StorageMachineRepository(
            JSONStorageStrategy(str(tmp_path / "machines.json"), entity_type="machines")
        )
        self.log = StorageEventLogRepository(
            JSONStorageStrategy(
                str(tmp_path / "event_logs.json"), entity_type="event_logs", backup_enabled=False
            )
        )
        self.bus = EventBus(logger=MagicMock())
        recorder = EventLogRecorder(self.log)
        for event_type in RECORDED_EVENT_TYPES:
            self.bus.register_handler(event_type, recorder)
        self.publisher = ConfigurableEventPublisher(mode="logging", event_bus=self.bus)
        uow = _Uow(self.requests, self.machines)
        self.uow_factory = MagicMock(create_unit_of_work=lambda: uow)
        self.sync = MachineSyncService(
            command_bus=MagicMock(),
            uow_factory=self.uow_factory,
            config_port=MagicMock(),
            logger=MagicMock(),
            event_publisher=self.publisher,
        )

    def save_request(self, request: Request) -> Request:
        for event in self.requests.save(request):
            self.publisher.publish(event)
        return request

    def machine_rows(self, machine_id: str = "i-1"):
        return [
            (e.old_status, e.new_status, e.reason) for e in self.log.list_for("machine", machine_id)
        ]


@pytest.fixture
def stack(tmp_path: Path) -> _Stack:
    return _Stack(tmp_path)


def _machine(status: MachineStatus, reason: str | None = None) -> Machine:
    return Machine(
        machine_id=MachineId(value="i-1"),
        template_id="tmpl",
        request_id="req-1",
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
        instance_type=InstanceType(value="t3.micro"),
        image_id="ami-1",
        status=status,
        status_reason=reason,
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_request_lifecycle_is_logged_and_served_by_the_timeline(stack: _Stack) -> None:
    request = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 2, "aws")
    request = stack.save_request(request)
    request = stack.save_request(request.start_processing())
    request = stack.save_request(request.complete("all machines running"))
    await stack.publisher.drain()

    entries = stack.log.list_for("request", str(request.request_id))

    assert entries[0].event_type == "RequestCreatedEvent"
    assert {e.event_type for e in entries} == {
        "RequestCreatedEvent",
        "RequestStatusChangedEvent",
        "RequestCompletedEvent",
    }

    from fastapi.testclient import TestClient

    from tests.unit.api.test_observability_router import _make_app

    app = _make_app()
    app.dependency_overrides[get_event_log_repository] = lambda: stack.log
    app.dependency_overrides[get_request_status_orchestrator] = lambda: AsyncMock(
        execute=AsyncMock(
            return_value=GetRequestStatusOutput(
                requests=[{"request_id": str(request.request_id), "status": "complete"}]
            )
        )
    )
    body = TestClient(app).get(f"/requests/{request.request_id}/timeline").json()
    assert [e["type"] for e in body["events"]] == ["created", "in_progress", "complete"]
    assert body["events"][2]["reason"] == "all machines running"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_request_failed_through_update_status_is_logged_with_its_reason(
    stack: _Stack,
) -> None:
    request = stack.save_request(Request.create_new_request(RequestType.ACQUIRE, "tmpl", 1, "aws"))
    stack.save_request(
        request.update_status(request.status.__class__.FAILED, "no capacity", force=True)
    )
    await stack.publisher.drain()

    rows = stack.log.list_for("request", str(request.request_id))

    assert [(e.new_status, e.reason) for e in rows[1:]] == [("failed", "no capacity")]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_forced_failure_after_a_double_failure_is_logged(stack: _Stack) -> None:
    request = stack.save_request(Request.create_new_request(RequestType.RETURN, "tmpl", 1, "aws"))

    for event in force_request_failed(stack.uow_factory, request.request_id):
        stack.publisher.publish(event)
    await stack.publisher.drain()

    rows = stack.log.list_for("request", str(request.request_id))
    assert rows[-1].new_status == "failed"
    assert "double failure" in (rows[-1].reason or "")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_machine_lifecycle_through_sync_and_return_is_logged(stack: _Stack) -> None:
    request = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 1, "aws")
    stack.machines.save(_machine(MachineStatus.PENDING))

    def stored() -> list[Machine]:
        return [stack.machines.get_by_id("i-1")]  # type: ignore[list-item]

    await stack.sync.sync_machines_with_provider(
        request, stored(), [_machine(MachineStatus.RUNNING, "running")]
    )
    for event in mark_machines_shutting_down(stack.uow_factory, ["i-1"]):
        stack.publisher.publish(event)
    await stack.sync.sync_machines_with_provider(
        request, stored(), [_machine(MachineStatus.TERMINATED)]
    )
    await stack.publisher.drain()

    assert stack.machine_rows() == [
        ("pending", "running", "running"),
        ("running", "shutting-down", "Termination in progress"),
        ("shutting-down", "terminated", "Terminated"),
    ]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_sync_that_changes_nothing_logs_nothing(stack: _Stack) -> None:
    request = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 1, "aws")
    stack.machines.save(_machine(MachineStatus.RUNNING))

    await stack.sync.sync_machines_with_provider(
        request,
        [stack.machines.get_by_id("i-1")],
        [_machine(MachineStatus.RUNNING)],  # type: ignore[list-item]
    )
    await stack.publisher.drain()

    assert stack.machine_rows() == []


@pytest.mark.integration
@pytest.mark.asyncio
async def test_update_command_then_sync_writes_one_row_for_one_transition(stack: _Stack) -> None:
    request = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 1, "aws")
    stack.machines.save(_machine(MachineStatus.PENDING))
    handler = UpdateMachineStatusHandler(stack.machines, stack.publisher, MagicMock(), MagicMock())  # type: ignore[arg-type]

    await handler.execute_command(UpdateMachineStatusCommand(machine_id="i-1", status="running"))
    await stack.sync.sync_machines_with_provider(
        request,
        [stack.machines.get_by_id("i-1")],  # type: ignore[list-item]
        [_machine(MachineStatus.RUNNING)],
    )
    await stack.publisher.drain()

    assert [(old, new) for old, new, _ in stack.machine_rows()] == [("pending", "running")]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_republished_event_is_stored_once(stack: _Stack) -> None:
    stack.machines.save(_machine(MachineStatus.PENDING))
    events = stack.machines.save(
        stack.machines.get_by_id("i-1").update_status(MachineStatus.RUNNING)
    )  # type: ignore[union-attr]

    for event in [*events, *events]:
        stack.publisher.publish(event)
    await stack.publisher.drain()

    assert len(stack.log.list_for("machine", "i-1")) == len(
        {e.event_id for e in events if e.event_type in RECORDED_EVENT_TYPES}
    )


@pytest.mark.integration
def test_machine_status_changes_have_no_consumer_with_side_effects_besides_push_and_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The new emissions reach the log-only handler, the live push bridge and the recorder."""
    from orb.bootstrap.core_services import register_core_services
    from orb.domain.base.ports import LoggingPort
    from orb.infrastructure.di.container import DIContainer
    from orb.infrastructure.storage.registration import register_all_storage_types

    monkeypatch.chdir(tmp_path)
    register_all_storage_types()
    container = DIContainer()
    container.register_instance(LoggingPort, MagicMock())
    register_core_services(container)

    names = {
        type(h).__name__
        for h in container.get(EventBus).get_handlers_for_event("MachineStatusChangedEvent")
    }

    assert names == {"MachineStatusChangedHandler", "_SseEventHandler", "EventLogRecorder"}
