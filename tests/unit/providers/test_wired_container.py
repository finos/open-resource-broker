"""Provider strategies resolve their ports from the container that wired the registry."""

from __future__ import annotations

import gc
from unittest.mock import MagicMock, patch

import pytest

from orb.domain.base.ports import ConsolePort, ProviderConfigPort
from orb.infrastructure.di.container import (
    DIContainer,
    create_container,
    is_container_ready,
    reset_container,
)
from orb.providers.registry import ProviderRegistry, get_provider_registry, resolve_container


@pytest.fixture
def registry():
    reg = get_provider_registry()
    saved = reg._container_ref
    reg._container_ref = None
    yield reg
    reg._container_ref = saved


def _container_with(service_type, instance) -> DIContainer:
    container = DIContainer()
    container.register_instance(service_type, instance)
    return container


@pytest.mark.unit
class TestResolveContainer:
    def test_returns_the_wired_container(self, registry):
        wired = _container_with(ConsolePort, MagicMock())
        registry.container = wired

        assert resolve_container() is wired
        assert not is_container_ready()

    def test_an_unwired_registry_falls_back_to_the_singleton(self, registry):
        # Lock: direct callers that never built a registry-wiring container keep working.
        assert registry.container is None

        assert resolve_container() is resolve_container()
        assert is_container_ready()

    def test_a_cleared_container_is_ignored_after_reset(self, registry):
        wired = _container_with(ConsolePort, MagicMock())
        registry.container = wired
        wired.clear()

        resolved = resolve_container()

        assert resolved is not wired
        assert is_container_ready()

    def test_wire_then_reset_resolves_the_fresh_singleton(self, registry):
        from orb.infrastructure.di.container import get_container

        old = get_container()
        registry.container = old
        reset_container()

        fresh = resolve_container()

        assert fresh is not old
        assert fresh is get_container()

    def test_a_refilled_container_is_used_again(self, registry):
        wired = _container_with(ConsolePort, MagicMock())
        registry.container = wired
        wired.clear()
        assert resolve_container() is not wired

        wired.register_instance(ConsolePort, MagicMock())

        assert resolve_container() is wired

    def test_the_registry_does_not_keep_a_container_alive(self, registry):
        registry.container = _container_with(ConsolePort, MagicMock())
        gc.collect()

        assert registry.container is None

    def test_an_independent_registry_starts_unwired(self):
        assert ProviderRegistry().container is None


@pytest.mark.unit
class TestStrategiesUseTheWiredContainer:
    def test_aws_config_ports_come_from_the_wired_container(self, registry):
        from orb.domain.base.ports import ConfigPathsPort, ConfigSectionsPort, ConfigValuePort
        from orb.providers.aws.config_ports import resolve_aws_config_ports

        wired = DIContainer()
        markers = {
            port: MagicMock()
            for port in (ProviderConfigPort, ConfigSectionsPort, ConfigPathsPort, ConfigValuePort)
        }
        for port, marker in markers.items():
            wired.register_instance(port, marker)
        registry.container = wired

        ports = resolve_aws_config_ports(MagicMock())

        assert ports.provider_config is markers[ProviderConfigPort]
        assert ports.sections is markers[ConfigSectionsPort]
        assert ports.paths is markers[ConfigPathsPort]
        assert ports.value is markers[ConfigValuePort]
        assert not is_container_ready()

    def test_creating_an_aws_strategy_does_not_build_the_singleton(self, registry):
        from orb.providers.aws.registration import create_aws_strategy

        container = create_container()
        registry.container = container
        with patch(
            "orb.providers.aws.strategy.aws_provider_strategy.AWSProviderStrategy.initialize",
            return_value=True,
        ):
            create_aws_strategy({"region": "us-east-1", "profile": "default"})

        assert not is_container_ready()

    def test_creating_a_k8s_strategy_does_not_build_the_singleton(self, registry):
        from orb.providers.k8s.registration import create_k8s_strategy

        container = create_container()
        registry.container = container
        with patch(
            "orb.providers.k8s.strategy.k8s_provider_strategy.K8sProviderStrategy.initialize",
            return_value=True,
        ):
            create_k8s_strategy({"context": "kind-test"})

        assert not is_container_ready()
