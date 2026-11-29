"""KubeSwift provider strategy: the Kubernetes strategy with sandbox handlers.

Overrides only what differs from the Kubernetes provider (see the
"Building a provider type on the Kubernetes provider" section of the
Kubernetes plugin guide): type name, config, defaults, handler table,
template class, capabilities, cancel kinds and health check name.  None of
the pod-based background services run: they read pods and nodes, and a
KubeSwift provider needs no pod permissions.
"""

from __future__ import annotations

from typing import ClassVar

from orb.providers.k8s.services.instance_operation_service import CancelKind
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy
from orb.providers.kubeswift.configuration.config import PROVIDER_TYPE, KubeSwiftProviderConfig
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.handlers import PROVIDER_API, SANDBOX_KIND
from orb.providers.kubeswift.handlers.sandbox_handler import (
    KubeSwiftSandboxHandler,
    delete_sandbox,
    list_sandbox_names,
)
from orb.providers.kubeswift.services.capability_service import KubeSwiftCapabilityService


class KubeSwiftStrategy(K8sProviderStrategy):
    """``SwiftSandbox`` microVMs as ORB machines."""

    _PROVIDER_TYPE: ClassVar[str] = PROVIDER_TYPE
    _CONFIG_CLASS = KubeSwiftProviderConfig
    _DEFAULTS_RESOURCE: ClassVar[tuple[str, str]] = (
        "orb.providers.kubeswift.config",
        "kubeswift_defaults.json",
    )
    _DEFAULT_API: ClassVar[str] = PROVIDER_API
    _API_ALIASES: ClassVar[dict[str, str]] = {PROVIDER_API.lower(): PROVIDER_API}
    _HANDLER_CLASSES = {PROVIDER_API: KubeSwiftSandboxHandler}
    _TEMPLATE_CLASS = KubeSwiftTemplate
    _CAPABILITY_SERVICE_CLASS = KubeSwiftCapabilityService
    _DAEMON_SERVICES: ClassVar[frozenset[str]] = frozenset()
    _CANCEL_KINDS = (CancelKind(SANDBOX_KIND, list_sandbox_names, delete_sandbox),)
    _RESOURCE_NAME_KEYS: ClassVar[tuple[str, ...]] = ()
    _HEALTH_CHECK_NAME: ClassVar[str] = "kubeswift_api"

    def get_supported_apis(self) -> list[str]:
        """Return the provider APIs of this type: the handler table's keys."""
        return list(self._HANDLER_CLASSES)


__all__ = ["KubeSwiftStrategy"]
