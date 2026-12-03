"""The kubeswift provider registers like an in-tree provider and passes the startup checks."""

from __future__ import annotations

import argparse
import importlib.metadata as md
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.bootstrap import infrastructure_services
from orb.bootstrap.provider_completeness import assert_provider_registrations_complete
from orb.bootstrap.provider_services import _register_provider_utility_services
from orb.config.schemas.provider_settings_registry import ProviderSettingsRegistry
from orb.domain.template.factory import TemplateFactory
from orb.infrastructure.registry.cli_spec_registry import CLISpecRegistry
from orb.infrastructure.registry.template_example_generator_registry import (
    TemplateExampleGeneratorRegistry,
)
from orb.infrastructure.registry.template_extension_registry import TemplateExtensionRegistry
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.providers import registration as provider_registration
from orb.providers.base import provider_plugin
from orb.providers.base.strategy import ProviderOperationType
from orb.providers.k8s.cli.k8s_cli_spec import K8sCLISpec
from orb.providers.kubeswift import registration as kubeswift_registration
from orb.providers.kubeswift.cli.kubeswift_cli_spec import KubeSwiftCLISpec
from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig
from orb.providers.kubeswift.defaults_loader import KubeSwiftDefaultsLoader
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.handlers.sandbox_handler import KubeSwiftSandboxHandler
from orb.providers.kubeswift.registration import create_kubeswift_config
from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy
from orb.providers.kubeswift.validation.template_validator import template_errors
from orb.providers.registry.defaults_loader_registry import DefaultsLoaderRegistry
from tests.providers.contract.fresh_registry import freshly_registered_providers

pytestmark = pytest.mark.unit

_STORES = (
    CLISpecRegistry,
    FieldMappingRegistry,
    DefaultsLoaderRegistry,
    TemplateExampleGeneratorRegistry,
)


@contextmanager
def _bootstrapped() -> Iterator[Any]:
    """Run bootstrap's registration loops, then restore every process-wide registry."""
    saved = {
        "stores": [(cls, dict(cls._store)) for cls in _STORES],  # type: ignore[attr-defined]
        "extensions": dict(TemplateExtensionRegistry._extensions),
        "extension_instances": dict(TemplateExtensionRegistry._extension_instances),
        "settings": dict(ProviderSettingsRegistry._settings_classes),
        "registered": list(provider_registration._REGISTERED_PROVIDERS),
        "initialized": set(provider_plugin._initialized_providers),
    }
    try:
        with freshly_registered_providers() as registry:
            _register_provider_utility_services(MagicMock())
            container = MagicMock()
            infrastructure_services._register_template_services(container)
            factory_function = next(
                call.args[1]
                for call in container.register_singleton.call_args_list
                if call.args and call.args[0] is TemplateFactory
            )
            yield registry, factory_function(MagicMock())
    finally:
        for cls, store in saved["stores"]:
            cls._store.clear()  # type: ignore[attr-defined]
            cls._store.update(store)  # type: ignore[attr-defined]
        TemplateExtensionRegistry._extensions.clear()
        TemplateExtensionRegistry._extensions.update(saved["extensions"])
        TemplateExtensionRegistry._extension_instances.clear()
        TemplateExtensionRegistry._extension_instances.update(saved["extension_instances"])
        ProviderSettingsRegistry._settings_classes.clear()
        ProviderSettingsRegistry._settings_classes.update(saved["settings"])
        provider_registration._REGISTERED_PROVIDERS[:] = saved["registered"]
        provider_plugin._initialized_providers.clear()
        provider_plugin._initialized_providers.update(saved["initialized"])


def test_entry_point_is_installed() -> None:
    names = {ep.name: ep.value for ep in md.entry_points(group="orb.providers")}
    assert names["kubeswift"] == (
        "orb.providers.kubeswift.provider_plugin:KubeSwiftPlugin.register_plugin"
    )


def test_bootstrap_registers_every_satellite_and_passes_the_completeness_check() -> None:
    with _bootstrapped() as (registry, template_factory):
        assert "kubeswift" in registry.get_registered_types()
        assert_provider_registrations_complete()
        assert isinstance(CLISpecRegistry.get_or_none("kubeswift"), KubeSwiftCLISpec)
        assert FieldMappingRegistry.get_or_none("kubeswift") is not None
        assert isinstance(DefaultsLoaderRegistry.get("kubeswift"), KubeSwiftDefaultsLoader)
        assert TemplateExampleGeneratorRegistry.get_or_none("kubeswift") is not None
        assert TemplateExtensionRegistry.has_extension("kubeswift")
        assert ProviderSettingsRegistry.get_or_none("kubeswift") is KubeSwiftProviderConfig
        assert registry.get_default_api("kubeswift") == "KubeSwiftSandbox"
        registration = registry._get_type_registration("kubeswift")
        assert registration.strategy_class is KubeSwiftStrategy  # type: ignore[attr-defined]
        classes = template_factory.get_registered_template_classes()
        assert classes["kubeswift"] is KubeSwiftTemplate


def test_a_row_typed_kubeswift_is_built_as_a_kubeswift_template() -> None:
    with _bootstrapped() as (_registry, template_factory):
        template = template_factory.create_template(
            {
                "template_id": "ks",
                "provider_type": "kubeswift",
                "provider_api": "KubeSwiftSandbox",
                "machine_image": "alpine:3.20",
                "pool": "workers",
            }
        )
    assert isinstance(template, KubeSwiftTemplate)
    assert template.pool == "workers"


def test_config_has_its_own_prefixes_and_forbids_unknown_keys() -> None:
    config = create_kubeswift_config({"type": "kubeswift", "context": "c", "namespace": "ns"})
    assert isinstance(config, KubeSwiftProviderConfig)
    assert config.provider_type == "kubeswift"
    assert config.label_prefix == "kubeswift.orb.io"
    assert KubeSwiftProviderConfig.model_config.get("env_prefix") == "ORB_KUBESWIFT_"
    with pytest.raises(ValueError):
        create_kubeswift_config({"context": "c", "pool": "workers"})


def test_strategy_overrides_for_a_provider_without_pods() -> None:
    assert KubeSwiftStrategy._PROVIDER_TYPE == "kubeswift"
    assert dict(KubeSwiftStrategy._HANDLER_CLASSES) == {"KubeSwiftSandbox": KubeSwiftSandboxHandler}
    assert KubeSwiftStrategy._DAEMON_SERVICES == frozenset({"orphan_gc"})
    assert [kind.kind for kind in KubeSwiftStrategy._CANCEL_KINDS] == ["SwiftSandbox"]
    assert KubeSwiftSandboxHandler.timeout_delete_enabled is False
    assert KubeSwiftSandboxHandler.resource_ids_name_machines is True


def test_capabilities() -> None:
    strategy = KubeSwiftStrategy(
        config=KubeSwiftProviderConfig(namespace="ns"),
        logger=MagicMock(),
        kubernetes_client=MagicMock(),
    )
    capabilities = strategy.get_capabilities()
    assert capabilities.provider_type == "kubeswift"
    assert capabilities.supported_apis == ["KubeSwiftSandbox"]
    assert strategy.get_supported_apis() == ["KubeSwiftSandbox"]
    assert ProviderOperationType.START_INSTANCES not in capabilities.supported_operations
    assert ProviderOperationType.VALIDATE_TEMPLATE not in capabilities.supported_operations


def test_cli_flags_do_not_collide_with_the_kubernetes_provider() -> None:
    parser = argparse.ArgumentParser()
    K8sCLISpec().add_arguments(parser)
    KubeSwiftCLISpec().add_arguments(parser)
    args = parser.parse_args(["--kubeswift-namespace", "sb", "--kubeswift-context", "lab"])
    spec = KubeSwiftCLISpec()
    assert spec.extract_config(args) == {
        "namespace": "sb",
        "kubeconfig_path": None,
        "context": "lab",
    }
    assert spec.extract_partial_config(args) == {"namespace": "sb", "context": "lab"}
    assert spec.generate_name(args) == "kubeswift_lab_sb"


def test_cli_partial_config_and_display() -> None:
    parser = argparse.ArgumentParser()
    KubeSwiftCLISpec().add_arguments(parser)
    spec = KubeSwiftCLISpec()
    everything = parser.parse_args(
        ["--kubeswift-namespace", "sb", "--kubeswift-kubeconfig", "/k", "--kubeswift-context", "c"]
    )
    assert spec.extract_partial_config(everything) == {
        "namespace": "sb",
        "kubeconfig_path": "/k",
        "context": "c",
    }
    assert spec.extract_partial_config(parser.parse_args([])) == {}
    assert spec.validate_add(everything) == []
    assert spec.generate_name(parser.parse_args([])) == "kubeswift__default"
    assert spec.format_display({"namespace": "sb"}) == [
        ("Namespace", "sb"),
        ("Kubeconfig", "—"),
        ("Context", "—"),
    ]


def test_registering_an_instance_registers_the_type_first(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = MagicMock()
    registry.is_provider_registered.return_value = False
    monkeypatch.setattr("orb.providers.registry.get_provider_registry", lambda: registry)
    instance = MagicMock()
    instance.name = "kubeswift-lab"
    assert kubeswift_registration.register_kubeswift_provider_instance(instance) is True
    registry.register_provider.assert_called_once()
    registry.register_provider_instance.assert_called_once()
    assert "kubeswift-lab" in str(registry.register_provider_instance.call_args)


def test_a_failed_instance_registration_is_logged_and_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _broken() -> Any:
        raise RuntimeError("no registry")

    monkeypatch.setattr("orb.providers.registry.get_provider_registry", _broken)
    logger = MagicMock()
    instance = MagicMock()
    instance.name = "kubeswift-lab"
    assert kubeswift_registration.register_kubeswift_provider_instance(instance, logger) is False
    logger.error.assert_called_once()


def test_defaults_are_empty_when_the_file_cannot_be_read(monkeypatch: pytest.MonkeyPatch) -> None:
    def _missing(_package: str) -> Any:
        raise FileNotFoundError("gone")

    monkeypatch.setattr("importlib.resources.files", _missing)
    assert KubeSwiftDefaultsLoader().load_defaults() == {}


def test_defaults() -> None:
    defaults = KubeSwiftDefaultsLoader().load_defaults()["provider"]["provider_defaults"][
        "kubeswift"
    ]
    assert defaults["template_defaults"] == {"provider_api": "KubeSwiftSandbox"}
    assert set(defaults["handlers"]) == {"KubeSwiftSandbox"}


def test_example_templates_are_valid() -> None:
    examples = KubeSwiftSandboxHandler.get_example_templates()
    assert {t.template_id for t in examples} == {
        "kubeswift-sandbox-pooled",
        "kubeswift-sandbox-cold",
    }
    for template in examples:
        assert isinstance(template, KubeSwiftTemplate)
        assert template.provider_type == "kubeswift"
        assert template_errors(template) == []
