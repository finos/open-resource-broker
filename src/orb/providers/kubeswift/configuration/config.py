"""Configuration for the KubeSwift provider.

A KubeSwift provider instance is a Kubernetes provider instance with its own
type name, environment prefix and label prefix, so nothing it creates matches
the Kubernetes provider's labels when both run against one cluster.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import SettingsConfigDict

from orb.providers.k8s.configuration.config import K8sProviderConfig

PROVIDER_TYPE = "kubeswift"

#: Label prefix for objects this provider creates.  Distinct from the
#: Kubernetes provider's ``orb.io`` so neither provider's request lookups,
#: cancel or cleanup ever match the other's objects.
DEFAULT_LABEL_PREFIX = "kubeswift.orb.io"


class KubeSwiftProviderConfig(K8sProviderConfig):
    """Settings for one KubeSwift provider instance (environment prefix ``ORB_KUBESWIFT_``)."""

    model_config = SettingsConfigDict(  # type: ignore[assignment]  # narrows the parent's settings
        env_prefix="ORB_KUBESWIFT_",
        case_sensitive=False,
        populate_by_name=True,
        env_nested_delimiter="__",
        extra="forbid",
    )

    provider_type: str = PROVIDER_TYPE
    label_prefix: str = Field(
        DEFAULT_LABEL_PREFIX,
        description="DNS-subdomain prefix for ORB labels on the SwiftSandboxes it creates.",
    )


__all__ = ["DEFAULT_LABEL_PREFIX", "PROVIDER_TYPE", "KubeSwiftProviderConfig"]
