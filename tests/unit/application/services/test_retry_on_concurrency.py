"""retry_on_concurrency re-runs the whole closure, so side effects stay outside it."""

import asyncio
from unittest.mock import MagicMock

import pytest

from orb.application.commands.machine_handlers import UpdateMachineStatusHandler
from orb.application.machine.commands import UpdateMachineStatusCommand
from orb.application.services.provisioning_writes import retry_on_concurrency
from orb.domain.base.exceptions import ConcurrencyError


@pytest.mark.unit
def test_closure_runs_again_with_a_fresh_read_after_a_conflict() -> None:
    reads: list[int] = []

    def write() -> str:
        reads.append(len(reads) + 1)
        if len(reads) == 1:
            raise ConcurrencyError("stale")
        return "saved"

    assert retry_on_concurrency(write) == "saved"
    assert reads == [1, 2]


@pytest.mark.unit
def test_conflict_is_raised_when_attempts_are_used_up() -> None:
    calls = 0

    def write() -> None:
        nonlocal calls
        calls += 1
        raise ConcurrencyError("stale")

    with pytest.raises(ConcurrencyError):
        retry_on_concurrency(write, attempts=3)
    assert calls == 3


@pytest.mark.unit
def test_other_errors_are_not_retried() -> None:
    calls = 0

    def write() -> None:
        nonlocal calls
        calls += 1
        raise ValueError("bad")

    with pytest.raises(ValueError):
        retry_on_concurrency(write)
    assert calls == 1


@pytest.mark.unit
def test_machine_status_update_publishes_once_after_a_conflict() -> None:
    from orb.domain.machine.machine_status import MachineStatus

    machine = MagicMock()
    machine.update_status.return_value = "updated"
    repository = MagicMock()
    repository.find_by_id.return_value = machine
    repository.save.side_effect = [ConcurrencyError("stale"), ["event"]]
    publisher = MagicMock()
    handler = UpdateMachineStatusHandler(repository, publisher, MagicMock(), MagicMock())

    asyncio.run(
        handler.execute_command(
            UpdateMachineStatusCommand(machine_id="i-1", status=MachineStatus.STOPPED)
        )
    )

    assert repository.find_by_id.call_count == 2
    publisher.publish.assert_called_once_with("event")
