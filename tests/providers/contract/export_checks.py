"""Registration-export checks shared by the provider conformance suites."""

from __future__ import annotations

import inspect

from orb.providers.registry.provider_registry import ProviderRegistry


def check_config_factory(registry: ProviderRegistry, provider: str) -> None:
    assert callable(registry.get_config_factory(provider))


def check_strategy_factory(registry: ProviderRegistry, provider: str) -> None:
    assert callable(registry._get_type_registration(provider).strategy_factory)


def check_strategy_class_is_concrete(registry: ProviderRegistry, provider: str) -> None:
    strategy_class = registry._get_type_registration(provider).strategy_class
    assert inspect.isclass(strategy_class)
    assert not inspect.isabstract(strategy_class), sorted(
        getattr(strategy_class, "__abstractmethods__", ())
    )
    assert callable(getattr(strategy_class, "get_capabilities", None))


def check_validator_factory(registry: ProviderRegistry, provider: str) -> None:
    assert callable(registry._get_type_registration(provider).validator_factory)
