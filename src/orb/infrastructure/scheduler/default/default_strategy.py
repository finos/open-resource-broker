"""Default scheduler strategy using native domain fields - no conversion needed."""

import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from orb.domain.template.template_aggregate import Template
from orb.infrastructure.scheduler.base.strategy import BaseSchedulerStrategy
from orb.infrastructure.scheduler.default.field_mapper import DefaultFieldMapper

if TYPE_CHECKING:
    from orb.domain.template.ports.template_defaults_port import TemplateDefaultsPort


class DefaultSchedulerStrategy(BaseSchedulerStrategy):
    """
    Default scheduler strategy using native domain fields.

    This strategy uses templates and data in their native domain format
    without any field mapping or conversion. It serves as:
    - Reference implementation for scheduler strategies
    - Testing baseline with pure domain objects
    - Simple integration for systems using domain format directly
    """

    def __init__(
        self,
        template_defaults_service: "TemplateDefaultsPort | None" = None,
        config_port: "Any | None" = None,
        logger: "Any | None" = None,
        provider_registry_service: "Any | None" = None,
        path_resolver: "Any | None" = None,
        config_value_port: Any = None,
        provider_config_port: Any = None,
        config_paths_port: Any = None,
    ) -> None:
        """Initialize the instance."""
        self._template_defaults_service = template_defaults_service
        self._init_base(
            config_port=config_port,
            logger=logger,
            provider_registry_service=provider_registry_service,
            path_resolver=path_resolver,
            config_value_port=config_value_port,
            provider_config_port=provider_config_port,
            config_paths_port=config_paths_port,
        )
        # Initialize field mapper
        self.field_mapper = DefaultFieldMapper()

    def get_scheduler_type(self) -> str:
        """Return the scheduler type identifier."""
        return "default"

    def get_scripts_directory(self) -> Path | None:
        """Default strategy has no scripts directory."""
        return None

    def _templates_filename_pattern_key(self) -> str:
        return "provider_type"

    def _templates_filename_fallback(self, provider_name: str, provider_type: str) -> str:
        return f"{provider_type}_templates.json"

    def load_templates_from_path(
        self, template_path: str, provider_override: Any = None
    ) -> list[dict[str, Any]]:
        """Load templates from a specific path."""
        if not os.path.exists(template_path):
            self.logger.debug("Template file not found: %s", template_path)
            return []

        from orb.infrastructure.template.configuration_manager import (
            TemplateConfigurationError,
        )

        try:
            import json

            with open(template_path) as f:
                data = json.load(f)

            file_scheduler_type = data.get("scheduler_type") if isinstance(data, dict) else None

            if file_scheduler_type and file_scheduler_type != self.get_scheduler_type():
                delegated = self._delegate_load_to_strategy(
                    file_scheduler_type, template_path, provider_override
                )
                if delegated is not None:
                    return delegated
                self.logger.warning(
                    "Could not delegate to '%s' strategy, loading best-effort without field mapping",
                    file_scheduler_type,
                )

            raw_templates = self._load_single_file_from_data(data, template_path)
            provider_name = provider_override or self._get_provider_name()
            templates = [self._apply_template_defaults(t, provider_name) for t in raw_templates]
            self.logger.debug("Loaded %d templates from %s", len(templates), template_path)
            return templates
        except FileNotFoundError:
            # Removed between the exists check and the read: treat as missing.
            self.logger.debug("Template file disappeared: %s", template_path)
            return []
        except TemplateConfigurationError:
            raise
        except Exception as e:
            raise TemplateConfigurationError(
                f"Cannot load templates file {template_path}: {e}",
                details={"path": template_path},
            ) from e

    def _load_single_file_from_data(
        self, data: Any, template_path: str = ""
    ) -> list[dict[str, Any]]:
        """Extract templates list from already-parsed JSON data."""
        return self._templates_from_data(data, template_path)

    def get_config_file_path(self) -> str:
        """Get config file path - using default configuration."""
        # Use default_config.json
        return self._paths_port.resolve_file("config", "default_config.json")

    def parse_template_config(self, raw_data: dict[str, Any]) -> Template:
        """
        Parse template using native domain fields - no conversion needed.

        Since the template data is already in domain format, we can create
        the Template object directly without any field mapping.
        """
        try:
            # Direct domain object creation - templates are in native format
            return Template(**raw_data)
        except Exception as e:
            # Provide helpful error message for debugging
            raise ValueError(f"Failed to create Template from data: {e}. Data: {raw_data}")

    def parse_request_data(self, raw_data: dict[str, Any]) -> dict[str, Any] | list[dict[str, Any]]:
        """
        Parse request data using native domain format - no conversion needed.

        Request data is expected to be in domain format already.
        """

        # Request Status
        if "requests" in raw_data:
            return [
                {"request_id": req.get("request_id") or req.get("requestId")}
                for req in raw_data["requests"]
            ]

        # Request Machines - handle nested format (both snake_case and HF camelCase):
        # {"template": {"template_id": ..., "machine_count": ...}}
        # {"template": {"templateId": ..., "machineCount": ...}}
        if "template" in raw_data:
            template_data = raw_data["template"]
            return {
                "template_id": template_data.get("template_id") or template_data.get("templateId"),
                "requested_count": template_data.get("machine_count")
                or template_data.get("machineCount", 1),
                "request_type": template_data.get("request_type")
                or template_data.get("requestType", "provision"),
                "metadata": raw_data.get("metadata", {}),
            }

        # Request Machines - flat format
        # Return as-is since it's already in domain format
        return {
            "template_id": raw_data.get("template_id"),
            "requested_count": raw_data.get("requested_count", raw_data.get("count", 1)),
            "request_type": raw_data.get("request_type", "provision"),
            "request_id": raw_data.get("request_id"),
            "metadata": raw_data.get("metadata", {}),
        }

    def format_templates_response(self, templates: list[Any]) -> dict[str, Any]:
        """
        Format domain Templates to native domain response format.

        Uses the new architecture-compliant method for consistency.
        """
        return {
            "templates": [self.format_template_for_display(template) for template in templates],
            "message": "Templates retrieved successfully",
            "success": True,
            "total_count": len(templates),
        }

    def format_template_for_display(self, template: Any) -> dict[str, Any]:
        """Format template for display, adding required schema fields."""
        d = template.to_dict()
        # Schema requires max_capacity (alias for the machine cap).  Accept
        # either the DTO's original field name or the renamed domain field.
        if "max_capacity" not in d:
            d["max_capacity"] = d.get("max_machines", d.get("max_instances", 1))
        # Schema requires instance_type - derive from machine_types if available
        if "instance_type" not in d:
            machine_types = d.get("machine_types", {})
            d["instance_type"] = next(iter(machine_types), "") if machine_types else ""
        return d

    def format_templates_for_dispatch(self, templates: list[dict]) -> list[dict]:
        """No conversion needed - use field mapper (identity mapping)."""
        return self.field_mapper.format_for_generation(templates)

    def format_request_status_response(self, requests: list[Any]) -> dict[str, Any]:
        """Format RequestDTOs with full operator-visible detail.

        Overrides the base implementation to include first_status_check,
        last_status_check, started_at, and completed_at as ISO 8601 strings.
        These are omitted by to_dict() at the default (non-verbose) level.
        """
        formatted = []
        for request in requests:
            if isinstance(request, dict):
                d = request
            elif hasattr(request, "to_dict"):
                d = request.to_dict(verbose=True)
            else:
                d = {}
            formatted.append(self._serialize_request_datetimes(d))
        return {
            "requests": formatted,
            "message": "Request status retrieved successfully",
            "count": len(requests),
        }

    @staticmethod
    def _serialize_request_datetimes(d: dict[str, Any]) -> dict[str, Any]:
        """Convert any datetime values in a request dict to ISO 8601 strings."""
        datetime_fields = (
            "created_at",
            "started_at",
            "completed_at",
            "first_status_check",
            "last_status_check",
        )
        result = dict(d)
        for field in datetime_fields:
            val = result.get(field)
            if isinstance(val, datetime):
                result[field] = val.isoformat()
        return result

    def format_machine_status_response(self, machines: list[Any]) -> dict[str, Any]:
        """Format machines to native domain response format with provider_data fields surfaced.

        Accepts both Machine aggregates and MachineDTOs (the REST path passes DTOs).
        Pulls region, availability_zone, vcpus, health_checks, and cloud_host_id from
        provider_data so operators see the full picture without digging into the raw dict.
        """
        return {
            "machines": [self._serialize_machine(m) for m in machines],
            "message": "Machine status retrieved successfully",
            "count": len(machines),
        }

    def _serialize_machine(self, machine: Any) -> dict[str, Any]:
        """Serialize a single machine (aggregate or DTO) to an operator-friendly dict."""
        if hasattr(machine, "model_dump"):
            # MachineDTO (Pydantic) — use mode="json" so datetimes become strings
            d = machine.model_dump(mode="json", exclude_none=True)
        elif hasattr(machine, "to_dict"):
            d = machine.to_dict()
        else:
            d = dict(machine) if machine else {}

        provider_data: dict[str, Any] = d.get("provider_data") or {}

        # Surface provider_data fields at the top level when present
        for key in ("region", "availability_zone", "vcpus", "health_checks"):
            val = provider_data.get(key)
            if val is not None and key not in d:
                d[key] = val

        # cloud_host_id: prefer the top-level DTO field, fall back to provider_data
        if not d.get("cloud_host_id"):
            val = provider_data.get("cloud_host_id")
            if val is not None:
                d["cloud_host_id"] = val

        return d

    def format_machine_details_response(self, machine_data: dict) -> dict:
        """Format machine details for the API detail endpoint.

        Returns every field on the source dict so adding a domain field to
        ``Machine`` automatically surfaces in the detail payload — no
        formatter update needed. ``id`` is kept as a legacy alias for
        ``machine_id``; ``provider`` is hard-stamped because the default
        strategy is the bound provider.
        """
        provider_data: dict[str, Any] = machine_data.get("provider_data") or {}
        machine_id = machine_data.get("machine_id") or machine_data.get("id")

        result: dict[str, Any] = {**machine_data}
        result["id"] = machine_id
        result["machine_id"] = machine_id
        result["provider"] = "default"
        result["provider_data"] = provider_data or None

        # Promote selected provider_data sub-fields to the top level when the
        # source dict did not already carry them — matches list endpoint shape.
        for key in ("region", "availability_zone", "vcpus", "health_checks"):
            if result.get(key) is None and provider_data.get(key) is not None:
                result[key] = provider_data[key]

        cloud_host_id = machine_data.get("cloud_host_id") or provider_data.get("cloud_host_id")
        if cloud_host_id is not None:
            result["cloud_host_id"] = cloud_host_id

        # Drop keys with None values — operators don't need null noise
        return {k: v for k, v in result.items() if v is not None}

    def should_log_to_console(self) -> bool:
        """Check if logs should be written to console for Default scheduler.

        Default scheduler is interactive, always log to console.
        """
        return True

    def format_error_response(self, error: Exception, context: dict[str, Any]) -> dict[str, Any]:
        """Format error response for Default scheduler (console + JSON)."""
        import traceback

        # Log error
        self.logger.error("Scheduler error: %s", error)
        if context.get("verbose"):
            traceback.print_exc()

        # Return JSON
        response = {"success": False, "error": str(error)}

        if context.get("verbose"):
            response["traceback"] = traceback.format_exc()

        return response

    def get_directory(self, file_type: str) -> str | None:
        """Get directory path for the given file type."""
        import os

        workdir = self.get_working_directory()

        if file_type in ["config", "template", "legacy"]:
            return os.path.join(workdir, "config")
        elif file_type == "log":
            return os.path.join(workdir, "logs")
        elif file_type in ["work", "data"]:
            return workdir
        else:
            return workdir

    def format_template_mutation_response(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Format template mutation response using snake_case keys."""
        return {
            "template_id": raw.get("template_id"),
            "status": raw.get("status"),
            "validation_errors": raw.get("validation_errors", []),
        }

    def format_request_response(self, request_data: Any) -> dict[str, Any]:
        """Format request creation response to native domain format."""
        request_dict = self._coerce_to_dict(request_data)

        # If this is a status/detail response, pass through the requests list and status
        if "requests" in request_dict:
            return {
                "requests": request_dict.get("requests", []),
                "status": request_dict.get("status", "complete"),
                "message": request_dict.get("message", "Status retrieved successfully"),
                "errors": request_dict.get("errors"),
            }

        # Get status and error info
        status = request_dict.get("status", "pending")
        error_message = request_dict.get("status_message") or request_dict.get("message")
        raw_id = request_dict.get("request_id", request_dict.get("requestId"))
        request_id = self._unwrap_request_id(raw_id)

        # Status-based message and response logic
        if status == "failed":
            return {
                "error": f"Request failed: {error_message or 'Unknown error'}",
                "request_id": request_id,
            }
        elif status == "cancelled":
            return {"error": "Request cancelled", "request_id": request_id}
        elif status == "timeout":
            return {"error": "Request timed out", "request_id": request_id}
        elif status == "partial":
            return {
                "warning": f"Request partially completed: {error_message or 'Some resources failed'}",
                "request_id": request_id,
            }
        elif status == "complete":
            return {"request_id": request_id, "message": "Request completed successfully"}
        elif status == "in_progress":
            return {"request_id": request_id, "message": "Request submitted successfully."}
        elif status == "pending":
            return {"request_id": request_id, "message": "Request submitted successfully."}
        else:
            return {
                "request_id": request_id,
                "message": request_dict.get("message", "Request status unknown"),
            }
