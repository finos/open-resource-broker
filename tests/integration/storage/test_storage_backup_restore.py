"""``orb storage`` backup, restore, wipe and compact over real JSON and SQL storage."""

from __future__ import annotations

import argparse
import json
import os
import stat
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from orb.application.services.admin.destructive_guard import destructive_admin_denial
from orb.infrastructure.storage.base.strategy import BaseStorageStrategy
from tests.integration.storage.test_storage_export_import import (
    _OPEN,
    _Config,
    _handlers,
    _ids,
    _seed,
    _store,
)

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@pytest.fixture(params=["json", "sql"])
def store(request, tmp_path):
    s = _store(request.param, tmp_path / "store")
    _seed(s)
    return s


def _state(store) -> dict:
    return {n: _ids(store, n) for n in ("requests", "machines", "templates", "event_logs")}


def _args(**kw) -> argparse.Namespace:
    return argparse.Namespace(**{"yes": False, "force": False, **kw})


async def _backup(store, path) -> None:
    result = await _handlers(store).storage_backup(_args(output=str(path)))
    assert result.exit_code == 0, result.data


class TestBackupRestore:
    async def test_round_trip(self, store, tmp_path) -> None:
        before = _state(store)
        await _backup(store, tmp_path / "b.json")
        h = _handlers(store)
        assert (await h.storage_wipe(_args(yes=True))).exit_code == 0
        assert _state(store)["machines"] == []

        result = await h.storage_restore(_args(file=str(tmp_path / "b.json"), yes=True))

        assert result.exit_code == 0, result.data
        assert _state(store) == before

    async def test_restore_keeps_file_version_over_higher_stored_version(
        self, store, tmp_path
    ) -> None:
        await _backup(store, tmp_path / "b.json")
        for _ in range(3):
            with store[0].create_unit_of_work() as uow:
                m = uow.machines.get_by_id("i-1")
                uow.machines.save(m.model_copy(update={"version": m.version + 1}))
        with store[0].create_unit_of_work() as uow:
            newer = uow.machines.get_by_id("i-1").version
        file_version = json.loads((tmp_path / "b.json").read_text())["collections"]["machines"][0][
            "version"
        ]
        assert newer > file_version

        result = await _handlers(store).storage_restore(
            _args(file=str(tmp_path / "b.json"), yes=True)
        )

        assert result.exit_code == 0, result.data
        with store[0].create_unit_of_work() as uow:
            assert uow.machines.get_by_id("i-1").version == file_version

    async def test_restore_replaces_the_event_log_exactly(self, store, tmp_path) -> None:
        from orb.domain.base.event_log import EventLogEntry

        await _backup(store, tmp_path / "b.json")
        store[1].append(
            EventLogEntry(
                event_id="extra",
                subject_type="machine",
                subject_id="i-1",
                occurred_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
                event_type="X",
            )
        )
        assert "extra" in _ids(store, "event_logs")

        await _handlers(store).storage_restore(_args(file=str(tmp_path / "b.json"), yes=True))

        assert _ids(store, "event_logs") == ["e-1"]

    async def test_restore_appends_only_the_files_event_log_entries(self, store, tmp_path) -> None:
        from orb.domain.base.event_log import EventLogEntry
        from orb.infrastructure.storage.transfer import plan_import, read_envelope

        def entry(event_id: str) -> EventLogEntry:
            return EventLogEntry(
                event_id=event_id,
                subject_type="machine",
                subject_id="i-1",
                occurred_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
                event_type="X",
            )

        store[1].append(entry("e-2"))
        await _backup(store, tmp_path / "b.json")
        file_ids = _ids(store, "event_logs")
        assert file_ids == ["e-1", "e-2"]
        store[1].append(entry("extra"))
        collections = read_envelope((tmp_path / "b.json").read_text())

        with patch.object(store[1], "append", wraps=store[1].append) as spy:
            plan = plan_import(collections, store[0], store[1])
            assert spy.call_count == 0
            await _handlers(store).storage_restore(_args(file=str(tmp_path / "b.json"), yes=True))
            appended = [c.args[0].event_id for c in spy.call_args_list]
            # a fresh plan against the cleared store appends exactly the file's entries
            assert sorted(appended) == file_ids
        assert plan.parsed["event_logs"]
        assert sorted(_ids(store, "event_logs")) == file_ids

    async def test_restore_dry_run_reports_counts_and_changes_nothing(
        self, store, tmp_path
    ) -> None:
        await _backup(store, tmp_path / "b.json")
        before = _state(store)

        result = await _handlers(store).storage_restore(_args(file=str(tmp_path / "b.json")))

        assert result.exit_code == 0
        assert result.data["applied"] is False
        assert result.data["will_replace"]["current"] == result.data["will_replace"]["file"]
        assert "conflicting_ids" not in result.data
        assert _state(store) == before
        assert not list(tmp_path.glob("b.json.pre-restore-*"))

    @pytest.mark.parametrize("content", ["not json", "[]"])
    async def test_bad_file_leaves_the_store_unchanged(self, store, tmp_path, content) -> None:
        (tmp_path / "bad.json").write_text(content)
        before = _state(store)

        result = await _handlers(store).storage_restore(
            _args(file=str(tmp_path / "bad.json"), yes=True)
        )

        assert result.exit_code == 1
        assert _state(store) == before

    async def test_failure_after_the_wipe_names_a_private_safety_backup(
        self, store, tmp_path
    ) -> None:
        await _backup(store, tmp_path / "b.json")
        before = _state(store)
        h = _handlers(store)

        with patch(
            "orb.interface.storage_transfer_handlers.apply_import", side_effect=RuntimeError("boom")
        ):
            result = await h.storage_restore(_args(file=str(tmp_path / "b.json"), yes=True))

        assert result.exit_code == 1
        (safety,) = tmp_path.glob("b.json.pre-restore-*.json")
        assert str(safety) in result.data["error"] and "partial" in result.data["error"]
        assert stat.S_IMODE(os.stat(safety).st_mode) == 0o600
        assert _state(store)["machines"] == []
        again = await h.storage_restore(_args(file=str(safety), yes=True))
        assert again.exit_code == 0
        assert _state(store) == before

    async def test_unwritable_safety_backup_aborts_before_the_wipe(self, store, tmp_path) -> None:
        await _backup(store, tmp_path / "b.json")
        before = _state(store)

        with patch(
            "orb.interface.storage_transfer_handlers.write_private", side_effect=OSError("ro")
        ):
            result = await _handlers(store).storage_restore(
                _args(file=str(tmp_path / "b.json"), yes=True)
            )

        assert result.exit_code == 1
        assert _state(store) == before


class TestBackupFile:
    async def test_mode_is_owner_only_even_over_a_wider_file(self, store, tmp_path) -> None:
        out = tmp_path / "b.json"
        out.write_text("old")
        out.chmod(0o644)

        await _backup(store, out)

        assert stat.S_IMODE(os.stat(out).st_mode) == 0o600
        assert json.loads(out.read_text())["format"] == "orb-storage-export"

    async def test_stdout_is_refused(self, store, capsys) -> None:
        result = await _handlers(store).storage_backup(_args(output="-"))

        assert result.exit_code == 1
        assert capsys.readouterr().out == ""


class TestWipe:
    async def test_without_confirmation_counts_and_keeps_data(self, store) -> None:
        before = _state(store)

        result = await _handlers(store).storage_wipe(_args())

        assert result.exit_code == 0
        assert result.data["would_delete"] == {"requests": 1, "machines": 1, "templates": 1}
        assert _state(store) == before

    @pytest.mark.parametrize("flag", ["yes", "force"])
    async def test_confirmed_wipe_empties_data_and_keeps_the_event_log(self, store, flag) -> None:
        result = await _handlers(store).storage_wipe(_args(**{flag: True}))

        assert result.exit_code == 0, result.data
        state = _state(store)
        assert state["requests"] == state["machines"] == state["templates"] == []
        assert state["event_logs"] == ["e-1"]


class TestGuard:
    @pytest.mark.parametrize(
        "config",
        [
            _Config({"allow_destructive_admin": False, "environment": "development"}),
            _Config({"allow_destructive_admin": True, "environment": "production"}),
            _Config({"allow_destructive_admin": True}),
            _Config(broken=True),
        ],
        ids=["flag-off", "production", "env-unset", "unreadable"],
    )
    @pytest.mark.parametrize("action", ["wipe", "restore"])
    async def test_refused_with_yes_and_store_untouched(
        self, store, tmp_path, config, action
    ) -> None:
        await _backup(store, tmp_path / "b.json")
        before = _state(store)
        h = _handlers(store, config)

        result = await (
            h.storage_wipe(_args(yes=True))
            if action == "wipe"
            else h.storage_restore(_args(file=str(tmp_path / "b.json"), yes=True))
        )

        assert result.exit_code == 1
        assert _state(store) == before

    async def test_dry_run_is_refused_too(self, store) -> None:
        result = await _handlers(store, _Config(broken=True)).storage_wipe(_args())

        assert result.exit_code == 1

    def test_denial_codes(self) -> None:
        assert destructive_admin_denial(_Config(_OPEN)) is None
        assert destructive_admin_denial(_Config({**_OPEN, "environment": "PRODUCTION"}))[0] == (
            "PRODUCTION_ENVIRONMENT"
        )
        assert (
            destructive_admin_denial(_Config({**_OPEN, "allow_destructive_admin": False}))[0]
            == "DESTRUCTIVE_ADMIN_DISABLED"
        )
        assert destructive_admin_denial(_Config(broken=True))[0] == "PRODUCTION_ENVIRONMENT"
        assert destructive_admin_denial(None)[0] == "PRODUCTION_ENVIRONMENT"


class TestCompact:
    async def test_json_has_nothing_to_compact(self, tmp_path) -> None:
        s = _store("json", tmp_path / "s")

        result = await _handlers(s).storage_compact(_args())

        assert result.exit_code == 0
        assert result.data["supported"] is False
        assert result.data["reason"] == "JSON file backend has nothing to compact"

    async def test_strategy_without_compact_is_unsupported(self, tmp_path) -> None:
        s = _store("json", tmp_path / "s")
        with patch.object(BaseStorageStrategy, "compact", lambda self: None):
            result = await _handlers(s).storage_compact(_args())

        assert result.data["supported"] is False

    def test_strategy_is_reachable_through_the_uow(self, tmp_path) -> None:
        for kind in ("json", "sql"):
            with _store(kind, tmp_path / kind)[0].create_unit_of_work() as uow:
                assert isinstance(uow.requests.storage_strategy, BaseStorageStrategy)

    async def test_sqlite_file_is_vacuumed_including_the_event_log_table(self, tmp_path) -> None:
        from sqlalchemy import text

        s = _store("sql", tmp_path / "s")
        _seed(s)
        engine = s[0].create_unit_of_work().engine
        with engine.begin() as conn:
            for i in range(300):
                conn.execute(
                    text(
                        "INSERT INTO event_logs (event_id, subject_type, subject_id, "
                        "occurred_at, event_type, details) VALUES "
                        "(:i, 'machine', 'i-1', '2026-12-01T00:00:00', 'X', :d)"
                    ),
                    {"i": f"bulk-{i}", "d": "x" * 2000},
                )
            conn.execute(text("DELETE FROM event_logs WHERE event_id LIKE 'bulk-%'"))

        result = await _handlers(s).storage_compact(_args())

        assert result.exit_code == 0, result.data
        assert result.data["supported"] is True
        assert result.data["bytes_after"] < result.data["bytes_before"]
