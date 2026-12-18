"""OCI template with provider-specific launch configuration."""

from typing import Any

from pydantic import Field, StrictBool, model_validator

from orb.domain.template.template_aggregate import Template
from orb.providers.oci.configuration.boot_volume import normalize_boot_volume_performance_alias
from orb.providers.oci.configuration.template_extension import OCITemplateExtensionConfig
from orb.providers.oci.scheduler.hostfactory_field_mapping import capacity_attributes


class OCITemplate(Template, OCITemplateExtensionConfig):
    """Preserve OCI fields across the template repository and scheduler."""

    provider_type: str = "oci"
    provider_api: str = "OCICompute"
    public_ip_assignment: StrictBool | None = None
    attributes: dict[str, list[str]] | None = None
    provider_data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_shape(cls, data: Any) -> Any:
        """Expose single-shape input through ORB's canonical machine_types field."""
        if not isinstance(data, dict):
            return data
        data = normalize_boot_volume_performance_alias(data)
        nested = data.pop("provider_config", None)
        if isinstance(nested, dict):
            for key in OCITemplateExtensionConfig.model_fields:
                if key == "boot_volume_vpus_per_gb":
                    # Already resolved with configuration/metadata precedence.
                    continue
                if data.get(key) is None and nested.get(key) is not None:
                    data[key] = nested[key]
        if not data.get("machine_types"):
            shape = data.get("shape") or data.get("machine_type") or data.get("instance_type")
            if shape:
                data["machine_types"] = {shape: 1}
        cls._refresh_attributes(data)
        return data

    @staticmethod
    def _refresh_attributes(data: dict[str, Any]) -> None:
        """Refresh generated sizing while retaining edits to a saved HostFactory row."""
        attributes = data.get("attributes")
        provider_data = data.get("provider_data", {})
        if not isinstance(provider_data, dict) or (
            attributes is not None and not isinstance(attributes, dict)
        ):
            return  # Leave invalid field types to model validation.
        previous = provider_data.get("oci_generated_attributes", {})
        if not isinstance(previous, dict):
            previous = {}
        authored = {
            k: v for k, v in (attributes or {}).items() if k not in previous or previous[k] != v
        }
        try:
            defaults = capacity_attributes(data)
        except ValueError:
            # Leave malformed launch sizing to the OCI validator and advertise no estimate.
            defaults = {}
        generated = {k: v for k, v in defaults.items() if k not in authored}
        data["attributes"] = {**generated, **authored} or None
        # Native storage writes the displayed attributes. Remember only values ORB
        # supplied so an operator override equal to a shape default stays explicit.
        state = dict(provider_data)
        if generated:
            state["oci_generated_attributes"] = generated
        else:
            state.pop("oci_generated_attributes", None)
        data["provider_data"] = state
