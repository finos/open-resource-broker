"""RunInstances configuration builder.

Encapsulates all config-construction logic for RunInstances API calls: the
template context handed to the native spec renderer, native-spec processing with
merge support, and the legacy fallback used when no native spec service exists.
"""

from datetime import datetime, timezone
from typing import Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.domain.base.ports.config_sections_port import ConfigSectionsPort
from orb.domain.request.aggregate import Request
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import (
    AWSValidationError,
)
from orb.providers.aws.infrastructure.handlers.shared.base_config_builder import (
    BaseConfigBuilder,
    default_capacity_type,
)
from orb.providers.aws.infrastructure.launch_template.manager import (
    AWSLaunchTemplateManager,
    LTNetworkingState,
)
from orb.providers.aws.infrastructure.tags import build_system_tags, merge_tags
from orb.providers.aws.utilities.config_guard import require_config_sections

_DEFAULT_PACKAGE_NAME = "open-resource-broker"


class RunInstancesConfigBuilder(BaseConfigBuilder):
    """Builds the run_instances API parameters from a template and request.

    RunInstances launches ``MinCount=1`` to ``MaxCount=requested_count`` instances
    of one market type; unlike the fleet APIs it has no on-demand/spot split.
    """

    def __init__(
        self,
        native_spec_service: Optional[Any],
        config_port: Optional[ConfigSectionsPort],
        logger: LoggingPort,
        launch_template_manager: AWSLaunchTemplateManager,
    ) -> None:
        super().__init__(native_spec_service, config_port, logger)
        self._launch_template_manager = launch_template_manager

    def _api_key(self) -> str:
        return "runinstances"

    def _inject_launch_template(
        self,
        native_spec: dict[str, Any],
        template: AWSTemplate,
        lt_id: str,
        lt_version: str,
    ) -> None:
        launch_template = native_spec.setdefault("LaunchTemplate", {})
        launch_template["LaunchTemplateId"] = lt_id
        launch_template["Version"] = lt_version

    def build(
        self,
        template: AWSTemplate,
        request: Request,
        lt_id: str,
        lt_version: str,
    ) -> dict[str, Any]:
        """Build the run_instances API parameters.

        Does not use the base ``_process_native_spec`` / ``_render_default``: those
        build the context once each, and the default render must reuse the context
        of the merge attempt (same timestamp), so the context is built once here.
        """
        if not self._native_spec_service:
            return self._build_legacy(template, request, lt_id, lt_version)

        context = self._prepare_template_context(template, request)
        context.update({"launch_template_id": lt_id, "launch_template_version": lt_version})

        native_spec = self._native_spec_service.process_provider_api_spec_with_merge(
            template, request, self._api_key(), context
        )
        if native_spec:
            self._inject_launch_template(native_spec, template, lt_id, lt_version)
            if "MinCount" not in native_spec:
                native_spec["MinCount"] = 1
            if "MaxCount" not in native_spec:
                native_spec["MaxCount"] = request.requested_count
            self._logger.info(
                "Using native provider API spec with merge for RunInstances template %s",
                template.template_id,
            )
            return native_spec

        return self._native_spec_service.render_default_spec(self._api_key(), context)

    # ------------------------------------------------------------------
    # Template context
    # ------------------------------------------------------------------

    def _package_name(self) -> str:
        if self._config_port:
            try:
                package_info = self._config_port.get_package_info()
                return package_info.get("name", _DEFAULT_PACKAGE_NAME)
            except Exception as e:
                self._logger.debug("Could not get package name from config port: %s", e)
        return _DEFAULT_PACKAGE_NAME

    def _prepare_base_context(
        self, template: AWSTemplate, request_id: str, requested_count: int
    ) -> dict[str, Any]:
        return {
            "request_id": str(request_id),
            "template_id": str(template.template_id),
            "requested_count": requested_count,
            "min_count": 1,
            "max_count": requested_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "created_by": self._package_name(),
        }

    def _prepare_standard_tags(self, template: AWSTemplate, request_id: str) -> dict[str, Any]:
        base_tags = [
            {"key": "RequestId", "value": str(request_id)},
            {"key": "TemplateId", "value": str(template.template_id)},
            {"key": "CreatedBy", "value": self._package_name()},
            {"key": "CreatedAt", "value": datetime.now(timezone.utc).isoformat()},
        ]

        custom_tags = []
        if template.tags:
            custom_tags = [{"key": str(k), "value": str(v)} for k, v in template.tags.items()]

        return {
            "base_tags": base_tags,
            "custom_tags": custom_tags,
            "all_tags": base_tags + custom_tags,
            "has_custom_tags": bool(custom_tags),
        }

    def _prepare_standard_flags(self, template: AWSTemplate) -> dict[str, Any]:
        return {
            "has_subnets": bool(template.subnet_ids),
            "has_security_groups": bool(template.security_group_ids),
            "has_instance_types": bool(template.machine_types),
            "has_allocation_strategy": bool(template.allocation_strategy),
            "has_key_name": hasattr(template, "machine_ssh_key") and bool(template.machine_ssh_key),
            "has_user_data": hasattr(template, "machine_bootstrap")
            and bool(template.machine_bootstrap),
            "has_instance_profile": hasattr(template, "machine_role")
            and bool(template.machine_role),
            "has_ebs_optimized": hasattr(template, "ebs_optimized")
            and template.ebs_optimized is not None,  # type: ignore[attr-defined]  # ebs_optimized is not declared on AWSTemplate; it exists on the runtime object
            "has_monitoring": hasattr(template, "monitoring_enabled")
            and template.monitoring_enabled is not None,
        }

    def _prepare_template_context(self, template: AWSTemplate, request: Request) -> dict[str, Any]:
        """Prepare context with all computed values for template rendering."""
        context = self._prepare_base_context(
            template,
            str(request.request_id),
            request.requested_count,
        )
        context.update(self._prepare_standard_flags(template))
        context.update(self._prepare_standard_tags(template, str(request.request_id)))
        context.update(self._prepare_runinstances_specific_context(template, request))
        return context

    def _prepare_runinstances_specific_context(
        self, template: AWSTemplate, request: Request
    ) -> dict[str, Any]:
        sections = require_config_sections(
            self._config_port, "_prepare_runinstances_specific_context"
        )
        return {
            "instance_name": f"{sections.get_resource_prefix('instance')}{request.request_id}",
            "default_capacity_type": default_capacity_type(template.price_type),
            # A spot launch also creates a spot-instances-request that carries the tags.
            "tag_resource_types": (
                ["instance", "spot-instances-request"]
                if template.price_type == "spot"
                else ["instance"]
            ),
            "has_spot_options": template.price_type == "spot",
            "max_spot_price": (str(template.max_price) if template.max_price is not None else None),
        }

    # ------------------------------------------------------------------
    # Legacy construction
    # ------------------------------------------------------------------

    def _build_legacy(
        self,
        aws_template: AWSTemplate,
        request: Request,
        launch_template_id: str,
        launch_template_version: str,
    ) -> dict[str, Any]:
        """Create RunInstances parameters using legacy logic."""

        # Base parameters using launch template
        params = {
            "LaunchTemplate": {
                "LaunchTemplateId": launch_template_id,
                "Version": launch_template_version,
            },
            "MinCount": 1,
            "MaxCount": request.requested_count,
        }

        # Add instance type override if specified (overrides launch template)
        if aws_template.machine_types:
            # Use first machine type for RunInstances (single instance type only)
            params["InstanceType"] = next(iter(aws_template.machine_types.keys()))

        # Networking policy: if user supplies subnet_ids or security_group_ids
        # alongside a launch_template_id, inspect the LT to detect a collision.
        # If the LT already defines NetworkInterfaces/SubnetId/SecurityGroupIds,
        # raise a clear validation error (AWS would reject the combination).
        # If the LT has no networking, inject at the API level. If the describe
        # call is denied by IAM, log a warning and assume the LT owns networking
        # (safe default that avoids InvalidParameterCombination).
        if aws_template.launch_template_id:
            user_subnets = aws_template.subnet_ids or []
            user_sgs = aws_template.security_group_ids or []
            if user_subnets or user_sgs:
                lt_state = self._launch_template_manager.inspect_launch_template(
                    aws_template.launch_template_id,
                    launch_template_version,
                ).networking
                if lt_state == LTNetworkingState.HAS_NETWORKING:
                    raise AWSValidationError(
                        f"Launch template {aws_template.launch_template_id} already "
                        "defines networking (NetworkInterfaces, SubnetId, or "
                        "SecurityGroupIds). Remove subnet_ids/security_group_ids "
                        "from the template, or remove the conflicting fields from "
                        "the launch template."
                    )
                if lt_state == LTNetworkingState.NO_NETWORKING:
                    # LT has no networking — safe to inject at API level.
                    if aws_template.subnet_id:
                        params["SubnetId"] = aws_template.subnet_id
                    elif len(user_subnets) == 1:
                        params["SubnetId"] = user_subnets[0]
                    if user_sgs:
                        params["SecurityGroupIds"] = user_sgs
                # UNKNOWN_UNAUTHORIZED: assume LT owns networking, do not inject.

        # Add spot instance configuration if needed
        if aws_template.price_type == "spot":
            params["InstanceMarketOptions"] = {"MarketType": "spot"}

            if aws_template.max_price is not None:
                params["InstanceMarketOptions"]["SpotOptions"] = {  # type: ignore[index]  # __setitem__ declares value as str; the value passed is dict[str, str]
                    "MaxPrice": str(aws_template.max_price)
                }

        # Add additional tags for instances (beyond launch template)
        sections = require_config_sections(self._config_port, "_build_run_instances_params")
        instance_tags = merge_tags(
            [
                {
                    "Key": "Name",
                    "Value": f"{sections.get_resource_prefix('instance')}{request.request_id}",
                },
                *(
                    [{"Key": k, "Value": v} for k, v in aws_template.tags.items()]
                    if aws_template.tags
                    else []
                ),
            ],
            build_system_tags(
                request_id=str(request.request_id),
                template_id=str(aws_template.template_id),
                provider_api="RunInstances",
            ),
        )
        tag_specifications: list[dict[str, Any]] = [
            {"ResourceType": "instance", "Tags": instance_tags},
        ]
        if aws_template.price_type == "spot":
            tag_specifications.append(
                {"ResourceType": "spot-instances-request", "Tags": instance_tags}
            )

        params["TagSpecifications"] = tag_specifications

        return params
