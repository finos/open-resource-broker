"""Admin credential bootstrap, storage and verification."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import stat
import threading
from unittest.mock import patch

import pytest

from orb.config.schemas.server_schema import AuthConfig, LocalLoginConfig
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.auth import admin_credential as cred

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _config_dir(tmp_path, monkeypatch):
    directory = tmp_path / "config"
    directory.mkdir()
    monkeypatch.setenv("ORB_CONFIG_DIR", str(directory))
    monkeypatch.delenv(cred.HANDOFF_ENV, raising=False)
    cred._holder = None
    yield directory
    cred._holder = None


def _login_config(**overrides) -> LocalLoginConfig:
    return LocalLoginConfig.model_validate({"enabled": True, **overrides})


class TestPasswordHash:
    def test_round_trip_and_format(self):
        stored = cred.hash_password("correct horse")

        assert stored.startswith("scrypt$32768$8$1$")
        assert cred.verify_password("correct horse", stored) is True
        assert cred.verify_password("wrong", stored) is False
        assert "correct horse" not in stored

    def test_same_password_hashes_differently(self):
        assert cred.hash_password("x") != cred.hash_password("x")

    @pytest.mark.parametrize("stored", ["", "garbage", "scrypt$1$2$3", "scrypt$a$b$c$d$e", "md5$x"])
    def test_malformed_hash_never_verifies(self, stored):
        assert cred.verify_password("anything", stored) is False


class TestEnsureAdminCredential:
    def test_first_start_generates_persists_and_returns_the_password_once(self, _config_dir):
        password = cred.ensure_admin_credential(_login_config())

        assert password
        path = _config_dir / "admin_credential.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        stored = json.loads(path.read_text())
        assert password not in path.read_text()
        assert cred.verify_password(password, stored["password_hash"]) is True
        assert cred.ensure_admin_credential(_login_config()) is None

    def test_disabled_local_login_creates_nothing(self, _config_dir):
        assert cred.ensure_admin_credential(_login_config(enabled=False)) is None

        assert list(_config_dir.iterdir()) == []
        assert cred.load_credential() is None

    def test_password_never_reaches_the_logs(self, caplog):
        with caplog.at_level(logging.DEBUG):
            password = cred.ensure_admin_credential(_login_config())

        assert password and password not in caplog.text

    def test_read_only_directory_falls_back_to_memory(self, _config_dir):
        _config_dir.chmod(0o500)
        try:
            password = cred.ensure_admin_credential(_login_config())
            loaded = cred.load_credential()
        finally:
            _config_dir.chmod(0o700)

        assert password and loaded is not None
        assert cred.verify_password(password, loaded.password_hash) is True
        assert list(_config_dir.iterdir()) == []

    def test_persist_credential_false_keeps_it_in_memory_only(self, _config_dir):
        password = cred.ensure_admin_credential(_login_config(persist_credential=False))

        assert list(_config_dir.iterdir()) == []
        loaded = cred.load_credential()
        assert loaded is not None and cred.verify_password(password or "", loaded.password_hash)

    def test_loose_mode_file_fails_loudly_and_is_left_untouched(self, _config_dir, caplog):
        cred.ensure_admin_credential(_login_config())
        path = _config_dir / "admin_credential.json"
        path.chmod(0o644)
        before = path.read_bytes()

        with caplog.at_level(logging.ERROR):
            with pytest.raises(ConfigurationError):
                cred.load_credential()
            with pytest.raises(ConfigurationError):
                cred.ensure_admin_credential(_login_config())

        assert path.read_bytes() == before
        assert "chmod 600" in caplog.text and str(path) in caplog.text
        assert cred._holder is None

    def test_corrupt_file_fails_loudly(self, _config_dir):
        path = _config_dir / "admin_credential.json"
        path.write_text("{not json")
        path.chmod(0o600)

        with pytest.raises(ConfigurationError):
            cred.load_credential()


class TestHandoff:
    def test_holder_credential_is_exported_without_the_plaintext(self):
        password = cred.ensure_admin_credential(_login_config(persist_credential=False))

        exported = cred.handoff_env()

        assert set(exported) == {cred.HANDOFF_ENV}
        assert password and password not in exported[cred.HANDOFF_ENV]

    def test_nothing_is_exported_for_a_persisted_credential(self):
        cred.ensure_admin_credential(_login_config())

        assert cred.handoff_env() == {}

    def test_env_handoff_is_read_when_there_is_no_file(self, monkeypatch):
        password = cred.ensure_admin_credential(_login_config(persist_credential=False))
        exported = cred.handoff_env()
        cred._holder = None
        monkeypatch.setenv(cred.HANDOFF_ENV, exported[cred.HANDOFF_ENV])

        loaded = cred.load_credential()

        assert loaded is not None and cred.verify_password(password or "", loaded.password_hash)

    def test_the_file_wins_over_the_handoff(self, monkeypatch, _config_dir):
        cred.ensure_admin_credential(_login_config(persist_credential=False))
        monkeypatch.setenv(cred.HANDOFF_ENV, cred.handoff_env()[cred.HANDOFF_ENV])
        cred._holder = None
        cred.write_credential(cred.hash_password("from-file"))

        loaded = cred.load_credential()

        assert loaded is not None and cred.verify_password("from-file", loaded.password_hash)

    def test_child_env_carries_the_handoff(self):
        from orb.interface.server_runtime import _child_env

        cred.ensure_admin_credential(_login_config(persist_credential=False))

        assert cred.HANDOFF_ENV in _child_env(None, None)

    def test_child_env_has_no_handoff_when_there_is_nothing_to_hand_off(self):
        from orb.interface.server_runtime import _child_env

        assert cred.HANDOFF_ENV not in _child_env(None, None)


class TestWriteCredential:
    def test_replaces_hash_and_session_key_together(self, _config_dir):
        cred.ensure_admin_credential(_login_config())
        before = cred.load_credential()

        cred.write_credential(cred.hash_password("new-password"))
        after = cred.load_credential()

        assert before and after
        assert after.password_hash != before.password_hash
        assert after.session_key != before.session_key
        assert stat.S_IMODE((_config_dir / "admin_credential.json").stat().st_mode) == 0o600

    def test_unwritable_directory_raises(self, _config_dir):
        _config_dir.chmod(0o500)
        try:
            with pytest.raises(ConfigurationError):
                cred.write_credential(cred.hash_password("x"))
        finally:
            _config_dir.chmod(0o700)


@pytest.mark.asyncio
class TestVerifyAsync:
    async def test_verifies_off_the_event_loop(self):
        stored = cred.hash_password("pw")

        assert await cred.verify_password_async("pw", stored) is True
        assert await cred.verify_password_async("no", stored) is False

    async def test_at_most_four_verifications_run_and_the_overflow_is_refused(self):
        in_flight = 0
        peak = 0
        lock = threading.Lock()
        release = threading.Event()

        def slow_verify(password: str, stored: str) -> bool:
            nonlocal in_flight, peak
            with lock:
                in_flight += 1
                peak = max(peak, in_flight)
            release.wait(5)
            with lock:
                in_flight -= 1
            return False

        with (
            patch.object(cred, "verify_password", side_effect=slow_verify),
            patch.object(cred, "_ACQUIRE_TIMEOUT_SECONDS", 0.2),
        ):
            tasks = [
                asyncio.create_task(cred.verify_password_async("pw", "stored")) for _ in range(6)
            ]
            await asyncio.sleep(0.5)
            refused = [t for t in tasks if t.done() and isinstance(t.exception(), cred.LoginBusy)]
            running_peak = peak
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)

        assert running_peak == 4
        assert len(refused) == 2


class TestAuthConfigRules:
    def _config(self, **auth):
        return AuthConfig.model_validate(auth)

    def test_local_login_requires_authentication_to_be_enabled(self):
        with pytest.raises(ValueError, match="local_login.*auth.enabled|auth.enabled.*local_login"):
            self._config(enabled=False, strategy="none", local_login={"enabled": True})

    def test_strategy_none_with_local_login_is_still_rejected(self):
        with pytest.raises(ValueError, match="real authentication strategy"):
            self._config(enabled=True, strategy="none", local_login={"enabled": True})

    def test_first_run_config_without_api_keys_is_accepted(self):
        config = self._config(
            enabled=True,
            strategy="api_key",
            api_key={"keys": []},
            local_login={"enabled": True},
        )

        assert config.api_key is not None and config.api_key.keys == []

    def test_empty_api_keys_are_rejected_without_local_login(self):
        with pytest.raises(ValueError, match="at least one"):
            self._config(enabled=True, strategy="api_key", api_key={"keys": []})

    def test_local_login_defaults(self):
        login = LocalLoginConfig.model_validate({})

        assert (login.enabled, login.session_ttl_seconds, login.cookie_name) == (
            False,
            3600,
            "orb_session",
        )
        assert (login.login_attempts_per_minute, login.persist_credential) == (10, True)
        assert login.max_body_bytes == 2048

    @pytest.mark.parametrize("ttl", [59, 86401])
    def test_session_ttl_is_bounded(self, ttl):
        with pytest.raises(ValueError):
            LocalLoginConfig.model_validate({"session_ttl_seconds": ttl})


def test_file_is_created_exclusively_with_no_window_of_looser_permissions(_config_dir):
    modes: list[int] = []
    real_replace = os.replace

    def spy(src, dst):
        modes.append(stat.S_IMODE(os.stat(src).st_mode))
        return real_replace(src, dst)

    with patch.object(cred.os, "replace", side_effect=spy):
        cred.ensure_admin_credential(_login_config())

    assert modes == [0o600]
    assert not [p for p in _config_dir.iterdir() if p.name != "admin_credential.json"]


class TestPasswordHandoff:
    def test_file_is_private_and_replaced_on_the_next_write(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path))

        first = cred.write_password_handoff("one")
        second = cred.write_password_handoff("two")

        assert first == second == tmp_path / cred.HANDOFF_FILE_NAME
        assert second.read_text().strip() == "two"
        assert stat.S_IMODE(second.stat().st_mode) == 0o600

    def test_falls_back_to_the_work_directory(self, tmp_path, monkeypatch):
        blocked = tmp_path / "file"
        blocked.write_text("not a directory")
        work = tmp_path / "work"
        monkeypatch.setenv("ORB_CONFIG_DIR", str(blocked / "config"))
        monkeypatch.setattr(cred, "get_work_location", lambda: work)

        assert cred.write_password_handoff("pw") == work / cred.HANDOFF_FILE_NAME

    def test_path_names_the_file_the_write_produces(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path))

        assert cred.password_handoff_path() == cred.write_password_handoff("pw")

    def test_interrupted_write_leaves_no_temp_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ORB_CONFIG_DIR", str(tmp_path))

        with patch.object(cred.os, "replace", side_effect=KeyboardInterrupt):
            with pytest.raises(KeyboardInterrupt):
                cred.write_password_handoff("pw")

        assert not list(tmp_path.rglob(".admin_password.*"))
