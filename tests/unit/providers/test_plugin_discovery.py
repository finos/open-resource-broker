"""Unit tests for the ``orb.providers`` plugin discovery mechanism.

Covers :func:`orb.providers.registration.discover_provider_plugins` -
the entry-point-driven extension point documented at
``docs/root/providers/k8s/plugin-authoring.md``.

Tests use a simulated entry-point group so we can exercise success and
failure paths without installing a real distribution.
"""

from __future__ import annotations

import importlib.metadata
from typing import Any
from unittest.mock import patch

import pytest

from orb.providers.registration import discover_provider_plugins


class _FakeEntryPoint:
    """Minimal stand-in for :class:`importlib.metadata.EntryPoint`.

    Implements just enough of the surface (``name``, ``load()``) for the
    discovery code to consume it.
    """

    def __init__(self, name: str, target: Any) -> None:
        self.name = name
        self._target = target

    def load(self) -> Any:
        if isinstance(self._target, Exception):
            raise self._target
        return self._target


def _patched_entry_points(eps: list[_FakeEntryPoint]):
    """Patch ``importlib.metadata.entry_points`` to return ``eps``.

    The patched function ignores the ``group=`` kwarg - the test driver
    is responsible for only passing entry points that belong to the
    group under test.
    """

    def _stub(group: str | None = None):
        return list(eps)

    return patch.object(importlib.metadata, "entry_points", _stub)


def test_discover_loads_callable_entry_point() -> None:
    """A well-formed entry point is loaded and invoked exactly once."""
    calls: list[str] = []

    def register() -> None:
        calls.append("registered")

    eps = [_FakeEntryPoint("fake_plugin", register)]
    with _patched_entry_points(eps):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")

    assert loaded == ["fake_plugin"]
    assert calls == ["registered"]


def test_discover_skips_non_callable_target() -> None:
    """Entry points whose target is not callable are skipped, not raised."""
    eps = [_FakeEntryPoint("bad_plugin", "not-a-callable")]
    with _patched_entry_points(eps):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")
    assert loaded == []


def test_discover_swallows_load_errors() -> None:
    """``EntryPoint.load`` raising must not propagate out of discovery."""
    eps = [_FakeEntryPoint("broken_load", ImportError("missing dep"))]
    with _patched_entry_points(eps):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")
    assert loaded == []


def test_discover_swallows_register_errors_and_continues() -> None:
    """A plugin raising during register() must not block the next plugin."""
    calls: list[str] = []

    def good() -> None:
        calls.append("good")

    def bad() -> None:
        raise RuntimeError("plugin exploded")

    eps = [
        _FakeEntryPoint("bad_plugin", bad),
        _FakeEntryPoint("good_plugin", good),
    ]
    with _patched_entry_points(eps):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")

    assert loaded == ["good_plugin"]
    assert calls == ["good"]


def test_discover_returns_empty_when_no_plugins_present() -> None:
    """No entry points in the group means no plugins loaded, no error raised."""
    with _patched_entry_points([]):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")
    assert loaded == []


def test_discover_default_group_is_orb_providers() -> None:
    """The default group is the documented ``orb.providers`` value."""
    calls: list[str] = []

    captured_group: dict[str, str] = {}

    def _stub(group: str | None = None):
        captured_group["group"] = group or ""
        return []

    with patch.object(importlib.metadata, "entry_points", _stub):
        discover_provider_plugins()

    assert captured_group["group"] == "orb.providers"
    # Sanity - the stub did not invoke any plugin.
    assert calls == []


def test_discover_invokes_plugins_in_iteration_order() -> None:
    """Plugins are loaded in entry-point iteration order."""
    order: list[str] = []

    def make(name: str):
        def fn() -> None:
            order.append(name)

        return fn

    eps = [
        _FakeEntryPoint("first", make("first")),
        _FakeEntryPoint("second", make("second")),
        _FakeEntryPoint("third", make("third")),
    ]
    with _patched_entry_points(eps):
        loaded = discover_provider_plugins(entry_point_group="orb.providers.test")

    assert loaded == ["first", "second", "third"]
    assert order == ["first", "second", "third"]


@pytest.mark.parametrize("group_name", ["orb.providers", "orb.providers.custom"])
def test_discover_passes_custom_group(group_name: str) -> None:
    """Caller-supplied group is forwarded to ``entry_points``."""
    captured: dict[str, str] = {}

    def _stub(group: str | None = None):
        captured["group"] = group or ""
        return []

    with patch.object(importlib.metadata, "entry_points", _stub):
        discover_provider_plugins(entry_point_group=group_name)

    assert captured["group"] == group_name


class _Recorded:
    provider_name = "recorded_plugin"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.initialized: list[Any] = []

    def initialize_provider(self, template_factory: Any = None, logger: Any = None) -> None:
        if self.fail:
            raise RuntimeError("settings class is broken")
        self.initialized.append((template_factory, logger))


@pytest.fixture
def clean_plugin_state():
    from orb.providers import registration as reg

    registered, plugins = list(reg._REGISTERED_PROVIDERS), dict(reg._PLUGINS)
    yield reg
    reg._REGISTERED_PROVIDERS[:] = registered
    reg._PLUGINS.clear()
    reg._PLUGINS.update(plugins)


def test_record_plugin_adds_the_name_and_the_instance_once(clean_plugin_state) -> None:
    reg = clean_plugin_state
    first, second = _Recorded(), _Recorded()

    reg.record_plugin(first)  # type: ignore[arg-type]
    reg.record_plugin(second)  # type: ignore[arg-type]

    assert reg._REGISTERED_PROVIDERS.count("recorded_plugin") == 1
    assert reg._PLUGINS["recorded_plugin"] is second


def test_a_name_with_a_registration_module_never_takes_the_plugin_branch(
    clean_plugin_state,
) -> None:
    reg = clean_plugin_state
    reg.record_plugin(_Recorded())  # type: ignore[arg-type]
    reg._PLUGINS["aws"] = _Recorded()  # type: ignore[assignment]

    assert reg.registered_plugin("aws") is None
    assert reg.registered_plugin("recorded_plugin") is reg._PLUGINS["recorded_plugin"]
    assert reg.registered_plugin("never_recorded") is None


def test_plugin_initialization_failure_is_logged_for_an_unconfigured_type(
    clean_plugin_state, caplog: pytest.LogCaptureFixture
) -> None:
    reg = clean_plugin_state
    with patch.object(reg, "_configured_provider_types", return_value=frozenset()):
        reg._initialize_plugin(_Recorded(fail=True), object(), None, {})  # type: ignore[arg-type]
    assert "settings class is broken" in caplog.text


def test_plugin_initialization_failure_fails_startup_for_a_configured_type(
    clean_plugin_state,
) -> None:
    reg = clean_plugin_state
    with patch.object(
        reg, "_configured_provider_types", return_value=frozenset({"recorded_plugin"})
    ):
        with pytest.raises(RuntimeError, match="recorded_plugin.*settings class is broken"):
            reg._initialize_plugin(_Recorded(fail=True), object(), None, {})  # type: ignore[arg-type]
