"""The ``orb auth set-password`` command and the first-start credential provisioning."""

from __future__ import annotations

import argparse
import logging
import stat
from unittest.mock import MagicMock, patch

import pytest

from orb.cli.args import build_parser
from orb.cli.registry import build_registry, lookup
from orb.config.schemas.server_schema import LocalLoginConfig
from orb.domain.base.exceptions import ConfigurationError, ValidationError
from orb.infrastructure.auth import admin_credential as cred
from orb.interface.auth_command_handlers import AuthHandlers
from orb.interface.server_command_handlers import _provision_admin_credential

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


def _handlers(persist: bool = True) -> AuthHandlers:
    config = MagicMock()
    config.get_typed_with_defaults.return_value.auth.local_login = LocalLoginConfig.model_validate(
        {"enabled": True, "persist_credential": persist}
    )
    return AuthHandlers(config_manager_provider=lambda: config)


def _args(**kwargs) -> argparse.Namespace:
    return argparse.Namespace(**{"generate": False, **kwargs})


def _server_config(**login) -> MagicMock:
    config = MagicMock()
    config.auth.local_login = LocalLoginConfig.model_validate(login)
    return config


class TestSetPassword:
    @pytest.mark.asyncio
    async def test_generate_replaces_the_hash_and_the_session_key(self, capsys, _config_dir):
        cred.write_credential(cred.hash_password("the first password"))
        before = cred.load_credential()

        result = await _handlers().set_password(_args(generate=True))
        after = cred.load_credential()

        output = capsys.readouterr()
        password_file = _config_dir / "admin_password.txt"
        password = password_file.read_text().strip()
        assert result["password_file"] == str(password_file)
        assert password not in output.err + output.out
        assert stat.S_IMODE(password_file.stat().st_mode) == 0o600
        assert before and after
        assert after.password_hash != before.password_hash
        assert after.session_key != before.session_key
        assert cred.verify_password(password, after.password_hash)
        assert password not in str(result)

    @pytest.mark.asyncio
    async def test_prompted_password_is_stored(self):
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch(
                "getpass.getpass", side_effect=["a long enough password", "a long enough password"]
            ),
        ):
            await _handlers().set_password(_args())

        loaded = cred.load_credential()
        assert loaded and cred.verify_password("a long enough password", loaded.password_hash)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "answers",
        [["short", "short"], ["a long enough password", "a different password!!"]],
    )
    async def test_short_or_mismatched_prompts_store_nothing(self, answers):
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("getpass.getpass", side_effect=answers),
        ):
            with pytest.raises(ValidationError):
                await _handlers().set_password(_args())

        assert cred.load_credential() is None

    @pytest.mark.asyncio
    async def test_non_interactive_input_is_refused_without_generate(self):
        with patch("sys.stdin.isatty", return_value=False):
            with pytest.raises(ValidationError):
                await _handlers().set_password(_args())

    @pytest.mark.asyncio
    async def test_password_never_reaches_the_logs(self, caplog):
        with caplog.at_level(logging.DEBUG):
            with (
                patch("sys.stdin.isatty", return_value=True),
                patch(
                    "getpass.getpass", side_effect=["secret-passphrase-1", "secret-passphrase-1"]
                ),
            ):
                await _handlers().set_password(_args())

        assert "secret-passphrase-1" not in caplog.text

    @pytest.mark.asyncio
    async def test_memory_only_credentials_cannot_be_changed_from_the_cli(self):
        with pytest.raises(ConfigurationError, match="Restart the server"):
            await _handlers(persist=False).set_password(_args(generate=True))

    def test_parser_and_registry_know_the_command(self):
        parser, _ = build_parser()
        namespace = parser.parse_args(["auth", "set-password", "--generate"])
        build_registry()

        assert (namespace.resource, namespace.action, namespace.generate) == (
            "auth",
            "set-password",
            True,
        )
        assert lookup("auth", "set-password") is not None

    def test_password_is_not_an_argument(self):
        parser, _ = build_parser()

        with pytest.raises(SystemExit):
            parser.parse_args(["auth", "set-password", "--password", "x"])


class TestFirstStartProvisioning:
    def test_hands_the_password_over_in_a_private_file_and_never_prints_it(
        self, capsys, caplog, _config_dir
    ):
        with caplog.at_level(logging.DEBUG):
            _provision_admin_credential(_server_config(enabled=True))
            _provision_admin_credential(_server_config(enabled=True))

        output = capsys.readouterr()
        password_file = _config_dir / "admin_password.txt"
        password = password_file.read_text().strip()
        assert output.err.count(str(password_file)) == 1 and output.out == ""
        assert password not in output.err + caplog.text
        assert stat.S_IMODE(password_file.stat().st_mode) == 0o600
        assert (_config_dir / "admin_credential.json").exists()

    def test_login_disabled_prints_and_creates_nothing(self, capsys, _config_dir):
        _provision_admin_credential(_server_config(enabled=False))

        assert capsys.readouterr().err == ""
        assert list(_config_dir.iterdir()) == []

    def test_a_config_object_without_real_settings_creates_nothing(self, _config_dir):
        _provision_admin_credential(MagicMock())

        assert list(_config_dir.iterdir()) == []
