"""HostFactory-specific field mappings - moved from generic location."""

from orb.infrastructure.logging.logger import get_logger


class HostFactoryFieldMappings:
    """Registry of HostFactory-specific field mappings per provider."""

    # Field mappings organized by provider.
    #
    # NOTE: AWS entries here are kept as a no-bootstrap fallback so static
    # consumers (e.g. unit tests that exercise the mapper without booting the
    # AWS provider) keep working. The canonical AWS mapping lives in
    # ``providers/aws/scheduler/hostfactory_field_mapping.py:AWSFieldMapping``
    # registered into ``FieldMappingRegistry`` during provider bootstrap.
    # Adding a new provider should NOT add entries here — register a
    # ``FieldMappingPort`` adapter instead.
    MAPPINGS = {
        # Generic fields (work with any provider)
        "generic": {
            # Core template fields
            "templateId": "template_id",
            "maxNumber": "max_machines",
            "imageId": "machine_image",
            "keyName": "machine_ssh_key",
            "fleetType": "fleet_type",
            # Instance configuration
            "vmType": "machine_types",
            "vmTypes": "machine_types",
            # Pricing and allocation
            "priceType": "price_type",
            "maxSpotPrice": "max_price",
            "allocationStrategy": "allocation_strategy",
            # Storage configuration
            "rootDeviceVolumeSize": "machine_disk_size_gb",
            "volumeType": "machine_disk_type",
            "iops": "iops",
            # Tags and metadata
            "instanceTags": "tags",  # Will be parsed from string format
            # Template metadata
            "name": "name",
            "requestId": "request_id",
            "providerName": "provider_name",
            "providerApi": "provider_api",
            "providerType": "provider_type",
            "createdAt": "created_at",
        },
        # AWS-specific fields (only mapped when AWS provider is active)
        "aws": {
            # AWS VPC network configuration
            "subnetId": "subnet_ids",  # Will be converted to list
            "subnetIds": "subnet_ids",  # Preserve full list when provided
            "securityGroupIds": "security_group_ids",
            # AWS instance type configurations
            "vmTypesOnDemand": "machine_types_ondemand",
            "vmTypesPriority": "machine_types_priority",
            "abisInstanceRequirements": "abis_instance_requirements",
            # AWS pricing configurations
            "percentOnDemand": "percent_on_demand",
            "allocationStrategyOnDemand": "allocation_strategy_on_demand",
            "fallbackToOndemand": "fallback_to_ondemand",
            # AWS fleet configurations
            "fleetRole": "fleet_role",
            "spotFleetRequestExpiry": "spot_fleet_request_expiry",
            "poolsCount": "pools_count",
            # AWS instance configuration
            "instanceProfile": "machine_role",
            "launchTemplateId": "launch_template_id",
            "userDataScript": "machine_bootstrap",
            # AWS MicroVM configuration (routed into metadata via dotted paths)
            "imageVersion": "metadata.image_version",
            "executionRoleArn": "metadata.execution_role_arn",
            "idlePolicy": "metadata.idle_policy",
            "maximumDurationInSeconds": "metadata.maximum_duration_in_seconds",
            "ingressNetworkConnectors": "metadata.ingress_network_connectors",
            "egressNetworkConnectors": "metadata.egress_network_connectors",
            "runHookPayload": "metadata.run_hook_payload",
        },
        # Kubernetes-specific fields — no-bootstrap fallback so static consumers
        # (e.g. unit tests that exercise the mapper without booting the k8s
        # provider) keep working.  The canonical list lives in
        # ``providers/k8s/scheduler/hostfactory_field_mapping.py:K8sFieldMapping``
        # registered into ``FieldMappingRegistry`` during provider bootstrap.
        # Keep this table in sync with ``K8sFieldMapping._PROVIDER_MAPPINGS``.
        "k8s": {
            # Scheduling / placement
            "namespace": "namespace",
            "namespaces": "namespaces",
            "runtimeClass": "runtime_class",
            "nodeSelector": "node_selector",
            "tolerations": "tolerations",
            "serviceAccount": "service_account",
            "serviceName": "service_name",
            # Resource requests / limits
            "resourceRequests": "resource_requests",
            "resourceLimits": "resource_limits",
            # Workload sizing overrides for the Job handler
            "completions": "completions",
            "parallelism": "parallelism",
            # Pod metadata
            "annotations": "annotations",
            # Storage / runtime
            "volumeMounts": "volume_mounts",
            "volumes": "volumes",
            # Container environment
            "env": "env",
            "environment": "env",
            # Container entrypoint override
            "command": "command",
            "args": "args",
            "userDataScript": "machine_bootstrap",
            # Image pull
            "imagePullSecret": "image_pull_secret",
            # Raw partial pod-spec override
            "podSpecOverride": "pod_spec_override",
            # Pod scheduling priority
            "priorityClassName": "priority_class_name",
            # Pod termination
            "terminationGracePeriodSeconds": "termination_grace_period_seconds",
            # Pod restart policy
            "restartPolicy": "restart_policy",
            # Container health probes
            "readinessProbe": "readiness_probe",
            "livenessProbe": "liveness_probe",
            # Pod-level security context
            "securityContext": "security_context",
            # Job lifecycle
            "ttlSecondsAfterFinished": "ttl_seconds_after_finished",
            "activeDeadlineSeconds": "active_deadline_seconds",
            # Native-spec file path escape hatch
            "nativeSpecPath": "native_spec_path",
        },
    }

    @classmethod
    def get_mappings(cls, provider_type: str) -> dict[str, str]:
        """
        Get field mappings for HostFactory + provider combination.

        Args:
            provider_type: Type of provider (e.g., 'aws')

        Returns:
            Dictionary mapping HostFactory field names to internal field names
        """
        logger = get_logger(__name__)

        # Combine generic + provider-specific mappings
        generic_mappings = cls.MAPPINGS.get("generic", {})
        provider_mappings = cls.MAPPINGS.get(provider_type, {})

        # Log the mapping combination being used
        total_mappings = len(generic_mappings) + len(provider_mappings)
        logger.debug(
            "Using %s HostFactory field mappings for %s: %s generic + %s provider-specific",
            total_mappings,
            provider_type,
            len(generic_mappings),
            len(provider_mappings),
        )

        return {**generic_mappings, **provider_mappings}

    @classmethod
    def get_supported_providers(cls) -> list[str]:
        """Get list of supported providers for HostFactory."""
        return [key for key in cls.MAPPINGS.keys() if key != "generic"]

    @classmethod
    def is_provider_specific_field(cls, provider_type: str, field_name: str) -> bool:
        """
        Check if a field is provider-specific for HostFactory.

        Args:
            provider_type: Type of provider
            field_name: Name of the field to check

        Returns:
            True if field is provider-specific, False if generic
        """
        provider_mappings = cls.MAPPINGS.get(provider_type, {})
        return field_name in provider_mappings
