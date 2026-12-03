"""AWS-specific template domain extensions."""

from enum import Enum
from typing import Any, Optional

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from orb.domain.template.template_aggregate import Template
from orb.infrastructure.logging.logger import get_logger
from orb.providers.aws.domain.template.value_objects import (
    AWSConfiguration,
    AWSFleetType,
    AWSInstanceType,
    AWSSecurityGroupId,
    AWSSubnetId,
    AWSTags,
    ProviderApi,
)
from orb.providers.aws.value_objects import (
    AWSAllocationStrategy,
    normalise_allocation_strategy,
    normalise_on_demand_allocation_strategy,
    normalise_spot_allocation_strategy,
)

_logger = get_logger(__name__)


class AWSOptionalIntegerRange(BaseModel):
    """Optional integer range used by AWS instance requirements."""

    model_config = ConfigDict(populate_by_name=True)

    min: Optional[int] = Field(
        default=None,
        alias="Min",
        validation_alias=AliasChoices("Min", "min"),
    )
    max: Optional[int] = Field(
        default=None,
        alias="Max",
        validation_alias=AliasChoices("Max", "max"),
    )


class AWSRequiredIntegerRange(AWSOptionalIntegerRange):
    """Required integer range used by AWS instance requirements."""

    min: int = Field(default=..., alias="Min", validation_alias=AliasChoices("Min", "min"))  # type: ignore[override]
    max: int = Field(default=..., alias="Max", validation_alias=AliasChoices("Max", "max"))  # type: ignore[override]


class AWSOptionalFloatRange(BaseModel):
    """Optional float range used by AWS instance requirements."""

    model_config = ConfigDict(populate_by_name=True)

    min: Optional[float] = Field(
        default=None,
        alias="Min",
        validation_alias=AliasChoices("Min", "min"),
    )
    max: Optional[float] = Field(
        default=None,
        alias="Max",
        validation_alias=AliasChoices("Max", "max"),
    )


class ABISInstanceRequirements(BaseModel):
    """Attribute-based instance selection requirements for AWS fleets."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    vcpu_count: AWSRequiredIntegerRange = Field(
        alias="VCpuCount",
        validation_alias=AliasChoices("VCpuCount", "vcpu_count"),
    )
    memory_mib: AWSRequiredIntegerRange = Field(
        alias="MemoryMiB",
        validation_alias=AliasChoices("MemoryMiB", "memory_mib"),
    )

    cpu_manufacturers: Optional[list[str]] = Field(
        default=None,
        alias="CpuManufacturers",
        validation_alias=AliasChoices("CpuManufacturers", "cpu_manufacturers"),
    )
    memory_gib_per_vcpu: Optional[AWSOptionalFloatRange] = Field(
        default=None,
        alias="MemoryGiBPerVCpu",
        validation_alias=AliasChoices("MemoryGiBPerVCpu", "memory_gib_per_vcpu"),
    )
    excluded_instance_types: Optional[list[str]] = Field(
        default=None,
        alias="ExcludedInstanceTypes",
        validation_alias=AliasChoices("ExcludedInstanceTypes", "excluded_instance_types"),
    )
    instance_generations: Optional[list[str]] = Field(
        default=None,
        alias="InstanceGenerations",
        validation_alias=AliasChoices("InstanceGenerations", "instance_generations"),
    )
    spot_max_price_percentage_over_lowest_price: Optional[int] = Field(
        default=None,
        alias="SpotMaxPricePercentageOverLowestPrice",
        validation_alias=AliasChoices(
            "SpotMaxPricePercentageOverLowestPrice",
            "spot_max_price_percentage_over_lowest_price",
        ),
    )
    on_demand_max_price_percentage_over_lowest_price: Optional[int] = Field(
        default=None,
        alias="OnDemandMaxPricePercentageOverLowestPrice",
        validation_alias=AliasChoices(
            "OnDemandMaxPricePercentageOverLowestPrice",
            "on_demand_max_price_percentage_over_lowest_price",
        ),
    )
    bare_metal: Optional[str] = Field(
        default=None,
        alias="BareMetal",
        validation_alias=AliasChoices("BareMetal", "bare_metal"),
    )
    burstable_performance: Optional[str] = Field(
        default=None,
        alias="BurstablePerformance",
        validation_alias=AliasChoices("BurstablePerformance", "burstable_performance"),
    )
    require_hibernate_support: Optional[bool] = Field(
        default=None,
        alias="RequireHibernateSupport",
        validation_alias=AliasChoices("RequireHibernateSupport", "require_hibernate_support"),
    )

    network_interface_count: Optional[AWSOptionalIntegerRange] = Field(
        default=None,
        alias="NetworkInterfaceCount",
        validation_alias=AliasChoices("NetworkInterfaceCount", "network_interface_count"),
    )
    local_storage: Optional[str] = Field(
        default=None,
        alias="LocalStorage",
        validation_alias=AliasChoices("LocalStorage", "local_storage"),
    )
    local_storage_types: Optional[list[str]] = Field(
        default=None,
        alias="LocalStorageTypes",
        validation_alias=AliasChoices("LocalStorageTypes", "local_storage_types"),
    )
    total_local_storage_gb: Optional[AWSOptionalFloatRange] = Field(
        default=None,
        alias="TotalLocalStorageGB",
        validation_alias=AliasChoices("TotalLocalStorageGB", "total_local_storage_gb"),
    )
    baseline_ebs_bandwidth_mbps: Optional[AWSOptionalIntegerRange] = Field(
        default=None,
        alias="BaselineEbsBandwidthMbps",
        validation_alias=AliasChoices("BaselineEbsBandwidthMbps", "baseline_ebs_bandwidth_mbps"),
    )

    accelerator_types: Optional[list[str]] = Field(
        default=None,
        alias="AcceleratorTypes",
        validation_alias=AliasChoices("AcceleratorTypes", "accelerator_types"),
    )
    accelerator_count: Optional[AWSOptionalIntegerRange] = Field(
        default=None,
        alias="AcceleratorCount",
        validation_alias=AliasChoices("AcceleratorCount", "accelerator_count"),
    )
    accelerator_manufacturers: Optional[list[str]] = Field(
        default=None,
        alias="AcceleratorManufacturers",
        validation_alias=AliasChoices("AcceleratorManufacturers", "accelerator_manufacturers"),
    )
    accelerator_names: Optional[list[str]] = Field(
        default=None,
        alias="AcceleratorNames",
        validation_alias=AliasChoices("AcceleratorNames", "accelerator_names"),
    )
    accelerator_total_memory_mib: Optional[AWSOptionalIntegerRange] = Field(
        default=None,
        alias="AcceleratorTotalMemoryMiB",
        validation_alias=AliasChoices(
            "AcceleratorTotalMemoryMiB",
            "accelerator_total_memory_mib",
        ),
    )
    allowed_instance_types: Optional[list[str]] = Field(
        default=None,
        alias="AllowedInstanceTypes",
        validation_alias=AliasChoices("AllowedInstanceTypes", "allowed_instance_types"),
    )

    def to_aws_dict(self) -> dict[str, Any]:
        """Serialize instance requirements to AWS API format."""
        return self.model_dump(by_alias=True, exclude_none=True)


class AWSTemplate(Template):
    """AWS-specific template with AWS extensions."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Typed provider-config forwarded from TemplateDTO (round-trip via model_dump).
    # Accepts a dict (serialised AWSTemplateDTOConfig) or None; values are promoted
    # to their respective fields in validate_aws_template before use.
    provider_config: Optional[dict[str, Any]] = None

    # AWS-specific fields
    provider_api: Optional[ProviderApi] = None  # type: ignore[assignment]
    fleet_type: Optional[AWSFleetType] = None
    fleet_role: Optional[str] = None

    # AWS EC2 instance type string (distinct from Template.machine_type, which is the
    # provider-agnostic compute-sizing token).  Set when a specific single EC2 instance
    # type is configured rather than a weighted machine_types map.
    aws_instance_type: Optional[AWSInstanceType] = None

    # AWS instance configuration — override the generic disk-type default with the
    # AWS-native default (gp3).  Old ``volume_type`` input keeps working via the base
    # AliasChoices seam.
    machine_disk_type: Optional[str] = Field(  # type: ignore[assignment]
        default="gp3",  # gp2, gp3, io1, io2, standard
        validation_alias=AliasChoices("machine_disk_type", "volume_type"),
        deprecated="use 'machine_disk_type' instead of 'volume_type'",
    )

    # AWS spot configuration
    spot_fleet_request_expiry: Optional[int] = None
    allocation_strategy_on_demand: Optional[AWSAllocationStrategy] = None  # type: ignore[assignment]
    percent_on_demand: Optional[int] = None
    pools_count: Optional[int] = None

    # AWS launch template
    launch_template_id: Optional[str] = None
    launch_template_version: Optional[str] = None

    # Note: machine_types_ondemand and machine_types_priority are inherited from base Template

    # Native spec fields (flattened, no nesting)
    launch_template_spec: Optional[dict[str, Any]] = None
    launch_template_spec_file: Optional[str] = None
    provider_api_spec: Optional[dict[str, Any]] = None
    provider_api_spec_file: Optional[str] = None

    # Attribute-based instance selection (InstanceRequirements payload)
    abis_instance_requirements: Optional[ABISInstanceRequirements] = Field(
        default=None,
        alias="abis_instance_requirements",
        validation_alias=AliasChoices("abis_instance_requirements", "abisInstanceRequirements"),
    )

    # AWS Context field for fleet operations
    context: Optional[str] = None

    def __init__(self, **data) -> None:
        """Initialize the instance."""
        # Set provider_type to AWS
        data["provider_type"] = "aws"
        super().__init__(**data)

    @model_validator(mode="after")
    def validate_aws_template(self) -> "AWSTemplate":
        """AWS-specific template validation."""
        # AWS-specific required fields — only enforced when values are present
        # (generic/example templates may have empty subnet_ids/image_id, filled at runtime
        # from provider.template_defaults via _coalesce_merge)

        # Promote AWS-specific fields from provider_config dict (DTO round-trip path).
        # provider_config is injected by TemplateDTO.from_domain via AWSTemplateDTOConfig.
        _pc = self.provider_config
        if isinstance(_pc, dict):
            if not self.fleet_type:
                _ft = _pc.get("fleet_type")
                if _ft:
                    try:
                        object.__setattr__(self, "fleet_type", AWSFleetType(str(_ft).lower()))
                    except (ValueError, TypeError):
                        _logger.debug(
                            "Ignoring invalid fleet_type %r in providerConfig; "
                            "falling back to default",
                            _ft,
                        )
            if not self.fleet_role:
                _fr = _pc.get("fleet_role")
                if _fr:
                    object.__setattr__(self, "fleet_role", _fr)
            if self.percent_on_demand is None:
                _pod = _pc.get("percent_on_demand")
                if _pod is not None:
                    object.__setattr__(self, "percent_on_demand", int(_pod))
            if not self.launch_template_id:
                _ltid = _pc.get("launch_template_id")
                if _ltid:
                    object.__setattr__(self, "launch_template_id", _ltid)
            if self.abis_instance_requirements is None:
                _abis = _pc.get("abis_instance_requirements")
                if _abis is not None:
                    object.__setattr__(
                        self,
                        "abis_instance_requirements",
                        ABISInstanceRequirements.model_validate(_abis),
                    )

        # Auto-assign default fleet_type if not provided
        # Set fleet_type from metadata if not already set
        if not self.fleet_type:
            # Check both metadata.fleet_type and metadata.providerConfig.fleet_type
            metadata = self.metadata or {}
            fleet_type_value = metadata.get("fleet_type") or metadata.get("providerConfig", {}).get(
                "fleet_type"
            )
            if fleet_type_value:
                try:
                    normalized_value = str(fleet_type_value).strip().lower()
                    if normalized_value:
                        object.__setattr__(self, "fleet_type", AWSFleetType(normalized_value))
                except (ValueError, TypeError):
                    # Let defaulting logic handle invalid values.
                    _logger.debug(
                        "Ignoring invalid fleet_type %r in metadata; falling back to default",
                        fleet_type_value,
                    )
        if (
            not self.fleet_type
            and self.provider_api
            and self.provider_api in [ProviderApi.EC2_FLEET, ProviderApi.SPOT_FLEET]
        ):
            # Use simple default without configuration dependency
            object.__setattr__(self, "fleet_type", AWSFleetType.REQUEST)

        # Promote AWS-specific fields from metadata when not set directly.
        metadata = self.metadata or {}
        if not self.fleet_role:
            fleet_role_val = metadata.get("fleet_role")
            if fleet_role_val:
                object.__setattr__(self, "fleet_role", fleet_role_val)
        if self.percent_on_demand is None:
            pod_val = metadata.get("percent_on_demand")
            if pod_val is not None:
                object.__setattr__(self, "percent_on_demand", int(pod_val))
        if self.abis_instance_requirements is None:
            abis_val = metadata.get("abis_instance_requirements")
            if abis_val is not None:
                object.__setattr__(
                    self,
                    "abis_instance_requirements",
                    ABISInstanceRequirements.model_validate(abis_val),
                )

        # Validate spot configuration
        if self.percent_on_demand is not None and not (0 <= self.percent_on_demand <= 100):
            raise ValueError("percent_on_demand must be between 0 and 100")

        # Validate launch template version format
        if self.launch_template_version is not None:
            version = str(self.launch_template_version)
            if version not in ["$Latest", "$Default"]:
                # Must be a positive integer
                try:
                    version_int = int(version)
                    if version_int < 1:
                        raise ValueError(
                            "launch_template_version must be a positive integer, '$Latest', or '$Default'"
                        )
                except ValueError:
                    raise ValueError(
                        "launch_template_version must be a positive integer, '$Latest', or '$Default'"
                    )

        if (
            self.fallback_to_ondemand
            and self.provider_api is not None
            and self.provider_api != ProviderApi.RUN_INSTANCES
        ):
            _logger.warning(
                "Template %s sets fallback_to_ondemand, which applies to RunInstances only; "
                "%s mixes spot and on-demand capacity with price_type 'heterogeneous'",
                self.template_id,
                self.provider_api.value,
            )

        return self

    @field_validator("allocation_strategy", mode="before")
    @classmethod
    def normalise_allocation_strategy_input(cls, value: Any) -> Any:
        """Store the canonical spot-pool strategy.

        Accepts a value object or any known spelling. Unknown values and
        on-demand-only values (``prioritized``) are rejected.
        """
        if isinstance(value, AWSAllocationStrategy):
            value = value.value
        if value is None or value == "":
            return None
        if isinstance(value, str):
            return normalise_spot_allocation_strategy(value)
        return value

    @field_validator("allocation_strategy_on_demand", mode="before")
    @classmethod
    def coerce_allocation_strategy_on_demand(cls, value: Any) -> Optional["AWSAllocationStrategy"]:
        """Coerce the on-demand-pool strategy to AWSAllocationStrategy.

        Unknown values and spot-only values are rejected.
        """
        if isinstance(value, AWSAllocationStrategy):
            normalise_on_demand_allocation_strategy(value.value)
            return value
        if value is None or value == "":
            return None
        if isinstance(value, str):
            return AWSAllocationStrategy(normalise_on_demand_allocation_strategy(value))
        return value

    @field_serializer("allocation_strategy_on_demand")
    def serialize_allocation_strategy_on_demand(
        self, value: Optional["AWSAllocationStrategy"]
    ) -> Optional[str]:
        """Serialize AWSAllocationStrategy to its string value."""
        if value is None:
            return None
        return value.value

    def _get_allocation_strategy_for_api(self, api: str) -> Optional[str]:
        """Spot-pool strategy in the wire format for *api*, or None when unset."""
        strategy = (
            self.allocation_strategy.value
            if isinstance(self.allocation_strategy, (AWSAllocationStrategy, Enum))
            else self.allocation_strategy
        )
        if not strategy:
            return None
        return AWSAllocationStrategy.from_string(str(strategy)).to_api_format(api)

    def get_ec2_fleet_allocation_strategy(self) -> Optional[str]:
        """Get the spot-pool allocation strategy in EC2 Fleet API format."""
        return self._get_allocation_strategy_for_api("ec2_fleet")

    def get_spot_fleet_allocation_strategy(self) -> Optional[str]:
        """Get the spot-pool allocation strategy in Spot Fleet API format."""
        return self._get_allocation_strategy_for_api("spot_fleet")

    def get_asg_allocation_strategy(self) -> Optional[str]:
        """Get the spot-pool allocation strategy in Auto Scaling Group API format."""
        return self._get_allocation_strategy_for_api("asg")

    def _get_on_demand_allocation_strategy_for_api(self, api: str) -> Optional[str]:
        """On-demand-pool strategy in the wire format for *api*, or None when unset."""
        if self.allocation_strategy_on_demand is None:
            return None
        return self.allocation_strategy_on_demand.to_api_format(api)

    def get_ec2_fleet_on_demand_allocation_strategy(self) -> Optional[str]:
        """Get the on-demand-pool allocation strategy in EC2 Fleet API format."""
        return self._get_on_demand_allocation_strategy_for_api("ec2_fleet")

    def get_spot_fleet_on_demand_allocation_strategy(self) -> Optional[str]:
        """Get the on-demand-pool allocation strategy in Spot Fleet API format."""
        return self._get_on_demand_allocation_strategy_for_api("spot_fleet")

    def get_asg_on_demand_allocation_strategy(self) -> Optional[str]:
        """Get the on-demand-pool allocation strategy in Auto Scaling Group API format."""
        return self._get_on_demand_allocation_strategy_for_api("asg")

    def to_aws_api_format(self) -> dict[str, Any]:
        """Convert template to AWS API format."""
        base_format = self.model_dump()

        # Add AWS-specific fields
        aws_format = {
            **base_format,
            "provider_api": self.provider_api.value if self.provider_api else None,
            "fleet_type": self.fleet_type.value if self.fleet_type else None,
            "fleet_role": self.fleet_role,
            "key_name": self.machine_ssh_key,
            "user_data": self.machine_bootstrap,
            "root_device_volume_size": self.machine_disk_size_gb,
            "volume_type": self.machine_disk_type,
            "iops": self.iops,
            "machine_role": self.machine_role,
            "spot_fleet_request_expiry": self.spot_fleet_request_expiry,
            "percent_on_demand": self.percent_on_demand,
            "pools_count": self.pools_count,
            "launch_template_id": self.launch_template_id,
            "launch_template_version": self.launch_template_version,
        }

        # Add AWS-specific allocation strategies
        if self.allocation_strategy_on_demand:
            aws_format["allocation_strategy_on_demand"] = self.allocation_strategy_on_demand.value

        return aws_format

    @classmethod
    def from_aws_format(cls, data: dict[str, Any]) -> "AWSTemplate":
        """Create AWS template from AWS-specific format."""
        # Build a raw EC2 instance type string from the input dict (vm_type, instance_type,
        # or empty).  This becomes ``aws_instance_type`` on AWSTemplate — the EC2-specific
        # concept — rather than the generic ``machine_type`` base field.
        raw_instance_type = str(data.get("vm_type", data.get("instance_type", "")))
        # Convert AWS format to core format first
        core_data = {
            "template_id": data.get("template_id"),
            "name": data.get("name", data.get("template_id")),
            "aws_instance_type": AWSInstanceType(value=raw_instance_type)
            if raw_instance_type
            else None,
            "image_id": data.get("image_id"),
            "max_instances": data.get("max_number", data.get("max_instances", 1)),
            "subnet_ids": data.get(
                "subnet_ids", [data.get("subnet_id")] if data.get("subnet_id") else []
            ),
            "security_group_ids": data.get("security_group_ids", []),
            "tags": AWSTags.from_dict(data.get("tags", data.get("instance_tags", {}))).tags,
        }

        # Support multi-instance mappings (vmTypes/instance_types) when provided
        instance_types_map = (
            data.get("instance_types") or data.get("vm_types") or data.get("vmTypes")
        )
        if instance_types_map:
            core_data["machine_types"] = instance_types_map

        # Add AWS-specific fields
        aws_data = {
            **core_data,
            "provider_api": ProviderApi(data["provider_api"]) if data.get("provider_api") else None,
            "fleet_type": (
                AWSFleetType(data.get("fleet_type")) if data.get("fleet_type") else None
            ),
            "fleet_role": data.get("fleet_role"),
            "key_name": data.get("key_name"),
            "user_data": data.get("user_data"),
            "root_device_volume_size": data.get("root_device_volume_size")
            or data.get("rootDeviceVolumeSize"),
            "volume_type": data.get("volume_type") or data.get("volumeType"),
            "iops": data.get("iops"),
            "machine_role": data.get("machine_role") or data.get("instance_profile"),
            "spot_fleet_request_expiry": data.get("spot_fleet_request_expiry"),
            "percent_on_demand": data.get("percent_on_demand"),
            "pools_count": data.get("pools_count"),
            "launch_template_id": data.get("launch_template_id"),
            "launch_template_version": data.get("launch_template_version"),
        }

        # Handle optional AWS-specific fields
        if "allocation_strategy" in data:
            aws_data["allocation_strategy"] = AWSAllocationStrategy.from_string(
                data["allocation_strategy"]
            ).value

        if "allocation_strategy_on_demand" in data:
            aws_data["allocation_strategy_on_demand"] = AWSAllocationStrategy.from_string(
                data["allocation_strategy_on_demand"]
            )

        if "price_type" in data:
            from orb.domain.base.value_objects import PriceType

            aws_data["price_type"] = PriceType(data["price_type"]).value

        if "max_spot_price" in data:
            aws_data["max_price"] = data["max_spot_price"]

        instance_requirements = data.get("abis_instance_requirements") or data.get(
            "abisInstanceRequirements"
        )
        if instance_requirements:
            aws_data["abis_instance_requirements"] = instance_requirements

        return cls.model_validate(aws_data)

    @model_validator(mode="after")
    def validate_native_spec_mutual_exclusion(self) -> "AWSTemplate":
        """Validate mutual exclusion of spec and spec_file fields."""
        if self.launch_template_spec and self.launch_template_spec_file:
            raise ValueError(
                "Cannot specify both launch_template_spec and launch_template_spec_file"
            )
        if self.provider_api_spec and self.provider_api_spec_file:
            raise ValueError("Cannot specify both provider_api_spec and provider_api_spec_file")
        return self

    def get_aws_configuration(self) -> AWSConfiguration:
        """Get AWS configuration object."""
        from orb.domain.base.value_objects import PriceType

        allocation_strategy: str | None = None
        if isinstance(self.allocation_strategy, AWSAllocationStrategy):
            allocation_strategy = self.allocation_strategy.value
        elif isinstance(self.allocation_strategy, str) and self.allocation_strategy:
            allocation_strategy = normalise_allocation_strategy(self.allocation_strategy)

        price_type: PriceType | None = None
        if isinstance(self.price_type, PriceType):
            price_type = self.price_type
        elif isinstance(self.price_type, str):
            try:
                price_type = PriceType(self.price_type)
            except ValueError:
                price_type = None

        if self.provider_api is None:
            raise ValueError(
                f"provider_api is not set on template '{self.template_id}' — "
                "cannot build AWSConfiguration without a handler type"
            )

        return AWSConfiguration(
            handler_type=self.provider_api,
            fleet_type=self.fleet_type,
            allocation_strategy=allocation_strategy,
            price_type=price_type,
            subnet_ids=[AWSSubnetId(value=sid) for sid in self.subnet_ids],
            security_group_ids=[AWSSecurityGroupId(value=sgid) for sgid in self.security_group_ids],
        )

    def get_instance_requirements_payload(self) -> Optional[dict[str, Any]]:
        """Return the InstanceRequirements payload for AWS APIs if provided."""
        if self.abis_instance_requirements:
            return self.abis_instance_requirements.to_aws_dict()
        return None
