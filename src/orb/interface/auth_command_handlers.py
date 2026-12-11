"""CLI handlers for the ``orb auth`` commands."""

from __future__ import annotations

import getpass
import secrets
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from orb.domain.base.exceptions import ConfigurationError, ValidationError
from orb.infrastructure.auth import admin_credential
from orb.infrastructure.error.decorators import handle_interface_exceptions

if TYPE_CHECKING:
    from orb.config.managers.configuration_manager import ConfigurationManager

_MIN_PASSWORD_LENGTH = 12


class AuthHandlers:
    """The ``orb auth`` commands."""

    def __init__(self, *, config_manager_provider: Callable[[], ConfigurationManager]) -> None:
        self._config_manager_provider = config_manager_provider

    def _local_login_config(self) -> Any:
        from orb.config.schemas.server_schema import ServerConfig

        return (
            self._config_manager_provider().get_typed_with_defaults(ServerConfig).auth.local_login
        )

    @handle_interface_exceptions(context="auth_set_password", interface_type="cli")
    async def set_password(self, args: Any) -> dict[str, Any]:
        """Replace the admin password and the session key, ending all sessions.

        The password never appears in the result or in logs; a generated one is
        printed once to stderr.
        """
        if not self._local_login_config().persist_credential:
            raise ConfigurationError(
                "auth.local_login.persist_credential is false, so the password is generated "
                "again at every server start. Restart the server to get a new one."
            )

        generate = bool(getattr(args, "generate", False))
        if generate:
            password = secrets.token_urlsafe(18)
        else:
            if not sys.stdin.isatty():
                raise ValidationError(
                    "Refusing to read a password from a non-interactive input; "
                    "run this in a terminal or use --generate."
                )
            password = getpass.getpass("New admin password: ")
            if len(password) < _MIN_PASSWORD_LENGTH:
                raise ValidationError(
                    f"The password must be at least {_MIN_PASSWORD_LENGTH} characters."
                )
            if getpass.getpass("Repeat the password: ") != password:
                raise ValidationError("The passwords do not match.")

        admin_credential.write_credential(admin_credential.hash_password(password))
        result = {
            "status": "updated",
            "credential_file": str(admin_credential.credential_path()),
            "note": "Running servers end existing sessions on their next request.",
        }
        if generate:
            result["password_file"] = str(admin_credential.write_password_handoff(password))
        return result
