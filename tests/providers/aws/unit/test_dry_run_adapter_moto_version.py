"""_get_moto_version degrades to "unknown" when moto exposes no __version__."""

import sys
import types

from orb.providers.aws.infrastructure.dry_run_adapter import _get_moto_version


def test_moto_without_version_returns_unknown(monkeypatch):
    monkeypatch.setitem(sys.modules, "moto", types.ModuleType("moto"))
    assert _get_moto_version() == "unknown"
