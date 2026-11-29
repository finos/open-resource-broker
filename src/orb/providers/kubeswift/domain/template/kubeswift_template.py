"""KubeSwift template: a ``K8sTemplate`` with typed ``SwiftSandbox`` fields.

The per-template settings of a KubeSwift sandbox (pool, CPU, memory, network
mode, GPU, scratch disk, model, timeouts) are typed fields here, each mapped
onto one ``SwiftSandbox`` spec field.  Inherited Kubernetes fields that mean
the same thing for a sandbox are reused (``machine_image``, ``namespace``,
``node_selector``, ``image_pull_secret``, ``env``, ``command``, ``args``,
``security_context``); the pod-only ones are refused by the validator.

Field values arrive either top-level or inside ``provider_config`` (the
``TemplateDTO`` round-trip); :meth:`KubeSwiftTemplate._promote_kubeswift_fields`
lifts the latter, as ``K8sTemplate`` does for its own fields.
"""

from __future__ import annotations

import re
from typing import Any, ClassVar, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.k8s.utilities.dns_names import (
    DNS_1123_SUBDOMAIN_MAX_LEN,
    DNS_1123_SUBDOMAIN_REGEX,
)
from orb.providers.kubeswift.configuration.config import PROVIDER_TYPE

#: ``SwiftSandbox.spec.network.mode`` values.
NetworkMode = Literal["restricted", "open", "none", "proxied", "brokered"]

# Kubernetes resource quantity ("512Mi", "2Gi", "1.5G").
_QUANTITY = re.compile(r"^[+-]?(\d+(\.\d+)?|\.\d+)([eE][+-]?\d+)?([numµ]|[kKMGTPE]i?)?$")
# Go duration as accepted by metav1.Duration ("30m", "1h30m", "90s").
_DURATION = re.compile(r"^(\d+(\.\d+)?(ns|us|µs|ms|s|m|h))+$")


def _check_name(value: Optional[str], what: str) -> Optional[str]:
    if value is None:
        return value
    if len(value) > DNS_1123_SUBDOMAIN_MAX_LEN or not DNS_1123_SUBDOMAIN_REGEX.match(value):
        raise ValueError(f"{what} {value!r} is not a valid Kubernetes object name")
    return value


def _check_quantity(value: Optional[str], what: str) -> Optional[str]:
    if value is not None and not _QUANTITY.match(value):
        raise ValueError(f"{what} {value!r} is not a Kubernetes quantity (e.g. 512Mi, 2Gi)")
    return value


class _Strict(BaseModel):
    """Sub-models accept camelCase or snake_case keys and refuse unknown ones."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class KubeSwiftGPUResourceClaim(_Strict):
    """``spec.gpuResourceClaim``: a GPU through Dynamic Resource Allocation."""

    resource_claim_name: Optional[str] = Field(default=None, alias="resourceClaimName")
    resource_claim_template_name: Optional[str] = Field(
        default=None, alias="resourceClaimTemplateName"
    )
    request_name: Optional[str] = Field(default=None, alias="requestName")
    # A GPU sandbox is a Cloud Hypervisor microVM: PCIe tier only.
    tier: Literal["pcie"] = "pcie"

    @model_validator(mode="after")
    def _one_claim(self) -> KubeSwiftGPUResourceClaim:
        if bool(self.resource_claim_name) == bool(self.resource_claim_template_name):
            raise ValueError(
                "gpu_resource_claim needs exactly one of resource_claim_name "
                "or resource_claim_template_name"
            )
        _check_name(self.resource_claim_name, "resource_claim_name")
        _check_name(self.resource_claim_template_name, "resource_claim_template_name")
        return self


class KubeSwiftBlankDisk(_Strict):
    """A new, empty PVC for the scratch disk."""

    size: str
    storage_class_name: Optional[str] = Field(default=None, alias="storageClassName")
    volume_mode: Literal["Block", "Filesystem"] = Field(default="Block", alias="volumeMode")

    @field_validator("size")
    @classmethod
    def _size(cls, value: str) -> str:
        return _check_quantity(value, "scratch_disk.blank.size") or value


class KubeSwiftScratchDisk(_Strict):
    """``spec.scratchDisk``: a blank PVC, or an existing one by name."""

    blank: Optional[KubeSwiftBlankDisk] = None
    pvc_ref: Optional[str] = Field(default=None, alias="pvcRef")

    @model_validator(mode="after")
    def _one_source(self) -> KubeSwiftScratchDisk:
        if (self.blank is None) == (self.pvc_ref is None):
            raise ValueError("scratch_disk needs exactly one of blank or pvc_ref")
        _check_name(self.pvc_ref, "scratch_disk.pvc_ref")
        return self


class KubeSwiftModel(_Strict):
    """``spec.model``: an OCI model artifact mounted read-only in the guest."""

    image_ref: str = Field(alias="imageRef")
    mount_path: Optional[str] = Field(default=None, alias="mountPath")

    @field_validator("mount_path")
    @classmethod
    def _absolute(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.startswith("/"):
            raise ValueError(f"model.mount_path {value!r} must be an absolute path")
        return value


#: Typed KubeSwift fields, also accepted inside ``provider_config``.
KUBESWIFT_FIELDS: tuple[str, ...] = (
    "pool",
    "cpu",
    "memory",
    "network_mode",
    "gpu_profile",
    "gpu_resource_claim",
    "scratch_disk",
    "model",
    "timeout",
    "ttl",
    "working_dir",
)


class KubeSwiftTemplate(K8sTemplate):
    """An ORB template whose machines are KubeSwift ``SwiftSandbox`` microVMs."""

    DEFAULT_PROVIDER_TYPE: ClassVar[str] = PROVIDER_TYPE

    pool: Optional[str] = Field(
        default=None,
        description="SwiftSandboxPool to check machines out of (spec.poolRef); empty boots cold.",
    )
    cpu: Optional[int] = Field(default=None, ge=1, description="vCPUs (spec.cpu, cold boot).")
    memory: Optional[str] = Field(
        default=None, description="Guest memory (spec.memory, cold boot)."
    )
    network_mode: Optional[NetworkMode] = Field(
        default=None, description="spec.network.mode (cold boot; default restricted)."
    )
    gpu_profile: Optional[str] = Field(
        default=None, description="SwiftGPUProfile name (spec.gpuProfileRef)."
    )
    gpu_resource_claim: Optional[KubeSwiftGPUResourceClaim] = None
    scratch_disk: Optional[KubeSwiftScratchDisk] = None
    model: Optional[KubeSwiftModel] = None
    timeout: Optional[str] = Field(
        default=None, description="Workload time limit, a Go duration (spec.timeout)."
    )
    ttl: Optional[str] = Field(
        default=None, description="Lifetime after completion, a Go duration (spec.ttl)."
    )
    working_dir: Optional[str] = Field(default=None, description="spec.workingDir.")

    @model_validator(mode="before")
    @classmethod
    def _promote_kubeswift_fields(cls, data: Any) -> Any:
        """Lift KubeSwift fields from ``provider_config`` onto the typed fields when unset."""
        if not isinstance(data, dict):
            return data
        provider_config = data.get("provider_config")
        if not isinstance(provider_config, dict):
            return data
        promoted = dict(data)
        for name in KUBESWIFT_FIELDS:
            if promoted.get(name) is None and provider_config.get(name) is not None:
                promoted[name] = provider_config[name]
        return promoted

    @field_validator("pool", "gpu_profile")
    @classmethod
    def _names(cls, value: Optional[str], info: Any) -> Optional[str]:
        return _check_name(value, info.field_name)

    @field_validator("memory")
    @classmethod
    def _memory(cls, value: Optional[str]) -> Optional[str]:
        return _check_quantity(value, "memory")

    @field_validator("timeout", "ttl")
    @classmethod
    def _duration(cls, value: Optional[str], info: Any) -> Optional[str]:
        if value is not None and not _DURATION.match(value):
            raise ValueError(f"{info.field_name} {value!r} is not a duration (e.g. 90s, 30m, 1h)")
        return value

    @field_validator("working_dir")
    @classmethod
    def _working_dir(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.startswith("/"):
            raise ValueError(f"working_dir {value!r} must be an absolute path")
        return value


__all__ = [
    "KUBESWIFT_FIELDS",
    "KubeSwiftBlankDisk",
    "KubeSwiftGPUResourceClaim",
    "KubeSwiftModel",
    "KubeSwiftScratchDisk",
    "KubeSwiftTemplate",
    "NetworkMode",
]
