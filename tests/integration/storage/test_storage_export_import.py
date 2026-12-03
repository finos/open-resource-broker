"""``orb storage export`` and ``orb storage import`` over real JSON and SQL storage."""

from __future__ import annotations

import argparse
import json
import os
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine

from orb.application.dto.interface_response import InterfaceResponse
from orb.domain.base.event_log import EventLogEntry
from orb.domain.base.value_objects import InstanceType, Tags
from orb.domain.machine.aggregate import Machine
from orb.domain.machine.machine_identifiers import MachineId
from orb.domain.machine.machine_metadata import ResourceTag
from orb.domain.machine.machine_status import MachineStatus
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestType
from orb.domain.template.template_aggregate import Template
from orb.infrastructure.storage.json.strategy import JSONStorageStrategy
from orb.infrastructure.storage.json.unit_of_work import JSONUnitOfWork
from orb.infrastructure.storage.repositories.event_log_repository import StorageEventLogRepository
from orb.infrastructure.storage.sql.unit_of_work import SQLUnitOfWork
from orb.interface.storage_transfer_handlers import StorageTransferHandlers

T0 = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)


class _Factory:
    def __init__(self, make) -> None:
        self._make = make

    def create_unit_of_work(self):
        return self._make()


class _Formatter:
    def format_success(self, data):
        return InterfaceResponse(data={**data, "success": True}, exit_code=0)

    def format_error(self, message, exit_code=1):
        return InterfaceResponse(data={"success": False, "error": message}, exit_code=exit_code)


def _store(kind: str, root: Path):
    """(uow factory, event log repository) over one backend rooted in ``root``."""
    root.mkdir(parents=True, exist_ok=True)
    if kind == "json":
        factory = _Factory(lambda: JSONUnitOfWork(data_dir=str(root)))
    else:
        engine = create_engine(f"sqlite:///{root / 'orb.db'}")
        factory = _Factory(lambda: SQLUnitOfWork(engine))
    log = StorageEventLogRepository(
        JSONStorageStrategy(
            str(root / "event_logs.json"), entity_type="event_logs", backup_enabled=False
        )
    )
    return factory, log


class _Config:
    def __init__(self, values: dict | None = None, broken: bool = False) -> None:
        self._values, self._broken = values or {}, broken

    def get_configuration_value(self, key, default=None):
        if self._broken:
            raise RuntimeError("config unreadable")
        return self._values.get(key, default)


_OPEN = {"allow_destructive_admin": True, "environment": "development"}


def _handlers(store, config: _Config | None = None) -> StorageTransferHandlers:
    factory, log = store
    config = config or _Config(_OPEN)
    return StorageTransferHandlers(
        lambda: factory,  # type: ignore[arg-type]
        lambda: log,
        _Formatter(),  # type: ignore[arg-type]
        lambda: MagicMock(),
        lambda: config,  # type: ignore[arg-type,return-value]
    )


def _machine(machine_id: str = "i-1", **kw) -> Machine:
    return Machine(
        machine_id=MachineId(value=machine_id),
        template_id="tmpl-1",
        request_id="req-1",
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
        instance_type=InstanceType(value="t3.micro"),
        image_id="ami-1",
        status=MachineStatus.RUNNING,
        tags=Tags(tags={"Key": "Name", "Value": "web", "env": "prod"}),
        **kw,
    )


def _seed(store) -> dict:
    factory, log = store
    request = Request.create_new_request(RequestType.ACQUIRE, "tmpl-1", 2, "aws")
    with factory.create_unit_of_work() as uow:
        uow.requests.save(request)
        uow.machines.save(_machine())
        uow.templates.save(Template(template_id="tmpl-1", name="web", machine_type="t3.micro"))
    log.append(
        EventLogEntry(
            event_id="e-1",
            subject_type="machine",
            subject_id="i-1",
            occurred_at=T0,
            event_type="MachineStatusChangedEvent",
            old_status="pending",
            new_status="running",
            reason="launched",
            details={"k": ["v"]},
        )
    )
    return {"request_id": str(request.request_id)}


@pytest.fixture(params=["json", "sql"])
def source(request, tmp_path):
    store = _store(request.param, tmp_path / "source")
    return store, _seed(store)


async def _export(store, path: Path) -> dict:
    result = await _handlers(store).storage_export(argparse.Namespace(output=str(path)))
    assert result.exit_code == 0, result.data
    return json.loads(path.read_text())


def _import_args(path: Path, yes: bool = False) -> argparse.Namespace:
    return argparse.Namespace(file=str(path), yes=yes)


def _ids(store, name: str) -> list[str]:
    factory, log = store
    if name == "event_logs":
        return [e.event_id for e in log.list_all()]
    with factory.create_unit_of_work() as uow:
        repo = getattr(uow, name)
        return sorted(
            str(
                getattr(
                    a,
                    {
                        "requests": "request_id",
                        "machines": "machine_id",
                        "templates": "template_id",
                    }[name],
                )
            )
            for a in repo.find_all()
        )


@pytest.mark.integration
@pytest.mark.asyncio
class TestExport:
    async def test_envelope_has_every_collection_and_a_version(self, source, tmp_path) -> None:
        store, _ = source

        doc = await _export(store, tmp_path / "out.json")

        assert doc["format"] == "orb-storage-export"
        assert doc["format_version"] == 1
        assert {k: len(v) for k, v in doc["collections"].items()} == {
            "requests": 1,
            "machines": 1,
            "templates": 1,
            "event_logs": 1,
        }

    async def test_file_is_owner_only(self, source, tmp_path) -> None:
        store, _ = source
        out = tmp_path / "out.json"

        await _export(store, out)

        assert stat.S_IMODE(os.stat(out).st_mode) == 0o600

    async def test_existing_wider_file_is_narrowed(self, source, tmp_path) -> None:
        store, _ = source
        out = tmp_path / "out.json"
        out.write_text("old")
        out.chmod(0o644)

        await _export(store, out)

        assert stat.S_IMODE(os.stat(out).st_mode) == 0o600

    async def test_without_an_explicit_output_nothing_is_written(self, source, capsys) -> None:
        store, _ = source

        result = await _handlers(store).storage_export(argparse.Namespace(output=None))

        assert result.exit_code == 1
        assert capsys.readouterr().out == ""

    async def test_stdout_only_when_asked_for(self, source, capsys) -> None:
        store, _ = source

        result = await _handlers(store).storage_export(argparse.Namespace(output="-"))

        assert result.exit_code == 0
        assert json.loads(capsys.readouterr().out)["format"] == "orb-storage-export"

    async def test_user_data_in_a_template_warns_on_stderr(self, source, tmp_path, capsys) -> None:
        store, _ = source
        factory, _log = store
        with factory.create_unit_of_work() as uow:
            uow.templates.save(Template(template_id="tmpl-2", user_data="#!/bin/sh\necho hi"))

        await _export(store, tmp_path / "out.json")

        assert "user_data" in capsys.readouterr().err

    async def test_no_serialized_key_looks_like_a_credential(self, source, tmp_path) -> None:
        store, _ = source
        doc = await _export(store, tmp_path / "out.json")

        def keys(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    yield k
                    yield from keys(v)
            elif isinstance(node, list):
                for item in node:
                    yield from keys(item)

        pattern = ("password", "secret", "token", "api_key", "credential")
        assert [k for k in keys(doc) if any(p in str(k).lower() for p in pattern)] == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestImport:
    async def test_round_trip_json_to_sql_to_json_keeps_tagged_machines(
        self, tmp_path, source
    ) -> None:
        origin, _ = source
        first = await _export(origin, tmp_path / "a.json")
        into_sql = _store("sql", tmp_path / "sql")
        assert (
            await _handlers(into_sql).storage_import(_import_args(tmp_path / "a.json", True))
        ).exit_code == 0

        second = await _export(into_sql, tmp_path / "b.json")
        into_json = _store("json", tmp_path / "json")
        await _handlers(into_json).storage_import(_import_args(tmp_path / "b.json", True))
        third = await _export(into_json, tmp_path / "c.json")

        def stable(doc: dict, name: str) -> list[dict]:
            # The store stamps these on every write; everything else must survive
            return [
                {
                    k: v
                    for k, v in r.items()
                    if k not in ("updated_at", "created_at") or name == "requests"
                }
                for r in doc["collections"][name]
            ]

        for name in ("requests", "machines", "event_logs"):
            assert stable(first, name) == stable(second, name) == stable(third, name)
        assert third["collections"]["machines"][0]["tags"] == {
            "Key": "Name",
            "Value": "web",
            "env": "prod",
        }

    async def test_dry_run_with_conflicts_writes_nothing_and_exits_2(
        self, source, tmp_path
    ) -> None:
        store, _ = source
        await _export(store, tmp_path / "out.json")
        target = _store("json", tmp_path / "target")
        await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))
        before = (_ids(target, "machines"), _ids(target, "event_logs"))

        result = await _handlers(target).storage_import(_import_args(tmp_path / "out.json"))

        assert result.exit_code == 2
        assert result.data["applied"] is False
        assert result.data["conflicting_ids"]["machines"] == ["i-1"]
        assert (_ids(target, "machines"), _ids(target, "event_logs")) == before

    async def test_dry_run_without_conflicts_exits_0_and_writes_nothing(
        self, source, tmp_path
    ) -> None:
        store, _ = source
        await _export(store, tmp_path / "out.json")
        target = _store("json", tmp_path / "target")

        result = await _handlers(target).storage_import(_import_args(tmp_path / "out.json"))

        assert result.exit_code == 0
        assert result.data["records"] == {
            "requests": 1,
            "machines": 1,
            "templates": 1,
            "event_logs": 1,
        }
        assert _ids(target, "machines") == [] and _ids(target, "event_logs") == []

    async def test_yes_without_conflicts_writes_everything(self, source, tmp_path) -> None:
        store, seeded = source
        await _export(store, tmp_path / "out.json")
        target = _store("sql", tmp_path / "target")

        result = await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))

        assert result.exit_code == 0
        assert result.data["written"] == {
            "requests": 1,
            "machines": 1,
            "templates": 1,
            "event_logs": 1,
        }
        assert _ids(target, "requests") == [seeded["request_id"]]

    async def test_yes_overwrites_an_existing_record_that_is_not_newer(
        self, source, tmp_path
    ) -> None:
        store, _ = source
        await _export(store, tmp_path / "out.json")
        target = _store("json", tmp_path / "target")
        with target[0].create_unit_of_work() as uow:
            uow.machines.save(_machine(status_reason="stale copy"))
        stored_version = self._machine_version(target)

        result = await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))

        assert result.exit_code == 0
        with target[0].create_unit_of_work() as uow:
            machine = uow.machines.get_by_id("i-1")
        assert machine.status_reason is None
        assert machine.version >= stored_version

    @staticmethod
    def _machine_version(store) -> int:
        with store[0].create_unit_of_work() as uow:
            return uow.machines.get_by_id("i-1").version

    async def test_a_stored_record_newer_than_the_imported_one_is_refused_even_with_yes(
        self, source, tmp_path
    ) -> None:
        store, _ = source
        await _export(store, tmp_path / "out.json")
        target = _store("json", tmp_path / "target")
        with target[0].create_unit_of_work() as uow:
            machine = _machine(status_reason="newer in the store")
            uow.machines.save(machine)
        for _ in range(3):
            with target[0].create_unit_of_work() as uow:
                current = uow.machines.get_by_id("i-1")
                uow.machines.save(current.model_copy(update={"version": current.version + 1}))

        result = await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))

        assert result.exit_code == 2
        assert result.data["refused_stored_newer"] == {"machines": ["i-1"]}
        with target[0].create_unit_of_work() as uow:
            assert uow.machines.get_by_id("i-1").status_reason == "newer in the store"
        # the other collections were still imported
        assert result.data["written"]["requests"] == 1

    async def test_event_log_replay_does_not_duplicate(self, source, tmp_path) -> None:
        store, _ = source
        await _export(store, tmp_path / "out.json")
        target = _store("json", tmp_path / "target")

        await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))
        again = await _handlers(target).storage_import(_import_args(tmp_path / "out.json", True))

        assert _ids(target, "event_logs") == ["e-1"]
        assert again.data["written"]["event_logs"] == 0
        assert again.data["skipped_event_log_entries"] == 1

    @pytest.mark.parametrize(
        "content, message",
        [
            ("not json", "not valid JSON"),
            ("[]", "not an ORB storage export"),
            (
                json.dumps(
                    {"format": "orb-storage-export", "format_version": 2, "collections": {}}
                ),
                "Unsupported",
            ),
            (json.dumps({"format": "orb-storage-export", "format_version": 1}), "no collections"),
            (
                json.dumps(
                    {
                        "format": "orb-storage-export",
                        "format_version": 1,
                        "collections": {"machines": [{"machine_id": "x"}]},
                    }
                ),
                "cannot be read",
            ),
        ],
    )
    async def test_bad_files_are_refused_before_any_write(self, tmp_path, content, message) -> None:
        bad = tmp_path / "bad.json"
        bad.write_text(content)
        target = _store("json", tmp_path / "target")

        result = await _handlers(target).storage_import(_import_args(bad, True))

        assert result.exit_code == 1
        assert message in result.data["error"]
        assert _ids(target, "machines") == []

    async def test_one_bad_record_stops_the_import_before_valid_ones_are_written(
        self, source, tmp_path
    ) -> None:
        store, _ = source
        doc = await _export(store, tmp_path / "out.json")
        doc["collections"]["machines"].append({"machine_id": "broken"})
        (tmp_path / "mixed.json").write_text(json.dumps(doc))
        target = _store("json", tmp_path / "target")

        result = await _handlers(target).storage_import(_import_args(tmp_path / "mixed.json", True))

        assert result.exit_code == 1
        assert _ids(target, "requests") == [] and _ids(target, "machines") == []

    async def test_missing_file_is_reported(self, tmp_path) -> None:
        result = await _handlers(_store("json", tmp_path / "t")).storage_import(
            _import_args(tmp_path / "nope.json", True)
        )

        assert result.exit_code == 1


@pytest.mark.unit
def test_resource_tag_reads_both_tag_shapes() -> None:
    assert ResourceTag.from_dict({"Key": "a", "Value": "b"}) == ResourceTag(key="a", value="b")
    assert ResourceTag.from_dict({"key": "a", "value": "b"}) == ResourceTag(key="a", value="b")


@pytest.mark.unit
def test_event_log_entries_survive_the_envelope_unchanged() -> None:
    entry = EventLogEntry(
        event_id="e",
        subject_type="request",
        subject_id="r",
        occurred_at=T0 + timedelta(seconds=1),
        event_type="X",
        details={"a": 1},
    )

    assert EventLogEntry.from_dict(json.loads(json.dumps(entry.to_dict()))) == entry
    assert MagicMock  # keep the import used by shared fixtures
