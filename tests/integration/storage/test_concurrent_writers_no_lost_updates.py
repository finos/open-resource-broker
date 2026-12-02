"""Concurrent writers never lose an update on the versioned backends.

A stale copy is refused with ``ConcurrencyError``, and writers that reload and
retry on a conflict all land their change.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from orb.application.services.provisioning_writes import retry_on_concurrency
from orb.domain.base.exceptions import ConcurrencyError
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.machine_identifiers import MachineId
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.aggregate import Request
from orb.domain.request.request_types import RequestType

moto = pytest.importorskip("moto")

_WRITERS = 4


@pytest.fixture(params=["json", "sql", "dynamodb"])
def make_uow(request, tmp_path: Path):
    """A factory of fresh units of work over one shared store."""
    if request.param == "json":
        from orb.infrastructure.storage.json.unit_of_work import JSONUnitOfWork

        yield lambda: JSONUnitOfWork(data_dir=str(tmp_path), backup_enabled=False)
    elif request.param == "sql":
        from sqlalchemy import create_engine

        from orb.infrastructure.storage.sql.unit_of_work import SQLUnitOfWork

        engine = create_engine(
            f"sqlite:///{tmp_path / 'orb.db'}", connect_args={"check_same_thread": False}
        )
        yield lambda: SQLUnitOfWork(engine)
        engine.dispose()
    else:
        from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
        from orb.providers.aws.storage.unit_of_work import DynamoDBUnitOfWork

        with moto.mock_aws():
            yield lambda: DynamoDBUnitOfWork(
                aws_client=None, logger=LoggingAdapter("test.writers"), region="us-east-1"
            )


def _request() -> Request:
    return Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="tmpl-1",
        machine_count=1,
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
    )


def _machine(machine_id: str) -> Machine:
    return Machine(
        machine_id=machine_id,
        template_id="tmpl-1",
        request_id="req-00000000-0000-4000-8000-000000000001",
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
        instance_type="t3.medium",
        image_id="ami-1",
        status=MachineStatus.RUNNING,
        created_at=datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc),
    )


def test_stale_request_copy_is_refused(make_uow) -> None:
    request = _request()
    with make_uow() as uow:
        uow.requests.save(request)
    with make_uow() as uow:
        stale = uow.requests.get_by_id(request.request_id)
    with make_uow() as uow:
        fresh = uow.requests.get_by_id(request.request_id)
        uow.requests.save(fresh.add_resource_id("fleet-1"))

    with pytest.raises(ConcurrencyError):
        with make_uow() as uow:
            uow.requests.save(stale.add_resource_id("fleet-2"))

    with make_uow() as uow:
        stored = uow.requests.get_by_id(request.request_id)
    assert stored.resource_ids == ["fleet-1"]


def test_stale_machine_copy_is_refused(make_uow) -> None:
    with make_uow() as uow:
        uow.machines.save(_machine("i-1"))
    with make_uow() as uow:
        stale = uow.machines.get_by_id(MachineId(value="i-1"))
    with make_uow() as uow:
        fresh = uow.machines.get_by_id(MachineId(value="i-1"))
        uow.machines.save(fresh.model_copy(update={"status": MachineStatus.STOPPING}))

    with pytest.raises(ConcurrencyError):
        with make_uow() as uow:
            uow.machines.save(stale.model_copy(update={"status": MachineStatus.STOPPED}))

    with make_uow() as uow:
        assert uow.machines.get_by_id(MachineId(value="i-1")).status == MachineStatus.STOPPING


def test_retrying_writers_all_land_their_update(make_uow) -> None:
    request = _request()
    with make_uow() as uow:
        uow.requests.save(request)
    start = threading.Barrier(_WRITERS)
    failures: list[BaseException] = []

    def write(resource_id: str) -> None:
        def attempt() -> None:
            with make_uow() as uow:
                current = uow.requests.get_by_id(request.request_id)
                uow.requests.save(current.add_resource_id(resource_id))

        try:
            start.wait(timeout=10)
            retry_on_concurrency(attempt, attempts=_WRITERS * 4)
        except BaseException as exc:  # noqa: BLE001
            failures.append(exc)

    threads = [threading.Thread(target=write, args=(f"fleet-{i}",)) for i in range(_WRITERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    with make_uow() as uow:
        stored = uow.requests.get_by_id(request.request_id)
    assert sorted(stored.resource_ids) == [f"fleet-{i}" for i in range(_WRITERS)]
