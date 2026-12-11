"""Maintenance sweep for ORB-managed launch templates that nothing uses any more.

When a whole resource is cancelled and its member instances cannot be read, ORB
keeps the launch template it created so it never deletes one that is still in
use. If no later return happens for that request the template stays behind. This
sweep finds such templates and deletes them. It is an explicit operator action,
not a background job: nothing here runs unless it is asked for.

A template is deleted only when every one of these holds:

* it carries the ``orb:managed-by`` tag (templates a user supplied never do),
* its name is exactly the one ORB generates: the resource prefix, the value of its
  ``orb:request-id`` tag, ``-`` and the value of its ``orb:template-id`` tag (a
  template that merely carries the tags, such as a user's own copy, is never
  deleted; when the resource prefix configuration is unavailable nothing is deleted),
* it is older than the minimum age, so a template created for a request that has
  not launched anything yet is not removed,
* no pending, running, stopping or stopped instance was launched from it and no
  instance carries its request id,
* no Auto Scaling group, EC2 Fleet or Spot Fleet request that is still active
  references it.

Every keep-or-delete decision is made, from lookups only, before the first delete.
A lookup that fails therefore aborts the sweep with nothing deleted: a template is
never deleted on incomplete information. A delete that fails part-way ends the
sweep with a report that lists what was deleted, what failed and what was left.

The sweep sees every ORB-generated template in the provider's account and region,
including those of other ORB installations that share them (the ``orb:managed-by``
tag is the same for all of them); only unused ones are deleted. Other regions need a
run per provider instance.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Iterable, Optional

from botocore.exceptions import ClientError

from orb.domain.base.ports import LoggingPort
from orb.providers.aws.resilience.call_executor import AWSCallExecutor
from orb.providers.base.strategy import ProviderOperation, ProviderResult

if TYPE_CHECKING:
    from orb.domain.base.ports import ConfigSectionsPort, ProviderConfigPort
    from orb.providers.aws.infrastructure.aws_client import AWSClient

MANAGED_BY_TAG = "orb:managed-by"
MANAGED_BY_VALUE = "open-resource-broker"
REQUEST_ID_TAG = "orb:request-id"
TEMPLATE_ID_TAG = "orb:template-id"

OPERATION_PARAMETERS = frozenset({"dry_run", "force", "min_age_hours"})
NOT_ORB_NAMED = "name is not ORB-generated"

DEFAULT_MIN_AGE_HOURS = 24
# A template created moments ago may belong to a request that has not launched
# anything yet. Anything younger than this is kept unless the caller forces it.
MIN_AGE_FLOOR_HOURS = 1

_LIVE_INSTANCE_STATES = ["pending", "running", "stopping", "stopped"]
_ACTIVE_FLEET_STATES = ["submitted", "active", "modifying"]


def _flag(operation: ProviderOperation, name: str, value: Any) -> Any:
    """An unset flag is False; a flag given as an explicit None stays None and is rejected."""
    return False if value is None and name not in operation.parameter_keys() else value


class SweepAborted(Exception):
    """A lookup failed, so nothing was deleted."""


class AWSLaunchTemplateSweepService:
    """Delete ORB-managed launch templates that no live resource uses."""

    def __init__(
        self,
        aws_client: "AWSClient",
        logger: LoggingPort,
        config_port: Optional["ConfigSectionsPort"] = None,
        provider_config_port: Optional["ProviderConfigPort"] = None,
    ) -> None:
        self._aws_client = aws_client
        self._logger = logger
        self._config_port = config_port
        self._provider_config_port = provider_config_port
        self._executor = AWSCallExecutor.for_client(aws_client, "launch_template_sweep", logger)

    async def cleanup_orphaned_templates(self, operation: ProviderOperation) -> ProviderResult:
        """Provider operation entry point (blocking AWS calls run in a worker thread)."""
        unknown = sorted(operation.parameter_keys() - OPERATION_PARAMETERS)
        if unknown:
            return ProviderResult.error_result(
                f"Unknown parameter(s): {', '.join(unknown)}. "
                f"Accepted: {', '.join(sorted(OPERATION_PARAMETERS))}",
                "INVALID_PARAMETERS",
            )
        try:
            dry_run = _strict_bool(_flag(operation, "dry_run", operation.dry_run), "dry_run")
            force = _strict_bool(_flag(operation, "force", operation.force), "force")
        except ValueError as exc:
            return ProviderResult.error_result(str(exc), "INVALID_PARAMETERS")
        min_age_hours = operation.min_age_hours
        if min_age_hours is None:
            min_age_hours = DEFAULT_MIN_AGE_HOURS
        if (
            not isinstance(min_age_hours, int)
            or isinstance(min_age_hours, bool)
            or min_age_hours < 0
        ):
            return ProviderResult.error_result(
                "min_age_hours must be a non-negative integer", "INVALID_PARAMETERS"
            )
        if min_age_hours < MIN_AGE_FLOOR_HOURS and not force:
            return ProviderResult.error_result(
                f"min_age_hours below {MIN_AGE_FLOOR_HOURS} can delete a template that an "
                "in-flight request has just created; pass force to allow it",
                "INVALID_PARAMETERS",
            )
        try:
            report = await asyncio.to_thread(
                self.sweep, dry_run=dry_run, min_age=timedelta(hours=min_age_hours)
            )
            report = {**await asyncio.to_thread(self._scope), **report}
        except SweepAborted as exc:
            return ProviderResult.error_result(
                f"Launch template sweep aborted, nothing was deleted: {exc}",
                "LAUNCH_TEMPLATE_SWEEP_ABORTED",
            )
        except Exception as exc:
            return ProviderResult.error_result(
                f"Launch template sweep failed: {exc}", "LAUNCH_TEMPLATE_SWEEP_FAILED"
            )
        if report.get("disabled") or report.get("refused"):
            code = (
                "LAUNCH_TEMPLATE_CLEANUP_DISABLED"
                if report.get("disabled")
                else "LAUNCH_TEMPLATE_CLEANUP_REFUSED"
            )
            return ProviderResult.error_result(report["message"], code).model_copy(
                update={"data": report}
            )
        if report.get("failed"):
            return ProviderResult.error_result(
                f"Deleted {len(report['deleted'])} launch template(s); "
                f"{len(report['failed'])} could not be deleted",
                "LAUNCH_TEMPLATE_SWEEP_PARTIAL",
            ).model_copy(update={"data": report})
        return ProviderResult.success_result(report, {"operation": "cleanup_orphaned_resources"})

    def _scope(self) -> dict[str, Any]:
        """The account and region the sweep covers, so the operator sees where it ran."""
        account_id: Optional[str]
        try:
            account_id = self._aws_client.sts_client.get_caller_identity().get("Account")
        except Exception as exc:
            self._logger.warning("Could not resolve the AWS account id: %s", exc)
            account_id = None
        return {
            "region": self._aws_client.region_name,
            "account_id": account_id,
        }

    # ------------------------------------------------------------------
    # Sweep
    # ------------------------------------------------------------------

    def sweep(self, *, dry_run: bool, min_age: timedelta) -> dict[str, Any]:
        """Return ``{"deleted", "would_delete", "kept", "failed"}`` for the ORB-managed templates."""
        if not self._cleanup_allowed():
            return {
                "deleted": [],
                "would_delete": [],
                "kept": [],
                "failed": [],
                "disabled": True,
                "message": "Launch template cleanup is disabled in the provider configuration",
            }
        prefix = self._name_prefix()
        if prefix is None:
            return {
                "deleted": [],
                "would_delete": [],
                "kept": [],
                "failed": [],
                "refused": True,
                "message": (
                    "Launch template cleanup cannot tell which templates ORB generated "
                    "without the resource prefix configuration; nothing was deleted"
                ),
            }
        dry_run = dry_run or self._configured_dry_run()

        templates = self._managed_templates()
        referenced = self._referenced_template_ids() if templates else set()
        now = datetime.now(timezone.utc)

        # Decide for every template first. A failed lookup raises here, before
        # anything has been deleted.
        to_delete: list[dict[str, str]] = []
        kept: list[dict[str, str]] = []
        for template in templates:
            lt_id = template["LaunchTemplateId"]
            name = template.get("LaunchTemplateName", lt_id)
            tags = {t["Key"]: t["Value"] for t in template.get("Tags", [])}
            request_id = tags.get(REQUEST_ID_TAG, "")
            entry = {"launch_template_id": lt_id, "name": name, "request_id": request_id}
            if not _is_orb_generated_name(name, prefix, request_id, tags.get(TEMPLATE_ID_TAG, "")):
                self._logger.info("Keeping launch template %s (%s): %s", lt_id, name, NOT_ORB_NAMED)
                kept.append({**entry, "reason": NOT_ORB_NAMED})
                continue
            reason = self._keep_reason(template, request_id, referenced, now, min_age)
            if reason:
                kept.append({**entry, "reason": reason})
            else:
                to_delete.append(entry)

        if dry_run:
            return {"deleted": [], "would_delete": to_delete, "kept": kept, "failed": []}

        deleted: list[dict[str, str]] = []
        failed: list[dict[str, str]] = []
        for entry in to_delete:
            try:
                self._delete_template(entry["launch_template_id"])
            except Exception as exc:
                self._logger.warning(
                    "Could not delete launch template %s: %s", entry["launch_template_id"], exc
                )
                failed.append({**entry, "error": str(exc)})
                continue
            self._logger.info("Deleted unused launch template %s", entry["name"])
            deleted.append(entry)
        return {"deleted": deleted, "would_delete": [], "kept": kept, "failed": failed}

    def _keep_reason(
        self,
        template: dict[str, Any],
        request_id: str,
        referenced: set[str],
        now: datetime,
        min_age: timedelta,
    ) -> str:
        """Return why a template must be kept, or an empty string when it may go."""
        created = template.get("CreateTime")
        if not isinstance(created, datetime):
            return "creation time unknown"
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if now - created < min_age:
            return "younger than the minimum age"
        lt_id = template["LaunchTemplateId"]
        if lt_id in referenced:
            return "referenced by an active group or fleet"
        if self._has_live_instances("tag:aws:ec2launchtemplate:id", lt_id):
            return "live instances were launched from it"
        if request_id and self._has_live_instances(f"tag:{REQUEST_ID_TAG}", request_id):
            return "its request still has live instances"
        return ""

    def _name_prefix(self) -> Optional[str]:
        """The configured launch template name prefix (may be empty), or None if unknown."""
        if self._config_port is None:
            return None
        prefix = self._config_port.get_resource_prefix("launch_template")
        return prefix if isinstance(prefix, str) else None

    # ------------------------------------------------------------------
    # AWS lookups (each raises SweepAborted on failure)
    # ------------------------------------------------------------------

    def _call(self, func: Any, name: str, operation_type: str = "read_only", **kwargs: Any) -> Any:
        return self._executor.execute(
            func,
            operation_type=operation_type,
            operation_name=name,
            preserve_client_error=True,
            log_response=False,
            **kwargs,
        )

    def _pages(self, func: Any, name: str, result_key: str, **kwargs: Any) -> Iterable[Any]:
        token: Optional[str] = None
        try:
            while True:
                page_kwargs = dict(kwargs)
                if token:
                    page_kwargs["NextToken"] = token
                response = self._call(func, name, **page_kwargs)
                yield from response.get(result_key, [])
                token = response.get("NextToken")
                if not isinstance(token, str) or not token:
                    return
        except Exception as exc:
            raise SweepAborted(f"{name} failed: {exc}") from exc

    def _managed_templates(self) -> list[dict[str, Any]]:
        return list(
            self._pages(
                self._aws_client.ec2_client.describe_launch_templates,
                "describe_launch_templates",
                "LaunchTemplates",
                Filters=[{"Name": f"tag:{MANAGED_BY_TAG}", "Values": [MANAGED_BY_VALUE]}],
            )
        )

    def _has_live_instances(self, filter_name: str, filter_value: str) -> bool:
        pages = self._pages(
            self._aws_client.ec2_client.describe_instances,
            "describe_instances",
            "Reservations",
            Filters=[
                {"Name": filter_name, "Values": [filter_value]},
                {"Name": "instance-state-name", "Values": _LIVE_INSTANCE_STATES},
            ],
            MaxResults=5,
        )
        return any(reservation.get("Instances") for reservation in pages)

    def _referenced_template_ids(self) -> set[str]:
        """Launch template ids used by Auto Scaling groups and active fleets."""
        ids: set[str] = set()

        for group in self._pages(
            self._aws_client.autoscaling_client.describe_auto_scaling_groups,
            "describe_auto_scaling_groups",
            "AutoScalingGroups",
        ):
            ids.update(_template_ids_of_group(group))

        for fleet in self._pages(
            self._aws_client.ec2_client.describe_fleets,
            "describe_fleets",
            "Fleets",
            Filters=[{"Name": "fleet-state", "Values": _ACTIVE_FLEET_STATES}],
        ):
            ids.update(_template_ids_of_configs(fleet.get("LaunchTemplateConfigs", [])))

        for request in self._pages(
            self._aws_client.ec2_client.describe_spot_fleet_requests,
            "describe_spot_fleet_requests",
            "SpotFleetRequestConfigs",
        ):
            if request.get("SpotFleetRequestState") in _ACTIVE_FLEET_STATES:
                config = request.get("SpotFleetRequestConfig", {})
                ids.update(_template_ids_of_configs(config.get("LaunchTemplateConfigs", [])))
        return ids

    def _delete_template(self, launch_template_id: str) -> None:
        try:
            self._call(
                self._aws_client.ec2_client.delete_launch_template,
                "delete_launch_template",
                operation_type="standard",
                LaunchTemplateId=launch_template_id,
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "InvalidLaunchTemplateId.NotFound":
                return
            raise

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def _cleanup_config(self) -> Any:
        from orb.providers.aws.infrastructure.handlers.launch_template_cleanup import (
            LaunchTemplateCleanupService,
        )

        return LaunchTemplateCleanupService(
            self._aws_client,
            self._provider_config_port,
            self._logger,
            config_sections_port=self._config_port,
        ).get_cleanup_config()

    def _cleanup_allowed(self) -> bool:
        cleanup = self._cleanup_config()
        return bool(cleanup.enabled and cleanup.delete_launch_template)

    def _configured_dry_run(self) -> bool:
        return bool(self._cleanup_config().dry_run)


def _is_orb_generated_name(name: str, prefix: str, request_id: str, template_id: str) -> bool:
    """True only for the exact name ORB generates for a request's launch template."""
    if not (request_id and template_id):
        return False
    return name == f"{prefix}{request_id}-{template_id}"


def _strict_bool(value: Any, name: str) -> bool:
    """Accept a real bool or exactly "true"/"false"; anything else is an error."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    raise ValueError(f"{name} must be true or false, got {value!r}")


def _template_ids_of_configs(configs: Iterable[dict[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for config in configs:
        spec = config.get("LaunchTemplateSpecification") or {}
        if spec.get("LaunchTemplateId"):
            ids.add(spec["LaunchTemplateId"])
    return ids


def _template_ids_of_group(group: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    direct = group.get("LaunchTemplate") or {}
    if direct.get("LaunchTemplateId"):
        ids.add(direct["LaunchTemplateId"])
    mixed = (group.get("MixedInstancesPolicy") or {}).get("LaunchTemplate") or {}
    spec = mixed.get("LaunchTemplateSpecification") or {}
    if spec.get("LaunchTemplateId"):
        ids.add(spec["LaunchTemplateId"])
    return ids
