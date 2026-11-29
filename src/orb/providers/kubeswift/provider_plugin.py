"""KubeSwift provider plugin (``orb.providers`` entry point ``kubeswift``).

Accessors import lazily so this module loads without the Kubernetes SDK.
"""

from __future__ import annotations

import functools
from typing import Any, Optional

from orb.providers.base.provider_plugin import ProviderPlugin

PROVIDER_TYPE = "kubeswift"


class KubeSwiftPlugin(ProviderPlugin):
    """:class:`ProviderPlugin` for KubeSwift ``SwiftSandbox`` microVMs."""

    provider_name = PROVIDER_TYPE

    def strategy_factory(self) -> Any:
        from orb.providers.k8s.registration import create_k8s_strategy
        from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig
        from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy

        return functools.partial(
            create_k8s_strategy,
            strategy_class=KubeSwiftStrategy,
            config_class=KubeSwiftProviderConfig,
        )

    def config_factory(self) -> Any:
        from orb.providers.kubeswift.registration import create_kubeswift_config

        return create_kubeswift_config

    def validator_factory(self) -> Optional[Any]:
        from orb.providers.kubeswift.validation.template_validator import (
            create_kubeswift_validator,
        )

        return create_kubeswift_validator

    def strategy_class(self) -> Optional[type]:
        try:
            from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy

            return KubeSwiftStrategy
        except ImportError:
            return None

    def default_api(self) -> Optional[str]:
        return "KubeSwiftSandbox"

    def display_name(self) -> Optional[str]:
        return "KubeSwift"

    def provider_settings_class(self) -> Optional[type]:
        try:
            from orb.providers.kubeswift.configuration.config import KubeSwiftProviderConfig

            return KubeSwiftProviderConfig
        except ImportError:
            return None

    def template_dto_config(self) -> Any:
        try:
            from orb.providers.kubeswift.domain.template.kubeswift_template_dto_config import (
                KubeSwiftTemplateDTOConfig,
            )

            return KubeSwiftTemplateDTOConfig
        except ImportError:
            return None

    def template_class(self) -> Optional[type]:
        try:
            from orb.providers.kubeswift.domain.template.kubeswift_template import (
                KubeSwiftTemplate,
            )

            return KubeSwiftTemplate
        except ImportError:
            return None

    def cli_spec(self) -> Any:
        from orb.providers.kubeswift.cli.kubeswift_cli_spec import KubeSwiftCLISpec

        return KubeSwiftCLISpec()

    def field_mapping(self) -> Any:
        try:
            # The HostFactory field mapping is the Kubernetes provider's: the
            # generic template fields map the same way.
            from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping

            return K8sFieldMapping()
        except ImportError:
            return None

    def defaults_loader(self) -> Any:
        from orb.providers.kubeswift.defaults_loader import KubeSwiftDefaultsLoader

        return KubeSwiftDefaultsLoader()

    def template_example_generator(self, container: Any) -> Any:
        try:
            from orb.providers.k8s.adapters.template_example_generator_adapter import (
                KubernetesTemplateExampleGeneratorAdapter,
            )
            from orb.providers.kubeswift.strategy.kubeswift_strategy import KubeSwiftStrategy

            return KubernetesTemplateExampleGeneratorAdapter(strategy_class=KubeSwiftStrategy)
        except ImportError:
            return None


__all__ = ["KubeSwiftPlugin"]
