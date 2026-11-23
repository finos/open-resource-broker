"""Template-to-OCI launch payload mapping helpers."""

from __future__ import annotations

from math import isfinite
from typing import Any

from orb.providers.oci.configuration.boot_volume import (
    select_boot_volume_performance,
    validate_boot_volume_vpus_per_gb,
)
from orb.providers.oci.configuration.defined_tags import validate_defined_tags
from orb.providers.oci.configuration.instance_options import OCIInstanceOptions
from orb.providers.oci.configuration.launch_options import placement_options
from orb.providers.oci.services import OCIPricingService


class OCITemplateMapper:
    """Maps provider-agnostic template fields to OCI launch payload fields."""

    REQUIRED_FIELDS = ("template_id", "image_id", "shape", "subnet_id", "compartment_id")
    CAPACITY_TYPES = {"ondemand", "preemptible"}
    # DenseIO is Flex in fixed NVMe-backed increments, not arbitrary CPU/RAM.
    DENSE_FLEX_SIZES: dict[str, dict[float, float]] = {
        "VM.DenseIO.E4.Flex": {8: 128, 16: 256, 32: 512},
        "VM.DenseIO.E5.Flex": {ocpus: ocpus * 12 for ocpus in range(8, 49, 8)},
        "VM.DenseIO.E6.Ax.Flex": {ocpus: ocpus * 12 for ocpus in range(8, 49, 8)},
    }

    @staticmethod
    def _shape_family(shape: str | None) -> str | None:
        if not isinstance(shape, str) or not shape:
            return None
        return shape

    @staticmethod
    def _shape_form_factor(shape: str | None) -> str | None:
        if not isinstance(shape, str) or not shape:
            return None
        if shape.startswith("BM."):
            return "BM"
        if shape.startswith("VM."):
            return "VM"
        return None

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_bool(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"true", "1", "yes", "on"}:
                return True
            if normalized in {"false", "0", "no", "off", ""}:
                return False
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError("OCI boolean options must be true or false")

    @classmethod
    def normalize_template_fields(cls, template: dict[str, Any]) -> dict[str, Any]:
        configuration = template.get("configuration")
        if not isinstance(configuration, dict):
            configuration = {}
        provider_config = template.get("provider_config")
        if not isinstance(provider_config, dict):
            provider_config = {}
        configuration = {**provider_config, **configuration}
        metadata = template.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        pricing = template.get("pricing") or provider_config.get("pricing")
        if not isinstance(pricing, dict):
            pricing = {}

        def _get(*keys: str) -> Any:
            for key in keys:
                if template.get(key) is not None:
                    return template.get(key)
            for key in keys:
                if configuration.get(key) is not None:
                    return configuration.get(key)
            for key in keys:
                if metadata.get(key) is not None:
                    return metadata.get(key)
            return None

        subnet_ids = _get("subnet_ids", "subnetIds") or []
        security_group_ids = _get("security_group_ids", "securityGroupIds", "nsg_ids") or []
        public_ip_assignment = _get("public_ip_assignment")
        if public_ip_assignment is not None and not isinstance(public_ip_assignment, bool):
            raise ValueError("public_ip_assignment must be true or false")
        machine_types = _get("machine_types") or {}
        inferred_shape = None
        if isinstance(machine_types, dict) and machine_types:
            inferred_shape = next(iter(machine_types.keys()))
        shape = _get("shape", "machine_type", "instance_type", "instanceType") or inferred_shape
        form_factor = _get("form_factor", "formFactor")
        shape_form_factor = cls._shape_form_factor(shape)
        shape_config = _get("shape_config", "shapeConfig") or {}
        if not isinstance(shape_config, dict):
            shape_config = {}

        raw_ocpus = _get("ocpus", "ocpu", "shape_ocpus")
        if raw_ocpus is None:
            raw_ocpus = shape_config.get("ocpus", shape_config.get("OCPUs"))
        raw_memory = _get("memory_gbs", "memoryInGBs", "memory_gb", "memory")
        if raw_memory is None:
            raw_memory = shape_config.get("memoryInGBs", shape_config.get("memory_gbs"))
        ocpus = cls._to_float(raw_ocpus)
        memory_gbs = cls._to_float(raw_memory)
        boot_volume_gbs = cls._to_float(
            _get("boot_volume_gbs", "machine_disk_size_gb", "storage_gbs", "bootVolumeSizeInGBs")
        )
        boot_volume_vpus_per_gb = validate_boot_volume_vpus_per_gb(
            select_boot_volume_performance(template)
        )

        effective_shape_config = dict(shape_config)
        effective_shape_config.pop("OCPUs", None)
        effective_shape_config.pop("memory_gbs", None)
        if raw_ocpus is not None:
            effective_shape_config["ocpus"] = ocpus if ocpus is not None else raw_ocpus
        if raw_memory is not None:
            effective_shape_config["memoryInGBs"] = (
                memory_gbs if memory_gbs is not None else raw_memory
            )

        capacity_type = str(_get("capacity_type", "capacityType") or "ondemand").lower()
        fallback_to_ondemand = cls._to_bool(
            _get("fallback_to_ondemand", "fallbackToOndemand", "fallback_to_on_demand")
        )
        preemptible_preserve_boot_volume = cls._to_bool(
            _get(
                "preemptible_preserve_boot_volume",
                "preemptiblePreserveBootVolume",
                "preserve_boot_volume_on_preemption",
            )
            or False
        )

        shape_family = cls._shape_family(shape)
        cpu_vendor = _get("cpu_vendor", "cpuVendor")
        generation = _get("generation")
        raw_defined_tags = _get("defined_tags", "definedTags")
        raw_instance_options = _get("instance_options", "instanceOptions")
        instance_options = (
            OCIInstanceOptions.model_validate(raw_instance_options).model_dump(
                by_alias=True, exclude_none=True
            )
            if raw_instance_options is not None
            else None
        )

        return {
            **placement_options(template),
            "template_id": _get("template_id", "templateId"),
            "image_id": _get("machine_image", "image_id", "imageId"),
            "shape": shape,
            "shape_family": shape_family,
            "shape_config": effective_shape_config or None,
            "subnet_id": _get("subnet_id", "subnetId") or (subnet_ids[0] if subnet_ids else None),
            "compartment_id": _get("compartment_id", "compartmentId"),
            "availability_domain": _get("availability_domain", "availabilityDomain"),
            "compute_cluster_id": _get("compute_cluster_id", "computeClusterId"),
            "agent_config": _get("agent_config", "agentConfig"),
            "instance_options": instance_options,
            "nsg_ids": security_group_ids,
            "public_ip_assignment": public_ip_assignment,
            "user_data": _get("machine_bootstrap", "user_data", "userData"),
            "ssh_authorized_keys": _get("ssh_authorized_keys", "sshAuthorizedKeys")
            or metadata.get("ssh_authorized_keys"),
            "tags": _get("tags") or {},
            "defined_tags": validate_defined_tags(raw_defined_tags)
            if raw_defined_tags is not None
            else None,
            "form_factor": form_factor or shape_form_factor,
            "shape_form_factor": shape_form_factor,
            "cpu_vendor": cpu_vendor,
            "generation": generation,
            "ocpus": ocpus,
            "memory_gbs": memory_gbs,
            "boot_volume_gbs": boot_volume_gbs,
            "boot_volume_vpus_per_gb": boot_volume_vpus_per_gb,
            "capacity_type": capacity_type,
            "fallback_to_ondemand": fallback_to_ondemand,
            "preemptible_preserve_boot_volume": preemptible_preserve_boot_volume,
            "pricing": pricing,
        }

    @classmethod
    def validate_required_fields(cls, template: dict[str, Any]) -> list[str]:
        normalized = cls.normalize_template_fields(template)
        missing = [field for field in cls.REQUIRED_FIELDS if not normalized.get(field)]

        if normalized.get("capacity_type") not in cls.CAPACITY_TYPES:
            missing.append("capacity_type(valid: ondemand|preemptible)")
        if normalized.get("agent_config") is not None and not isinstance(
            normalized["agent_config"], dict
        ):
            missing.append("agent_config(must be an object)")

        shape_form_factor = normalized.get("shape_form_factor")
        requested_form_factor = normalized.get("form_factor")
        if (
            isinstance(requested_form_factor, str)
            and shape_form_factor
            and requested_form_factor.upper() != shape_form_factor.upper()
        ):
            missing.append("form_factor(shape mismatch)")

        # BM shapes are fixed-size and do not accept Flex sizing overrides.
        is_bm = str(shape_form_factor or "").upper() == "BM"
        if is_bm and (
            normalized.get("ocpus") is not None
            or normalized.get("memory_gbs") is not None
            or normalized.get("shape_config")
        ):
            missing.append("bm_shape_does_not_support_flex_sizing")

        shape_config = normalized.get("shape_config") or {}
        for field in ("ocpus", "memoryInGBs"):
            if field in shape_config:
                value = cls._to_float(shape_config[field])
                if value is None or not isfinite(value) or value <= 0:
                    missing.append(f"shape_config.{field}(must be finite and positive)")

        dense_sizes = cls.DENSE_FLEX_SIZES.get(str(normalized.get("shape") or ""))
        if dense_sizes is not None:
            ocpus = normalized.get("ocpus")
            expected_memory = dense_sizes.get(ocpus) if ocpus is not None else None
            if expected_memory is None or normalized.get("memory_gbs") != expected_memory:
                missing.append("dense_flex_requires_supported_ocpu_memory_pair")

        if (
            normalized.get("capacity_reservation_id")
            and normalized["capacity_type"] == "preemptible"
        ):
            missing.append("capacity_reservation_requires_ondemand_capacity")

        if normalized.get("compute_cluster_id"):
            if not is_bm:
                missing.append("compute_cluster_requires_bare_metal_shape")
            if not normalized.get("availability_domain"):
                missing.append("availability_domain(required for compute_cluster_id)")
            if normalized.get("capacity_type") != "ondemand":
                missing.append("compute_cluster_requires_ondemand_capacity")

        return missing

    @classmethod
    def estimate_hourly_cost(cls, template: dict[str, Any]) -> dict[str, Any]:
        """Compatibility wrapper; pricing logic lives in OCIPricingService."""
        return OCIPricingService.estimate_hourly_cost(template)

    @classmethod
    def build_launch_payload(cls, template: dict[str, Any], display_name: str) -> dict[str, Any]:
        normalized = cls.normalize_template_fields(template)

        payload: dict[str, Any] = {
            "display_name": display_name,
            "compartment_id": normalized["compartment_id"],
            "availability_domain": normalized.get("availability_domain"),
            "shape": normalized["shape"],
            "shape_config": normalized.get("shape_config"),
            "create_vnic_details": {
                "subnet_id": normalized["subnet_id"],
                "nsg_ids": normalized.get("nsg_ids") or [],
            },
            "source_details": {
                "source_type": "image",
                "image_id": normalized["image_id"],
            },
            "metadata": {},
            "freeform_tags": dict(normalized.get("tags") or {}),
            "capacity_type": normalized.get("capacity_type"),
            "boot_volume_gbs": normalized.get("boot_volume_gbs"),
            "pricing_estimate": OCIPricingService.estimate_hourly_cost(template),
            "fallback_to_ondemand": normalized["fallback_to_ondemand"],
        }
        if normalized["defined_tags"]:
            payload["defined_tags"] = normalized["defined_tags"]
        for field in ("fault_domain", "capacity_reservation_id"):
            if field in normalized:
                payload[field] = normalized[field]
        if normalized["public_ip_assignment"] is not None:
            payload["create_vnic_details"]["assign_public_ip"] = normalized["public_ip_assignment"]
        if normalized.get("boot_volume_vpus_per_gb") is not None:
            payload["boot_volume_vpus_per_gb"] = normalized["boot_volume_vpus_per_gb"]
        if normalized.get("capacity_type") == "preemptible":
            payload["preemptible_instance_config"] = {
                "preemptionAction": {
                    "type": "TERMINATE",
                    "preserveBootVolume": normalized.get("preemptible_preserve_boot_volume", False),
                }
            }
        if normalized.get("agent_config"):
            payload["agent_config"] = normalized["agent_config"]
        if normalized.get("instance_options"):
            payload["instance_options"] = normalized["instance_options"]

        if normalized.get("compute_cluster_id"):
            payload["compute_cluster_id"] = normalized["compute_cluster_id"]
            payload["freeform_tags"] = {
                **payload["freeform_tags"],
                "orb_compute_cluster_id": normalized["compute_cluster_id"],
            }

        if normalized.get("user_data"):
            payload["metadata"]["user_data"] = normalized["user_data"]
        if normalized.get("ssh_authorized_keys"):
            payload["metadata"]["ssh_authorized_keys"] = normalized["ssh_authorized_keys"]

        if not payload["metadata"]:
            payload.pop("metadata")
        if not payload.get("shape_config"):
            payload.pop("shape_config")
        if not payload["create_vnic_details"]["nsg_ids"]:
            payload["create_vnic_details"].pop("nsg_ids")
        if not payload.get("availability_domain"):
            payload.pop("availability_domain")
        if payload.get("capacity_type") not in cls.CAPACITY_TYPES:
            payload["capacity_type"] = "ondemand"
            payload.pop("preemptible_instance_config", None)

        return payload

    @staticmethod
    def placement_resource_ids(template: dict[str, Any]) -> tuple[str | None, str | None]:
        """Return regional placement resources to check before launching a worker."""
        return template.get("compute_cluster_id"), template.get("capacity_reservation_id")

    @staticmethod
    def apply_launch_options(
        body: dict[str, Any], launch_payload: dict[str, Any], shape_config: object
    ) -> None:
        """Map optional worker settings to fields in the OCI LaunchInstance request."""
        vnic = launch_payload.get("create_vnic_details", {})
        nsg_ids = vnic.get("nsg_ids")
        if nsg_ids:
            body["createVnicDetails"]["nsgIds"] = nsg_ids
        if vnic.get("assign_public_ip") is not None:
            body["createVnicDetails"]["assignPublicIp"] = vnic["assign_public_ip"]
        if isinstance(shape_config, dict) and shape_config:
            body["shapeConfig"] = shape_config
        boot_volume_gbs = launch_payload.get("boot_volume_gbs")
        if boot_volume_gbs is not None:
            body["sourceDetails"]["bootVolumeSizeInGBs"] = int(float(boot_volume_gbs))
        boot_volume_vpus_per_gb = launch_payload.get("boot_volume_vpus_per_gb")
        if boot_volume_vpus_per_gb is not None:
            body["sourceDetails"]["bootVolumeVpusPerGB"] = boot_volume_vpus_per_gb
        for field, target in {
            "compute_cluster_id": "computeClusterId",
            "display_name": "displayName",
            "metadata": "metadata",
            "agent_config": "agentConfig",
            "instance_options": "instanceOptions",
            "freeform_tags": "freeformTags",
            "defined_tags": "definedTags",
            "fault_domain": "faultDomain",
        }.items():
            if launch_payload.get(field):
                body[target] = launch_payload[field]
        # An empty string explicitly opts out of the default reservation.
        if "capacity_reservation_id" in launch_payload:
            body["capacityReservationId"] = launch_payload["capacity_reservation_id"]
