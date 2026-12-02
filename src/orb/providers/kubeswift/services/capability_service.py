"""Capabilities of the KubeSwift provider type."""

from __future__ import annotations

from orb.providers.base.strategy import ProviderCapabilities, ProviderOperationType
from orb.providers.k8s.services.capability_service import K8sCapabilityService
from orb.providers.kubeswift.handlers import PROVIDER_API


class KubeSwiftCapabilityService(K8sCapabilityService):
    """Create, terminate, cancel and status for sandboxes; no start/stop, no pod watch."""

    def _build_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider_type=self._provider_type,
            supported_operations=[
                ProviderOperationType.CREATE_INSTANCES,
                ProviderOperationType.TERMINATE_INSTANCES,
                ProviderOperationType.CANCEL_PROVISIONING,
                ProviderOperationType.GET_INSTANCE_STATUS,
                ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
                ProviderOperationType.HEALTH_CHECK,
            ],
            supported_apis=[PROVIDER_API],
            features={
                "selective_termination": True,
                "start_stop_supported": False,
                "watch_supported": False,
                "namespaces_supported": True,
            },
        )


__all__ = ["KubeSwiftCapabilityService"]
