"""KubeSwift implementation of ``FieldMappingPort`` for the HostFactory scheduler.

A KubeSwift template is a Kubernetes template plus the typed ``SwiftSandbox``
fields, so this adapter is the Kubernetes one plus those fields.  They need an
entry even when both spellings are the same (``pool``, ``cpu``): template
generation writes mapped fields only, so one without an entry is left out of the
generated file.

``userDataScript`` is left out: a ``SwiftSandbox`` has no cloud-init, so the
template validator refuses ``machine_bootstrap``.
"""

from __future__ import annotations

from orb.infrastructure.scheduler.hostfactory.field_mapping_port import FieldMappingPort
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping


class KubeSwiftFieldMapping(K8sFieldMapping):
    """Kubernetes field mapping extended with the ``SwiftSandbox`` template fields."""

    # HF field -> internal field; one entry per name in ``KUBESWIFT_FIELDS``.
    _KUBESWIFT_MAPPINGS: dict[str, str] = {
        "pool": "pool",
        "cpu": "cpu",
        "memory": "memory",
        "networkMode": "network_mode",
        "gpuProfile": "gpu_profile",
        "gpuResourceClaim": "gpu_resource_claim",
        "scratchDisk": "scratch_disk",
        "model": "model",
        "timeout": "timeout",
        "ttl": "ttl",
        "workingDir": "working_dir",
    }

    def __init__(self) -> None:
        super().__init__(map_user_data_script=False)

    def get_mappings(self) -> dict[str, str]:
        """Return the Kubernetes entries plus the KubeSwift ones."""
        return {**super().get_mappings(), **self._KUBESWIFT_MAPPINGS}


# Verify the class satisfies the protocol at import time.
_: FieldMappingPort = KubeSwiftFieldMapping()
