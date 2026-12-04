"""Plugin instances recorded by entry-point discovery, and the lookup the bootstrap steps use.

A plugin with no ``orb.providers.<name>.registration`` module is bootstrapped
from its instance; built-in providers keep their module path and never use it.
"""

from __future__ import annotations

import importlib.util
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from orb.providers.base.provider_plugin import ProviderPlugin

_PLUGINS: dict[str, ProviderPlugin] = {}


def has_registration_module(name: str) -> bool:
    """Return True when ``orb.providers.<name>.registration`` exists.

    ``find_spec`` raises when the parent package is absent (an out-of-tree
    provider type, or a test-injected name), which means no such module.
    """
    try:
        return importlib.util.find_spec(f"orb.providers.{name}.registration") is not None
    except (ImportError, ValueError):
        return False


def registered_plugin(name: str) -> ProviderPlugin | None:
    """Return the plugin instance for ``name`` when it has no registration module."""
    return None if has_registration_module(name) else _PLUGINS.get(name)
