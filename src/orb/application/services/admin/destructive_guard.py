"""Config and environment checks shared by every destructive admin entry point."""

from __future__ import annotations

from typing import Optional

from orb.domain.base.ports.config_value_port import ConfigValuePort

PRODUCTION_ENVIRONMENT = "production"


def destructive_admin_denial(config_port: Optional[ConfigValuePort]) -> Optional[tuple[str, str]]:
    """``(code, message)`` when destructive admin actions are not allowed, else ``None``.

    Requires ``allow_destructive_admin`` to be true and the environment not to be
    production. Config is read on every call, and an unreadable config denies.
    """
    try:
        if config_port is None:
            raise RuntimeError("no configuration")
        allow = bool(config_port.get_configuration_value("allow_destructive_admin", False))
        environment = str(
            config_port.get_configuration_value("environment", PRODUCTION_ENVIRONMENT)
        ).lower()
    except Exception:
        allow, environment = False, PRODUCTION_ENVIRONMENT

    if environment == PRODUCTION_ENVIRONMENT:
        return (
            "PRODUCTION_ENVIRONMENT",
            "Destructive admin actions are never permitted in production environments.",
        )
    if not allow:
        return (
            "DESTRUCTIVE_ADMIN_DISABLED",
            "Destructive admin actions are disabled. "
            "Set allow_destructive_admin=true in the application config to enable.",
        )
    return None
