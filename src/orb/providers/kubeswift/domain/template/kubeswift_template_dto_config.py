"""KubeSwift fields on ``TemplateDTO``: the Kubernetes DTO fields plus the sandbox ones.

Registered with ``TemplateExtensionRegistry`` under ``kubeswift`` so
``TemplateDTO.from_domain`` carries the typed sandbox fields through
``provider_config`` and back onto :class:`KubeSwiftTemplate`.
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field

from orb.providers.k8s.domain.template.k8s_template_dto_config import K8sTemplateDTOConfig
from orb.providers.kubeswift.domain.template.kubeswift_template import (
    KubeSwiftGPUResourceClaim,
    KubeSwiftModel,
    KubeSwiftScratchDisk,
    NetworkMode,
)


class KubeSwiftTemplateDTOConfig(K8sTemplateDTOConfig):
    """Typed container for KubeSwift fields on :class:`TemplateDTO`."""

    pool: Optional[str] = Field(None, description="SwiftSandboxPool to check machines out of.")
    cpu: Optional[int] = Field(None, ge=1, description="vCPUs for a cold-boot sandbox.")
    memory: Optional[str] = Field(None, description="Guest memory for a cold-boot sandbox.")
    network_mode: Optional[NetworkMode] = Field(None, description="spec.network.mode.")
    gpu_profile: Optional[str] = Field(None, description="SwiftGPUProfile name.")
    gpu_resource_claim: Optional[KubeSwiftGPUResourceClaim] = None
    scratch_disk: Optional[KubeSwiftScratchDisk] = None
    model: Optional[KubeSwiftModel] = None
    timeout: Optional[str] = Field(None, description="Workload time limit (Go duration).")
    ttl: Optional[str] = Field(None, description="Lifetime after completion (Go duration).")
    working_dir: Optional[str] = Field(None, description="Working directory in the guest.")


__all__ = ["KubeSwiftTemplateDTOConfig"]
