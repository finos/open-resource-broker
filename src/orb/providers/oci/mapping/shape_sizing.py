"""Select OCI template fields before launch coercion or capacity validation."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class ShapeSizing:
    """Selected launch fields before numeric coercion or capacity validation."""

    shape: Any
    shape_config: Any
    ocpus: Any
    memory_gbs: Any
    ambiguous: bool


class OCITemplateFields:
    """Read OCI fields in the launch mapper's source and alias order."""

    def __init__(self, template: Mapping[str, Any]) -> None:
        """Combine provider configuration and deployment overrides."""
        self.template = template
        provider = template.get("provider_config")
        config = template.get("configuration")
        self.provider_config = provider if isinstance(provider, dict) else {}
        self.configuration = {
            **self.provider_config,
            **(config if isinstance(config, dict) else {}),
        }

    @property
    def metadata(self) -> Mapping[str, Any]:
        """Read legacy template metadata as the lowest-priority source."""
        metadata = self.template.get("metadata")
        return MappingProxyType(metadata if isinstance(metadata, dict) else {})

    def get(self, *aliases: str) -> Any:
        """Return the first non-null alias from the highest-priority source."""
        for source in (self.template, self.configuration, self.metadata):
            for key in aliases:
                value = source.get(key)
                if value is not None:
                    return value
        return None

    def sizing(self) -> ShapeSizing:
        """Select the shape and effective OCPU and memory inputs for launch or reporting."""
        explicit = self.get("shape", "machine_type", "instance_type", "instanceType")
        types = self.get("machine_types")
        types = types if isinstance(types, dict) else {}
        raw_config = self.get("shape_config", "shapeConfig")
        config = raw_config if isinstance(raw_config, dict) else {}
        ocpus = self.get("ocpus", "ocpu", "shape_ocpus")
        memory = self.get("memory_gbs", "memoryInGBs", "memory_gb", "memory")
        return ShapeSizing(
            shape=explicit or next(iter(types), None),
            shape_config=raw_config,
            ocpus=ocpus if ocpus is not None else config.get("ocpus", config.get("OCPUs")),
            memory_gbs=memory
            if memory is not None
            else config.get("memoryInGBs", config.get("memory_gbs")),
            ambiguous=not explicit and len(types) > 1,
        )
