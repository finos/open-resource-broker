"""ConfigurationPort is a deprecated composite of five narrow ports."""

import inspect
import warnings

import pytest

from orb.domain.base.ports import (
    ConfigLifecyclePort,
    ConfigPathsPort,
    ConfigSectionsPort,
    ConfigurationPort,
    ConfigValuePort,
    ProviderConfigPort,
)
from orb.infrastructure.adapters.configuration_adapter import ConfigurationAdapter

NARROW_PORTS = (
    ProviderConfigPort,
    ConfigSectionsPort,
    ConfigPathsPort,
    ConfigValuePort,
    ConfigLifecyclePort,
)

# Abstract surface of ConfigurationPort before the split; must not drift.
PRE_SPLIT_ABSTRACT = frozenset(
    {
        "get_provider_config",
        "get_provider_instance_config",
        "get_naming_config",
        "get_request_config",
        "get_template_config",
        "get_storage_config",
        "get_cache_dir",
        "get_work_dir",
        "get_config_dir",
        "get_log_dir",
        "get_package_info",
        "get_events_config",
        "get_logging_config",
        "get_metrics_config",
        "get_configuration_sources",
        "set_configuration_value",
        "get_resource_prefix",
        "get_config_file_path",
        "get_configuration_value",
    }
)


def _public_names(cls: type) -> set[str]:
    return {n for n in dir(cls) if not n.startswith("_")}


@pytest.mark.unit
def test_composite_surface_is_union_of_narrow_ports() -> None:
    union: set[str] = set()
    for port in NARROW_PORTS:
        union |= _public_names(port)
    assert _public_names(ConfigurationPort) == union


@pytest.mark.unit
def test_narrow_ports_do_not_overlap() -> None:
    seen: set[str] = set()
    for port in NARROW_PORTS:
        names = _public_names(port)
        assert not names & seen, f"{port.__name__} repeats {names & seen}"
        seen |= names


@pytest.mark.unit
def test_abstract_surface_is_unchanged() -> None:
    assert set(ConfigurationPort.__abstractmethods__) == PRE_SPLIT_ABSTRACT


@pytest.mark.unit
def test_get_typed_with_defaults_signature_is_unchanged() -> None:
    sig = inspect.signature(ConfigurationPort.get_typed_with_defaults)
    assert list(sig.parameters) == ["self", "key", "expected_type", "default"]


@pytest.mark.unit
@pytest.mark.parametrize("port", NARROW_PORTS)
def test_adapter_satisfies_each_narrow_port(port: type) -> None:
    assert issubclass(ConfigurationAdapter, port)


@pytest.mark.unit
def test_active_providers_default_on_provider_port() -> None:
    assert ProviderConfigPort.get_active_providers.__qualname__.startswith("ProviderConfigPort")


@pytest.mark.unit
@pytest.mark.parametrize("port", NARROW_PORTS)
def test_container_resolves_narrow_port_to_composite_singleton(port: type) -> None:
    from unittest.mock import MagicMock

    from orb.bootstrap.port_registrations import register_port_adapters
    from orb.infrastructure.di.container import DIContainer

    container = DIContainer()
    register_port_adapters(container)
    marker = MagicMock(spec=ConfigurationPort)
    container.register_singleton(ConfigurationPort, lambda c: marker)
    assert container.get(port) is marker
    assert container.get(ConfigurationPort) is marker


@pytest.mark.unit
def test_required_ports_still_validate_with_aliases() -> None:
    from orb.bootstrap.port_registrations import register_port_adapters
    from orb.infrastructure.di.container import DIContainer

    container = DIContainer()
    register_port_adapters(container)
    assert ConfigurationPort not in container.validate_required_ports([ConfigurationPort])


@pytest.mark.unit
def test_subclass_outside_orb_warns_at_class_statement() -> None:
    with pytest.warns(DeprecationWarning, match="ConfigurationPort is deprecated") as caught:
        # class statement is the next line: the warning must point here
        line = inspect.currentframe().f_lineno + 2  # type: ignore[union-attr]

        class _Outside(ConfigurationPort):  # pragma: no cover - never instantiated
            pass

    warning = caught[0]
    assert warning.filename == __file__
    assert warning.lineno == line
    for name in ("ProviderConfigPort", "ConfigSectionsPort", "ConfigLifecyclePort"):
        assert name in str(warning.message)


@pytest.mark.unit
def test_in_tree_subclass_is_silent() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        namespace = {"__name__": "orb.fake_module", "ConfigurationPort": ConfigurationPort}
        exec("class _Inside(ConfigurationPort):\n    pass\n", namespace)  # noqa: S102
        # the real in-tree adapter is defined at import time under an orb.* module
        assert ConfigurationAdapter.__module__.startswith("orb.")
