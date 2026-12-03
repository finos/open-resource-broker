"""
AWS Launch Template Manager - Handles AWS-specific launch template operations.

This module provides centralized management of AWS launch templates,
moving AWS-specific logic out of the base handler to maintain clean architecture.
"""

import base64
import hashlib
import json
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from botocore.exceptions import ClientError

from orb.domain.base.ports import LoggingPort
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.domain.request.aggregate import Request
from orb.infrastructure.di.injectable import injectable
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import (
    AWSConfigurationError,
    AWSValidationError,
    InfrastructureError,
)
from orb.providers.aws.infrastructure.aws_client import AWSClient
from orb.providers.aws.infrastructure.tags import build_system_tags, merge_tags
from orb.providers.aws.resilience.call_executor import AWSCallExecutor

_OVERRIDE_FIELDS = frozenset(
    {
        "machine_image",
        "machine_types",
        "subnet_ids",
        "security_group_ids",
        "machine_ssh_key",
        "machine_bootstrap",
        "machine_role",
        "machine_disk_size_gb",
        "iops",
        "ebs_optimized",
        "monitoring_enabled",
    }
)


@dataclass
class LaunchTemplateResult:
    """Result of launch template creation/update operation."""

    template_id: str
    version: str
    template_name: str
    is_new_template: bool = False
    is_new_version: bool = False
    # Set only when ORB added a version carrying this request's overrides to a
    # launch template the user owns; the version number as a string.
    override_version: Optional[str] = None


class LTNetworkingState(Enum):
    """Classification of networking fields inside an LT version."""

    HAS_NETWORKING = "has_networking"
    NO_NETWORKING = "no_networking"
    UNKNOWN_UNAUTHORIZED = "unknown_unauthorized"


@dataclass(frozen=True)
class LTInspection:
    """What one launch template version sets that a launch call cannot override.

    ``sets_market_options`` is None when the version could not be read.
    """

    networking: LTNetworkingState
    sets_market_options: Optional[bool]


@injectable
class AWSLaunchTemplateManager:
    """Manages AWS launch template creation and updates."""

    def __init__(
        self,
        aws_client: AWSClient,
        logger: LoggingPort,
        config_port: Optional[ConfigurationPort] = None,
        aws_native_spec_service: Optional[Any] = None,
    ) -> None:
        """
        Initialize the launch template manager.

        Args:
            aws_client: AWS client instance
            logger: Logger for logging messages
            config_port: Configuration port for resource prefixes and package info
            aws_native_spec_service: AWS native spec service for template rendering
        """
        self.aws_client = aws_client
        self._logger = logger
        self.config_port = config_port
        self.aws_native_spec_service = aws_native_spec_service
        self._executor = AWSCallExecutor.for_client(aws_client, "launch_template", logger)

    def _call(self, func, operation_name: str, operation_type: str = "standard", **kwargs):
        """Run one EC2 call through the shared retry framework.

        The original ``ClientError`` is preserved: callers below branch on AWS
        error codes (for example the IAM-denial fallback) and on the operation
        that raised.
        """
        return self._executor.execute(
            func,
            operation_type=operation_type,
            operation_name=operation_name,
            preserve_client_error=True,
            log_response=False,
            **kwargs,
        )

    def create_or_update_launch_template(
        self, aws_template: AWSTemplate, request: Request
    ) -> LaunchTemplateResult:
        """
        Create an EC2 launch template or a new version if it already exists.
        Uses ClientToken for idempotency to prevent duplicate versions.

        Args:
            aws_template: The AWS template configuration
            request: The associated request

        Returns:
            LaunchTemplateResult containing template ID, version, and metadata

        Raises:
            AWSValidationError: If the template configuration is invalid
            InfrastructureError: For AWS API errors
        """
        try:
            # Check if template specifies existing launch template to use
            if aws_template.launch_template_id:
                if self._has_overrides(aws_template):
                    return self._handle_existing_lt_with_overrides(aws_template, request)
                return self._use_existing_template_strategy(aws_template)

            return self._create_per_request_version(aws_template, request)

        except ClientError as e:
            error_msg = f"Failed to create/update launch template: {e.response['Error']['Message']}"
            self._logger.error(error_msg)
            raise InfrastructureError(error_msg)
        except Exception as e:
            error_msg = f"Unexpected error in launch template management: {e!s}"
            self._logger.error(error_msg)
            raise InfrastructureError(error_msg)

    def _create_per_request_version(
        self, aws_template: AWSTemplate, request: Request
    ) -> LaunchTemplateResult:
        """
        Create a new version of launch template for each request.
        This ensures each request gets its own template version for tracking.

        Args:
            aws_template: The AWS template configuration
            request: The associated request

        Returns:
            LaunchTemplateResult with template details
        """
        # Create launch template data
        launch_template_data = self._create_launch_template_data(aws_template, request)

        # Get the launch template name
        if self.config_port is None:
            raise AWSConfigurationError(
                "config_port must be injected before calling _create_per_request_version"
            )
        launch_template_name = (
            f"{self.config_port.get_resource_prefix('launch_template')}"
            f"{request.request_id}-{aws_template.template_id}"
        )

        # Generate a deterministic client token for idempotency
        client_token = self._generate_client_token(request, aws_template)

        # First try to describe the launch template to see if it exists
        try:
            existing_template = self._call(
                self.aws_client.ec2_client.describe_launch_templates,
                "describe_launch_templates",
                operation_type="read_only",
                LaunchTemplateNames=[launch_template_name],
            )

            # Template exists — reuse the default version, no new version needed for same config.
            # Guard against templates that are in a deleting/invalid state by catching
            # InvalidLaunchTemplateId errors on reuse and falling through to creation.
            try:
                template_id = existing_template["LaunchTemplates"][0]["LaunchTemplateId"]
                default_version = str(
                    existing_template["LaunchTemplates"][0]["DefaultVersionNumber"]
                )
                self._logger.info(
                    "Launch template %s exists (id=%s), reusing default version %s",
                    launch_template_name,
                    template_id,
                    default_version,
                )
                return LaunchTemplateResult(
                    template_id=template_id,
                    version=default_version,
                    template_name=launch_template_name,
                    is_new_template=False,
                    is_new_version=False,
                )
            except ClientError as reuse_err:
                reuse_code = reuse_err.response["Error"]["Code"]
                if reuse_code in (
                    "InvalidLaunchTemplateId.NotFound",
                    "InvalidLaunchTemplateId.Malformed",
                    "InvalidLaunchTemplateId.VersionNotFound",
                ):
                    self._logger.warning(
                        "Launch template %s appears to be in a deleting/invalid state (%s)"
                        " — falling through to create a new one",
                        launch_template_name,
                        reuse_code,
                    )
                    # Fall through to creation below
                else:
                    raise

        except ClientError as e:
            if e.response["Error"]["Code"] != "InvalidLaunchTemplateName.NotFoundException":
                # Some other error — propagate
                raise

        # Template doesn't exist (or was in a deleting state) — create it
        return self._create_new_launch_template(
            launch_template_name,
            launch_template_data,
            client_token,
            request,
            aws_template,
        )

    def _use_existing_template_strategy(self, aws_template: AWSTemplate) -> LaunchTemplateResult:
        """
        Use an existing launch template specified in the template configuration.

        Describe is best-effort for IAM-denial codes
        (UnauthorizedOperation, AccessDenied, AccessDeniedException) and for
        InvalidLaunchTemplateId.NotFound: warn and return id/version as-is so
        downstream fleet/RunInstances calls surface a real failure if the LT
        is genuinely unusable. Other ClientError codes (Throttling, 5xx)
        propagate so the outer wrapper can retry.

        Args:
            aws_template: The AWS template configuration with launch_template_id

        Returns:
            LaunchTemplateResult with existing template details
        """
        template_id = aws_template.launch_template_id or ""
        version = aws_template.launch_template_version or "$Latest"

        try:
            response = self._call(
                self.aws_client.ec2_client.describe_launch_templates,
                "describe_launch_templates",
                operation_type="read_only",
                LaunchTemplateIds=[template_id],
            )
            template_name = response["LaunchTemplates"][0]["LaunchTemplateName"]
            self._logger.info("Using existing launch template %s version %s", template_id, version)
            return LaunchTemplateResult(
                template_id=template_id,
                version=version,
                template_name=template_name,
                is_new_template=False,
                is_new_version=False,
            )
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code not in (
                "UnauthorizedOperation",
                "AccessDenied",
                "AccessDeniedException",
                "InvalidLaunchTemplateId.NotFound",
            ):
                raise
            self._logger.warning(
                "Could not describe launch template %s (%s); using id/version as-is: %s",
                template_id,
                code or "ClientError",
                e,
            )
            return LaunchTemplateResult(
                template_id=template_id,
                version=version,
                template_name="",
                is_new_template=False,
                is_new_version=False,
            )

    def _has_overrides(self, aws_template: AWSTemplate) -> bool:
        """Return True if any override field is non-None on the template."""
        # getattr: iterates _OVERRIDE_FIELDS dynamically; ebs_optimized is optional on AWSTemplate
        return any(getattr(aws_template, field, None) is not None for field in _OVERRIDE_FIELDS)

    def inspect_launch_template(self, launch_template_id: str, version: str) -> LTInspection:
        """Read the given LT version's networking and market options.

        ``networking`` is HAS_NETWORKING when NetworkInterfaces, SubnetId, or
        SecurityGroupIds are set inside LaunchTemplateData, NO_NETWORKING
        otherwise, and UNKNOWN_UNAUTHORIZED when the describe call is denied by
        IAM (caller must decide fallback). ``sets_market_options`` tells whether
        the version sets InstanceMarketOptions, None when it could not be read.
        """
        try:
            response = self._call(
                self.aws_client.ec2_client.describe_launch_template_versions,
                "describe_launch_template_versions",
                operation_type="read_only",
                LaunchTemplateId=launch_template_id,
                Versions=[version],
            )
            lt_data = response["LaunchTemplateVersions"][0]["LaunchTemplateData"]
            networking = (
                LTNetworkingState.HAS_NETWORKING
                if (
                    lt_data.get("NetworkInterfaces")
                    or lt_data.get("SubnetId")
                    or lt_data.get("SecurityGroupIds")
                )
                else LTNetworkingState.NO_NETWORKING
            )
            return LTInspection(
                networking=networking,
                sets_market_options=bool(lt_data.get("InstanceMarketOptions")),
            )
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in ("UnauthorizedOperation", "AccessDenied", "AccessDeniedException"):
                self._logger.warning(
                    "Cannot describe LT %s v%s for inspection (%s); "
                    "assuming LT owns networking and market options: %s",
                    launch_template_id,
                    version,
                    code,
                    e,
                )
                return LTInspection(
                    networking=LTNetworkingState.UNKNOWN_UNAUTHORIZED, sets_market_options=None
                )
            raise

    def _create_new_lt_version(
        self, aws_template: AWSTemplate, request: Request
    ) -> LaunchTemplateResult:
        """Create a new version of an existing launch template with override fields applied."""
        template_id = aws_template.launch_template_id or ""

        # Build data dict from non-None override fields only
        lt_data: dict[str, Any] = {}

        if aws_template.machine_image:
            lt_data["ImageId"] = aws_template.machine_image

        if aws_template.machine_types and len(aws_template.machine_types) == 1:
            lt_data["InstanceType"] = next(iter(aws_template.machine_types.keys()))

        if aws_template.subnet_ids:
            network_interface: dict[str, Any] = {
                "DeviceIndex": 0,
                "SubnetId": aws_template.subnet_ids[0],
                "AssociatePublicIpAddress": True,
            }
            if aws_template.security_group_ids:
                network_interface["Groups"] = aws_template.security_group_ids
            lt_data["NetworkInterfaces"] = [network_interface]
        elif aws_template.security_group_ids:
            lt_data["SecurityGroupIds"] = aws_template.security_group_ids

        if aws_template.machine_ssh_key:
            lt_data["KeyName"] = aws_template.machine_ssh_key

        if aws_template.machine_bootstrap:
            lt_data["UserData"] = base64.b64encode(
                aws_template.machine_bootstrap.encode("utf-8")
            ).decode("ascii")

        if aws_template.machine_role:
            lt_data["IamInstanceProfile"] = {
                "Name": self._extract_instance_profile_name(aws_template.machine_role)
            }

        # getattr: ebs_optimized is an optional attribute not declared on AWSTemplate
        ebs_optimized = getattr(aws_template, "ebs_optimized", None)
        if ebs_optimized is not None:
            lt_data["EbsOptimized"] = ebs_optimized

        if aws_template.monitoring_enabled is not None:
            lt_data["Monitoring"] = {"Enabled": aws_template.monitoring_enabled}

        root_size = aws_template.machine_disk_size_gb
        if root_size is not None:
            volume_type = aws_template.machine_disk_type
            ebs: dict[str, Any] = {
                "VolumeSize": root_size,
                "VolumeType": volume_type,
                "DeleteOnTermination": True,
            }
            iops = aws_template.iops
            if iops is not None and volume_type in ["io1", "io2", "gp3"]:
                ebs["Iops"] = iops
            lt_data["BlockDeviceMappings"] = [{"DeviceName": "/dev/xvda", "Ebs": ebs}]

        response = self._call(
            self.aws_client.ec2_client.create_launch_template_version,
            "create_launch_template_version",
            LaunchTemplateId=template_id,
            VersionDescription=f"Override for request {request.request_id}",
            LaunchTemplateData=lt_data,
            ClientToken=self._generate_version_client_token(
                request, aws_template, lt_data, uuid.uuid4().hex
            ),
        )

        version_info = response["LaunchTemplateVersion"]
        new_version = str(version_info["VersionNumber"])
        template_name = version_info.get("LaunchTemplateName", template_id)

        self._logger.info(
            "Created new version %s of launch template %s for request %s",
            new_version,
            template_id,
            request.request_id,
        )

        # The launch template belongs to the user: it is deliberately not tagged
        # as ORB-managed, so ORB cleanup can never delete it.
        return LaunchTemplateResult(
            template_id=template_id,
            version=new_version,
            template_name=template_name,
            is_new_template=False,
            is_new_version=True,
            override_version=new_version,
        )

    def _get_lt_update_failure_mode(self) -> str:
        """Read on_update_failure from AWSProviderConfig, defaulting to 'warn_on_iam_denial'.

        Reads via aws_client.get_selected_aws_provider_config() because the
        generic config_port.get_provider_config() returns the cross-provider
        ProviderConfig schema, which does not carry AWS-specific fields like
        launch_template.on_update_failure.
        """
        try:
            if self.aws_client is None:
                return "warn_on_iam_denial"
            aws_config = self.aws_client.get_selected_aws_provider_config()
            if aws_config is not None and hasattr(aws_config, "launch_template"):
                mode = aws_config.launch_template.on_update_failure
                if mode in ("fail", "warn", "warn_on_iam_denial"):
                    return mode
                if mode is not None:
                    self._logger.warning("Unknown on_update_failure %r; using default", mode)
        except Exception as e:
            self._logger.debug("Could not read on_update_failure from config: %s", e)
        return "warn_on_iam_denial"

    def _handle_existing_lt_with_overrides(
        self, aws_template: AWSTemplate, request: Request
    ) -> LaunchTemplateResult:
        """Create a new LT version with overrides; behaviour on failure controlled by on_update_failure.

        on_update_failure modes:
        - fail: propagate any CreateLaunchTemplateVersion failure.
        - warn: log a warning and fall back to the existing LT on any AWS
          ClientError raised by CreateLaunchTemplateVersion. Errors from other
          AWS operations (e.g. tagging) and non-AWS exceptions (ORB bugs)
          propagate.
        - warn_on_iam_denial (default): like warn, but additionally bounded to
          IAM-denial codes (UnauthorizedOperation / AccessDenied /
          AccessDeniedException). Any other error propagates.

        Tag-step failures are not caught here; they follow the
        tagging.on_tag_failure contract via _tag_resource_safe.
        """
        # getattr: iterates _OVERRIDE_FIELDS dynamically; ebs_optimized is optional on AWSTemplate
        override_fields = [
            f for f in _OVERRIDE_FIELDS if getattr(aws_template, f, None) is not None
        ]
        self._logger.info(
            "Applying overrides %s to existing launch template %s",
            override_fields,
            aws_template.launch_template_id,
        )
        try:
            return self._create_new_lt_version(aws_template, request)
        except Exception as e:
            mode = self._get_lt_update_failure_mode()
            if mode == "fail":
                raise
            # warn and warn_on_iam_denial both require an AWS ClientError on
            # the CreateLaunchTemplateVersion call. Anything else (ORB bugs,
            # tag-step ClientErrors, non-AWS exceptions) propagates so
            # on_update_failure cannot mask unrelated faults.
            if not isinstance(e, ClientError):
                raise
            if e.operation_name != "CreateLaunchTemplateVersion":
                raise
            if mode == "warn_on_iam_denial":
                code = e.response.get("Error", {}).get("Code", "")
                if code not in (
                    "UnauthorizedOperation",
                    "AccessDenied",
                    "AccessDeniedException",
                ):
                    raise
            self._logger.warning(
                "Failed to create new launch template version for %s, "
                "falling back to existing template: %s",
                aws_template.launch_template_id,
                e,
            )
            return self._use_existing_template_strategy(aws_template)

    def _get_tag_failure_mode(self) -> str:
        """Read on_tag_failure from tagging config, defaulting to 'warn'."""
        try:
            if self.config_port is not None:
                provider_config = self.config_port.get_provider_config()
                if provider_config and hasattr(provider_config, "tagging"):
                    return provider_config.tagging.on_tag_failure
        except Exception as e:
            self._logger.debug("Could not read on_tag_failure from config: %s", e)
        return "warn"

    def _tag_resource_safe(
        self, resource_id: str, tags: list[dict[str, str]], resource_description: str = ""
    ) -> None:
        """Apply tags to a resource; behaviour on failure is controlled by on_tag_failure config."""
        try:
            self._call(
                self.aws_client.ec2_client.create_tags,
                "create_tags",
                Resources=[resource_id],
                Tags=tags,
            )
        except Exception as e:
            if self._get_tag_failure_mode() == "fail":
                raise
            self._logger.warning(
                "Failed to tag resource %s%s: %s",
                resource_id,
                f" ({resource_description})" if resource_description else "",
                e,
            )

    def _create_new_launch_template(
        self,
        template_name: str,
        template_data: dict[str, Any],
        client_token: str,
        request: Request,
        aws_template: AWSTemplate,
    ) -> LaunchTemplateResult:
        """
        Create a completely new launch template.

        Args:
            template_name: Name for the new template
            template_data: Launch template data
            client_token: Client token for idempotency
            request: The associated request
            aws_template: The AWS template configuration

        Returns:
            LaunchTemplateResult with new template details
        """
        self._logger.info(
            "Launch template %s does not exist. Creating new template.", template_name
        )

        # The AWS launch template ID does not exist until the create call returns,
        # so the tag carries the template name at create time.
        lt_tags = self._create_launch_template_tags(
            aws_template, request, resource_id=template_name
        )

        response = self._call(
            self.aws_client.ec2_client.create_launch_template,
            "create_launch_template",
            LaunchTemplateName=template_name,
            VersionDescription=f"Created for request {request.request_id}",
            LaunchTemplateData=template_data,
            ClientToken=client_token,  # Key for idempotency!
            TagSpecifications=[{"ResourceType": "launch-template", "Tags": lt_tags}],
        )

        launch_template = response["LaunchTemplate"]
        lt_id = launch_template["LaunchTemplateId"]
        self._logger.info("Created launch template %s", lt_id)

        # Re-tag with the AWS ID so the final orb:resource-id is the template ID.
        # If this call fails in warn mode, the tag keeps the template name.
        self._tag_resource_safe(
            lt_id,
            self._create_launch_template_tags(aws_template, request, resource_id=lt_id),
            resource_description="launch-template",
        )

        return LaunchTemplateResult(
            template_id=lt_id,
            version=str(launch_template["LatestVersionNumber"]),
            template_name=template_name,
            is_new_template=True,
            is_new_version=True,
        )

    def _prepare_template_context(self, template: AWSTemplate, request: Request) -> dict[str, Any]:
        """Prepare context with all computed values for template rendering."""

        # Get package name for CreatedBy tag
        created_by = "open-resource-broker"
        if self.config_port:
            try:
                package_info = self.config_port.get_package_info()
                created_by = package_info.get("name", "open-resource-broker")
            except Exception as e:
                self._logger.debug("Could not get package name from config port: %s", e)

        # Process custom tags
        custom_tags = []
        if template.tags:
            custom_tags = [{"key": str(k), "value": str(v)} for k, v in template.tags.items()]

        # Get instance name
        if self.config_port is None:
            raise AWSConfigurationError(
                "config_port must be injected before calling _prepare_template_context"
            )
        instance_name = f"{self.config_port.get_resource_prefix('instance')}{request.request_id}"

        return {
            # Basic values
            "image_id": template.machine_image,
            "instance_type": (
                next(iter(template.machine_types.keys()))
                if template.machine_types
                else template.machine_type or "t3.medium"
            ),
            "request_id": str(request.request_id),
            "template_id": str(template.template_id),
            "instance_name": instance_name,
            # Network configuration
            "subnet_id": (
                template.subnet_id
                if hasattr(template, "subnet_id") and template.subnet_id
                else None
            ),
            "security_group_ids": template.security_group_ids or [],
            "associate_public_ip": True,
            # Optional configurations
            "key_name": (
                template.machine_ssh_key
                if hasattr(template, "machine_ssh_key") and template.machine_ssh_key
                else None
            ),
            "user_data": (
                template.machine_bootstrap
                if hasattr(template, "machine_bootstrap") and template.machine_bootstrap
                else None
            ),
            "instance_profile": (
                self._extract_instance_profile_name(template.machine_role)
                if hasattr(template, "machine_role") and template.machine_role
                else None
            ),
            # getattr: ebs_optimized is an optional attribute not declared on AWSTemplate
            "ebs_optimized": (getattr(template, "ebs_optimized", None)),
            "monitoring_enabled": (
                template.monitoring_enabled
                if hasattr(template, "monitoring_enabled")
                and template.monitoring_enabled is not None
                else None
            ),
            # Block device configuration
            "root_device_volume_size": (
                template.machine_disk_size_gb
                if hasattr(template, "machine_disk_size_gb")
                and template.machine_disk_size_gb is not None
                else None
            ),
            "volume_type": (
                template.machine_disk_type
                if hasattr(template, "machine_disk_type") and template.machine_disk_type
                else "gp3"
            ),
            "iops": (
                template.iops if hasattr(template, "iops") and template.iops is not None else None
            ),
            # Conditional flags
            "has_subnet": hasattr(template, "subnet_id") and bool(template.subnet_id),
            "has_security_groups": bool(template.security_group_ids),
            "has_key_name": hasattr(template, "machine_ssh_key") and bool(template.machine_ssh_key),
            "has_user_data": hasattr(template, "machine_bootstrap")
            and bool(template.machine_bootstrap),
            "has_instance_profile": bool(template.machine_role),
            "has_ebs_optimized": getattr(template, "ebs_optimized", None) is not None,
            "has_monitoring": hasattr(template, "monitoring_enabled")
            and template.monitoring_enabled is not None,
            "has_root_device_volume_size": hasattr(template, "machine_disk_size_gb")
            and template.machine_disk_size_gb is not None,
            "has_iops": hasattr(template, "iops") and template.iops is not None,
            "has_custom_tags": bool(custom_tags),
            # Dynamic values
            "created_by": created_by,
            "custom_tags": custom_tags,
        }

    def _create_launch_template_data(
        self, aws_template: AWSTemplate, request: Request
    ) -> dict[str, Any]:
        """
        Create launch template data from AWS template configuration with native spec support.

        Args:
            aws_template: The AWS template configuration
            request: The associated request

        Returns:
            Dictionary containing launch template data
        """
        # Try native spec processing first
        if self.aws_native_spec_service:
            native_spec = self.aws_native_spec_service.process_launch_template_spec(
                aws_template, request
            )
            if native_spec:
                self._logger.info(
                    "Using native launch template spec for template %s",
                    aws_template.template_id,
                )
                return native_spec

            # Use template-driven approach with native spec service
            context = self._prepare_template_context(aws_template, request)
            return self.aws_native_spec_service.render_default_spec("launch-template", context)

        # Fallback to legacy logic when native spec service is not available
        return self._create_launch_template_data_legacy(aws_template, request)

    def _create_launch_template_data_legacy(
        self, aws_template: AWSTemplate, request: Request
    ) -> dict[str, Any]:
        """
        Create launch template data using legacy logic.

        Args:
            aws_template: The AWS template configuration
            request: The associated request

        Returns:
            Dictionary containing launch template data
        """
        # AMI ID is resolved by AWSProvisioningAdapter._resolve_template_image() before this point
        # When an existing launch_template_id is set, image_id is optional (the LT already has one).
        image_id = aws_template.machine_image
        if not image_id and not aws_template.launch_template_id:
            error_msg = f"Template {aws_template.template_id} has no image_id specified"
            self._logger.error(error_msg)
            raise AWSValidationError(error_msg)

        # Log the image_id being used
        self._logger.info("Creating launch template with resolved image_id: %s", image_id)

        launch_template_data: dict[str, Any] = {
            "InstanceType": (
                next(iter(aws_template.machine_types.keys()))
                if aws_template.machine_types
                else aws_template.machine_type or "t3.medium"
            ),
            "TagSpecifications": [
                {
                    "ResourceType": "instance",
                    "Tags": self._create_instance_tags_safe(aws_template, request),
                }
            ],
        }

        if image_id:
            launch_template_data["ImageId"] = image_id

        # Add optional configurations
        if aws_template.subnet_id:
            network_interface: dict[str, Any] = {
                "DeviceIndex": 0,
                "SubnetId": aws_template.subnet_id,
                "AssociatePublicIpAddress": True,
            }
            if aws_template.security_group_ids:
                network_interface["Groups"] = aws_template.security_group_ids
            launch_template_data["NetworkInterfaces"] = [network_interface]
        elif aws_template.security_group_ids:
            launch_template_data["SecurityGroupIds"] = aws_template.security_group_ids

        if aws_template.machine_ssh_key:
            launch_template_data["KeyName"] = aws_template.machine_ssh_key

        if aws_template.machine_bootstrap:
            # AWS requires user data to be Base64 encoded
            encoded_user_data = base64.b64encode(
                aws_template.machine_bootstrap.encode("utf-8")
            ).decode("ascii")
            launch_template_data["UserData"] = encoded_user_data

        if aws_template.machine_role:
            # Extract instance profile name from ARN if needed
            instance_profile_name = aws_template.machine_role
            if instance_profile_name.startswith("arn:aws:iam::"):
                # Extract the role name from the ARN
                # ARN format: arn:aws:iam::account-id:role/role-name
                instance_profile_name = instance_profile_name.split("/")[-1]
            launch_template_data["IamInstanceProfile"] = {"Name": instance_profile_name}

        # Add EBS optimization if specified
        # getattr: ebs_optimized is an optional attribute not declared on AWSTemplate
        ebs_optimized = getattr(aws_template, "ebs_optimized", None)
        if ebs_optimized is not None:
            launch_template_data["EbsOptimized"] = ebs_optimized

        # Add monitoring if specified
        if (
            hasattr(aws_template, "monitoring_enabled")
            and aws_template.monitoring_enabled is not None
        ):
            launch_template_data["Monitoring"] = {"Enabled": aws_template.monitoring_enabled}

        # Add block device mappings for root volume if specified
        if (
            hasattr(aws_template, "machine_disk_size_gb")
            and aws_template.machine_disk_size_gb is not None
        ):
            volume_type = aws_template.machine_disk_type
            self._logger.info(
                "Adding block device mapping: volume_size=%s, volume_type=%s",
                aws_template.machine_disk_size_gb,
                volume_type,
            )
            block_device_mapping = {
                "DeviceName": "/dev/xvda",
                "Ebs": {
                    "VolumeSize": aws_template.machine_disk_size_gb,
                    "VolumeType": volume_type,
                    "DeleteOnTermination": True,
                },
            }

            # Add IOPS if specified and volume type supports it
            if (
                hasattr(aws_template, "iops")
                and aws_template.iops is not None
                and volume_type in ["io1", "io2", "gp3"]
            ):
                block_device_mapping["Ebs"]["Iops"] = aws_template.iops

            launch_template_data["BlockDeviceMappings"] = [block_device_mapping]

        return launch_template_data

    def _create_instance_tags_safe(
        self, aws_template: AWSTemplate, request: Request
    ) -> list[dict[str, str]]:
        """Return instance tags, falling back to empty list on any failure."""
        try:
            return self._create_instance_tags(aws_template, request)
        except Exception as e:
            self._logger.warning("Failed to build instance tags, using empty list: %s", e)
            return []

    def _create_instance_tags(
        self, aws_template: AWSTemplate, request: Request, provider_api: str = "LaunchTemplate"
    ) -> list[dict[str, str]]:
        """
        Create instance tags for the launch template.

        Args:
            aws_template: The AWS template configuration
            request: The associated request
            provider_api: The AWS API name to record in orb:provider-api tag

        Returns:
            List of tag dictionaries
        """
        # Get instance name
        if self.config_port is None:
            raise AWSConfigurationError(
                "config_port must be injected before calling _create_instance_tags"
            )
        instance_name = f"{self.config_port.get_resource_prefix('instance')}{request.request_id}"

        user_tags: list[dict[str, str]] = [{"Key": "Name", "Value": instance_name}]
        if aws_template.tags:
            user_tags.extend([{"Key": k, "Value": str(v)} for k, v in aws_template.tags.items()])

        return merge_tags(
            user_tags,
            build_system_tags(
                request_id=str(request.request_id),
                template_id=str(aws_template.template_id),
                provider_api=provider_api,
            ),
        )

    def _create_launch_template_tags(
        self,
        aws_template: AWSTemplate,
        request: Request,
        *,
        resource_id: Optional[str] = None,
    ) -> list[dict[str, str]]:
        """
        Create tags for the launch template resource itself.

        Args:
            aws_template: The AWS template configuration
            request: The associated request
            resource_id: Value for the orb:resource-id tag (template name or ID).
                Omitted from the tags when not given.

        Returns:
            List of tag dictionaries
        """
        if self.config_port is None:
            raise AWSConfigurationError(
                "config_port must be injected before calling _create_launch_template_tags"
            )
        template_name = (
            f"{self.config_port.get_resource_prefix('launch_template')}"
            f"{request.request_id}-{aws_template.template_id}"
        )

        return merge_tags(
            [{"Key": "Name", "Value": template_name}],
            build_system_tags(
                request_id=str(request.request_id),
                template_id=str(aws_template.template_id),
                provider_api="LaunchTemplate",
                resource_id=resource_id,
            ),
        )

    def _extract_instance_profile_name(self, instance_profile: str) -> str:
        """
        Extract instance profile name from ARN if needed.

        Args:
            instance_profile: Instance profile ARN or name

        Returns:
            Instance profile name (without ARN prefix)
        """
        if instance_profile and instance_profile.startswith("arn:aws:iam::"):
            # Extract the role name from the ARN
            # ARN format: arn:aws:iam::account-id:role/role-name
            return instance_profile.rsplit("/", maxsplit=1)[-1]
        return instance_profile

    def _generate_client_token(self, request: Request, aws_template: AWSTemplate) -> str:
        """
        Generate a deterministic client token for idempotency.

        Args:
            request: The associated request
            aws_template: The AWS template configuration

        Returns:
            Client token string
        """
        # Generate a deterministic client token based on the request ID, template ID, and image ID
        # (or launch_template_id when image_id is absent).
        # This ensures idempotency - identical requests will return the same result
        image_or_lt = aws_template.machine_image or aws_template.launch_template_id or ""
        token_input = f"{request.request_id}:{aws_template.template_id}:{image_or_lt}"
        # Truncate to 32 chars
        return hashlib.sha256(token_input.encode()).hexdigest()[:32]

    def _generate_version_client_token(
        self,
        request: Request,
        aws_template: AWSTemplate,
        version_data: dict[str, Any],
        call_nonce: str,
    ) -> str:
        """Idempotency token for one ``CreateLaunchTemplateVersion`` call.

        The token is fixed for a logical call, so a retry after a lost response
        creates no second version, and it carries a per-call nonce so a later call
        for the same request never replays a version that has since been deleted.
        The version data is part of the token: changed data for the same request
        yields a different token instead of ``IdempotentParameterMismatch``. The
        ``ltv:`` prefix keeps it distinct from the token used for
        ``CreateLaunchTemplate``.
        """
        data_digest = hashlib.sha256(
            json.dumps(version_data, sort_keys=True, default=str, separators=(",", ":")).encode()
        ).hexdigest()
        token_input = (
            f"ltv:{request.request_id}:{aws_template.template_id}:"
            f"{aws_template.launch_template_id or ''}:{data_digest}:{call_nonce}"
        )
        return hashlib.sha256(token_input.encode()).hexdigest()[:32]
