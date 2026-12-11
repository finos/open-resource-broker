"""Orchestrators bind the id of the request or machine they work on."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from orb.application.services.orchestration.dtos import (
    AcquireMachinesInput,
    GetMachineInput,
    GetRequestStatusInput,
)
from orb.application.services.orchestration.get_machine import GetMachineOrchestrator
from orb.application.services.orchestration.get_request_status import (
    GetRequestStatusOrchestrator,
)
from orb.domain.base.correlation import current_correlation

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


class _Bus:
    def __init__(self, result) -> None:
        self.result = result
        self.seen: list[dict[str, str]] = []

    async def execute(self, message):
        self.seen.append(current_correlation())
        if hasattr(message, "created_request_id"):
            message.created_request_id = "req-9"
            return None
        return self.result


async def test_get_machine_binds_the_machine_id():
    bus = _Bus(SimpleNamespace())
    await GetMachineOrchestrator(MagicMock(), bus, MagicMock()).execute(GetMachineInput("m-1"))
    assert bus.seen == [{"machine_id": "m-1"}]
    assert current_correlation() == {}


async def test_get_request_status_binds_a_single_request_id_only():
    bus = _Bus(SimpleNamespace(to_dict=lambda: {"status": "pending"}))
    orchestrator = GetRequestStatusOrchestrator(MagicMock(), bus, MagicMock())
    await orchestrator.execute(GetRequestStatusInput(request_ids=["req-1"]))
    await orchestrator.execute(GetRequestStatusInput(request_ids=["req-1", "req-2"]))
    assert bus.seen == [{"request_id": "req-1"}, {}, {}]


async def test_acquire_binds_the_new_request_id_for_its_follow_up_reads():
    from orb.application.services.orchestration.acquire_machines import (
        AcquireMachinesOrchestrator,
    )

    command_bus = _Bus(None)
    query_bus = _Bus(SimpleNamespace(status="pending"))
    orchestrator = AcquireMachinesOrchestrator(command_bus, query_bus, MagicMock())
    await orchestrator.execute(AcquireMachinesInput(template_id="t", requested_count=1))
    assert command_bus.seen == [{}]
    assert query_bus.seen == [{"request_id": "req-9"}]
