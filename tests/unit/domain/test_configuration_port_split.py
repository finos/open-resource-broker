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


class _OnlyProviderConfig(ProviderConfigPort):
    """Implements nothing beyond ProviderConfigPort's two abstract reads."""

    def __init__(self, provider_config: object = None) -> None:
        self.provider_config = provider_config
        self.instance_lookups: list[str] = []

    def get_provider_config(self) -> object:
        return self.provider_config

    def get_provider_instance_config(self, provider_name: str) -> object:
        self.instance_lookups.append(provider_name)
        return None


@pytest.mark.unit
def test_active_providers_default_on_provider_port() -> None:
    assert "get_active_providers" not in ProviderConfigPort.__abstractmethods__
    assert _OnlyProviderConfig().get_active_providers() == []


@pytest.mark.unit
def test_stub_has_no_composite_only_surface() -> None:
    stub = _OnlyProviderConfig()
    assert not isinstance(stub, ConfigurationPort)
    assert not hasattr(stub, "get_configuration_value")


@pytest.mark.unit
def test_provider_selection_service_works_on_provider_port_only() -> None:
    from unittest.mock import MagicMock

    from orb.infrastructure.services.provider_selection_service import ProviderSelectionService

    instance = MagicMock()
    instance.name = "aws1"
    instance.type = "aws"
    instance.enabled = True
    provider_config = MagicMock()
    provider_config.get_active_providers.return_value = [instance]

    service = ProviderSelectionService(
        registry=MagicMock(), config_port=_OnlyProviderConfig(provider_config)
    )

    assert service.select_active_provider().provider_name == "aws1"


@pytest.mark.unit
def test_machine_sync_service_works_on_provider_port_only() -> None:
    import asyncio
    from unittest.mock import AsyncMock, MagicMock

    from orb.application.services.machine_sync_service import MachineSyncService

    stub = _OnlyProviderConfig()
    logger = MagicMock()
    registry_service = MagicMock()
    registry_service.execute_operation = AsyncMock(
        return_value=MagicMock(success=True, data={"instances": []}, metadata={})
    )
    request = MagicMock()
    request.provider_name = "aws1"
    request.request_type.value = "acquire"
    service = MachineSyncService(
        command_bus=MagicMock(),
        uow_factory=MagicMock(),
        config_port=stub,
        logger=logger,
        provider_registry_service=registry_service,
    )

    machines, _ = asyncio.run(service._execute_provider_fetch(request, [], MagicMock(), {}))

    assert stub.instance_lookups == ["aws1"]
    assert list(machines) == []
    logger.error.assert_not_called()


@pytest.mark.unit
def test_provider_registry_works_on_provider_port_only() -> None:
    from unittest.mock import MagicMock, patch

    from orb.providers.registry.provider_registry import ProviderRegistry

    instance = MagicMock()
    instance.name = "aws1"
    provider_config = MagicMock()
    provider_config.get_active_providers.return_value = [instance]
    registry = ProviderRegistry(config_port=_OnlyProviderConfig(provider_config))
    sentinel = object()

    with (
        patch.object(registry, "is_provider_instance_registered", return_value=True),
        patch.object(registry, "create_strategy_by_instance", return_value=sentinel) as create,
    ):
        assert registry.get_or_create_strategy("aws1") is sentinel  # pyright: ignore[reportAttributeAccessIssue]

    create.assert_called_once_with("aws1", instance)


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
    with pytest.warns(
        DeprecationWarning, match="ConfigurationPort is deprecated and will be removed in ORB 1.13"
    ) as caught:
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
