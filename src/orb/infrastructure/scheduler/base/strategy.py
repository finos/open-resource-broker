"""Base scheduler strategy interface.

This module provides the base abstract class for all scheduler strategies,
ensuring consistent interface implementation across different scheduler types.
"""

import warnings
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

from orb.application.ports.scheduler_port import SchedulerPort
from orb.application.request.dto import RequestDTO
from orb.domain.base.ports import (
    ConfigPathsPort,
    ConfigSectionsPort,
    ConfigValuePort,
    ProviderConfigPort,
)

# Import from Application layer (correct Clean Architecture)
from orb.domain.base.ports.path_resolution_port import PathResolutionPort
from orb.domain.constants import PROVIDER_TYPE_AWS
from orb.domain.template.ports.template_defaults_port import TemplateDefaultsPort
from orb.infrastructure.template.dtos import TemplateDTO

if TYPE_CHECKING:
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.domain.base.ports.logging_port import LoggingPort


class BaseSchedulerStrategy(SchedulerPort, ABC):
    """Base class for all scheduler strategies.

    This abstract base class defines the common interface and behavior
    that all scheduler strategy implementations must provide.

    Inherits from SchedulerPort which defines all the required abstract methods.
    """

    _template_defaults_service: TemplateDefaultsPort | None = None

    def _init_base(
        self,
        config_port: "ConfigSectionsPort | None" = None,
        logger: "LoggingPort | None" = None,
        provider_registry_service: "ProviderRegistryService | None" = None,
        path_resolver: "PathResolutionPort | None" = None,
        config_value_port: "ConfigValuePort | None" = None,
        provider_config_port: "ProviderConfigPort | None" = None,
        config_paths_port: "ConfigPathsPort | None" = None,
    ) -> None:
        """Initialise base dependencies. Call from subclass __init__.

        The logger is resolved once here, so a strategy built without one still logs,
        but omitting it is deprecated: a future release will require an injected logger.
        """
        resolved: Any = logger
        if resolved is None:
            warnings.warn(
                f"{type(self).__name__} was built without a logger; pass logger=... "
                "(LoggingPort). A future release will require it.",
                DeprecationWarning,
                stacklevel=3,
            )
            from orb.infrastructure.logging.logger import get_logger

            resolved = get_logger(type(self).__module__)
        self._config_manager = config_port
        self._config_value_port = config_value_port
        self._provider_config_port = provider_config_port
        self._config_paths_port = config_paths_port
        self._logger = resolved
        self._provider_registry_service = provider_registry_service
        self._path_resolver = path_resolver

    @property
    def _value_port(self) -> "ConfigValuePort":
        """The value port; raises when the strategy was built without one."""
        if self._config_value_port is None:
            raise AttributeError("scheduler strategy has no ConfigValuePort")
        return self._config_value_port

    @property
    def _provider_port(self) -> "ProviderConfigPort":
        """The provider port; raises when the strategy was built without one."""
        if self._provider_config_port is None:
            raise AttributeError("scheduler strategy has no ProviderConfigPort")
        return self._provider_config_port

    @property
    def _paths_port(self) -> "ConfigPathsPort":
        """The paths port; raises when the strategy was built without one."""
        if self._config_paths_port is None:
            raise AttributeError("scheduler strategy has no ConfigPathsPort")
        return self._config_paths_port

    @property
    def config_manager(self) -> Any:
        """Configuration manager instance."""
        return self._config_manager

    @property
    def logger(self) -> Any:
        """Logger instance resolved at construction."""
        return self._logger

    def _get_provider_name(self) -> str:
        """Get the active provider instance name."""
        try:
            if self._provider_registry_service is None:
                return "default"
            selection_result = self._provider_registry_service.select_active_provider()
            return selection_result.provider_name
        except Exception as e:
            self.logger.warning("Failed to get provider instance name: %s", e)
            return "default"

    def _get_active_provider_type(self) -> str:
        """Get the active provider type."""
        try:
            if self._provider_registry_service is None:
                return PROVIDER_TYPE_AWS
            selection_result = self._provider_registry_service.select_active_provider()
            provider_type = selection_result.provider_type
            self.logger.debug("Active provider type: %s", provider_type)
            return provider_type
        except Exception as e:
            self.logger.warning("Failed to get active provider type, defaulting to 'aws': %s", e)
            return PROVIDER_TYPE_AWS

    def _load_single_file(self, template_path: str) -> list[dict[str, Any]]:
        """Load templates from a single file.

        Read and parse errors propagate to the caller. See
        ``_templates_from_data`` for the accepted file shapes.
        """
        import json

        with open(template_path) as f:
            data = json.load(f)
        return self._templates_from_data(data, template_path)

    def _templates_from_data(self, data: Any, template_path: str = "") -> list[dict[str, Any]]:
        """Extract the templates list from parsed templates-file data.

        Accepted shapes:

        * a dict whose ``templates`` value is a list -> that list
        * a top-level list -> the list itself
        * a dict without a ``templates`` key -> no templates (logged)

        Any other shape raises ``TemplateConfigurationError``.
        """
        from orb.infrastructure.template.configuration_manager import (
            TemplateConfigurationError,
        )

        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            if "templates" not in data:
                self.logger.warning(
                    "Templates file %s has no 'templates' key; no templates loaded",
                    template_path,
                )
                return []
            templates = data["templates"]
            if not isinstance(templates, list):
                raise TemplateConfigurationError(
                    f"Invalid templates file {template_path}: 'templates' must be a list",
                    details={"path": template_path},
                )
            return templates
        raise TemplateConfigurationError(
            f"Invalid templates file {template_path}: expected a JSON object or list",
            details={"path": template_path},
        )

    def get_storage_base_path(self) -> str:
        """Get storage base path within working directory."""
        import os

        workdir = self.get_working_directory()
        return os.path.join(workdir, "data")

    def get_exit_code_for_status(self, status: str) -> int:
        """Get appropriate exit code for request status."""
        problem_statuses = ["failed", "cancelled", "timeout", "partial"]
        return 1 if status in problem_statuses else 0

    def format_template_mutation_response(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Format template mutation response using snake_case keys (default)."""
        return {
            "template_id": raw.get("template_id"),
            "status": raw.get("status"),
            "validation_errors": raw.get("validation_errors", []),
        }

    def format_health_response(self, checks: list[dict[str, Any]]) -> dict[str, Any]:
        """Format health check response."""
        passed = sum(1 for c in checks if c.get("status") == "pass")
        failed = len(checks) - passed
        return {
            "success": failed == 0,
            "checks": checks,
            "summary": {"total": len(checks), "passed": passed, "failed": failed},
        }

    def format_system_status_response(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Format system status dict for CLI display with explicit field extraction."""
        result: dict[str, Any] = {
            "status": raw.get("status"),
            "uptime_seconds": raw.get("uptime_seconds"),
            "version": raw.get("version"),
            "environment": raw.get("environment"),
            "active_connections": raw.get("active_connections"),
            "memory_usage_mb": raw.get("memory_usage_mb"),
            "cpu_usage_percent": raw.get("cpu_usage_percent"),
            "disk_usage_percent": raw.get("disk_usage_percent"),
            "last_health_check": raw.get("last_health_check"),
            "components": raw.get("components", {}),
        }
        return result

    def format_provider_detail_response(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Format provider detail dict for CLI display with explicit field extraction."""
        result: dict[str, Any] = {
            "name": raw.get("name"),
            "type": raw.get("type"),
            "enabled": raw.get("enabled"),
            "config": raw.get("config", {}),
        }
        if "template_defaults" in raw:
            result["template_defaults"] = raw["template_defaults"]
        return result

    def format_storage_test_response(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Format storage test result dict for CLI display."""
        success = raw.get("status") == "success" or raw.get("success") is True
        return {
            **raw,
            "success": success,
            "message": "Storage test completed successfully" if success else "Storage test failed",
        }

    def _apply_template_defaults(self, template_dict: dict, provider_name: str) -> dict:
        """Apply template defaults via the template defaults service if available."""
        if self._template_defaults_service is None:
            return template_dict
        return self._template_defaults_service.resolve_template_defaults(
            template_dict, provider_name
        )

    def format_return_requests_response(self, requests: list[Any]) -> dict[str, Any]:
        """Default permissive shape — human-readable, not wire-constrained."""

        def _d(x: Any) -> dict[str, Any]:
            if isinstance(x, dict):
                return x
            if hasattr(x, "to_dict"):
                return x.to_dict()
            if hasattr(x, "model_dump"):
                return x.model_dump()
            return {}

        out = []
        for r in requests:
            d = _d(r)
            out.append(
                {
                    "request_id": d.get("request_id"),
                    "status": d.get("status"),
                    "message": d.get("message"),
                    "grace_period": d.get("grace_period"),
                    "machines": [
                        {"machine_id": _d(m).get("machine_id"), "name": _d(m).get("name")}
                        for m in (d.get("machines") or d.get("machine_references") or [])
                    ],
                }
            )
        return {"return_requests": out}

    def format_request_status_response(self, requests: list[RequestDTO]) -> dict[str, Any]:
        """Format RequestDTOs passing domain status values through unchanged.

        Domain statuses: pending, in_progress, complete, failed, cancelled, timeout, partial.
        Protocol-specific strategies (e.g. HostFactory) override this method to apply
        their own status vocabulary mapping.
        """
        formatted = []
        for request in requests:
            if isinstance(request, dict):
                formatted.append(request)
            else:
                formatted.append(request.to_dict())
        return {
            "requests": formatted,
            "message": "Request status retrieved successfully",
            "count": len(requests),
        }

    def get_config_directory(self) -> str:
        """Get config directory with coalesce pattern."""
        return self._coalesce_directory(
            config_override=getattr(self._value_port.app_config.scheduler, "config_dir", None),
            env_var_name="CONFIG_DIR",
            default_factory=lambda: self._get_platform_config_dir(),
        )

    def get_working_directory(self) -> str:
        """Get working directory with coalesce pattern."""
        return self._coalesce_directory(
            config_override=getattr(self._value_port.app_config.scheduler, "work_dir", None),
            env_var_name="WORK_DIR",
            default_factory=lambda: self._get_platform_work_dir(),
        )

    def get_logs_directory(self) -> str:
        """Get logs directory with coalesce pattern."""
        return self._coalesce_directory(
            config_override=getattr(self._value_port.app_config.scheduler, "log_dir", None),
            env_var_name="LOG_DIR",
            default_factory=lambda: self._get_platform_logs_dir(),
        )

    def get_log_level(self) -> str:
        """Get log level with coalesce pattern."""
        # 1. Config override
        if level := getattr(self._value_port.app_config.scheduler, "log_level", None):
            return level
        # 2. Scheduler-specific env
        if level := self._get_scheduler_env_var("LOG_LEVEL"):
            return level
        # 3. Injected config — ORB_LOG_LEVEL resolved by _load_from_env
        if self._config_manager is not None:
            if level := self._config_manager.get_logging_config().get("level"):
                return level
        # 4. Hard default
        return "INFO"

    def _coalesce_directory(
        self, config_override: str | None, env_var_name: str, default_factory: "Callable[[], str]"
    ) -> str:
        """Coalesce directory from multiple sources."""
        # 1. Config override
        if config_override:
            return config_override

        # 2. Scheduler-specific env var
        if scheduler_var := self._get_scheduler_env_var(env_var_name):
            return scheduler_var

        # 3. Default factory
        return default_factory()

    def _get_scheduler_env_var(self, suffix: str) -> str | None:
        """Get scheduler-specific env var. Override in subclass if needed."""
        return None

    def _get_path_resolver(self) -> "PathResolutionPort":
        if self._path_resolver is None:
            from orb.infrastructure.adapters.path_resolution_adapter import PathResolutionAdapter

            self._path_resolver = PathResolutionAdapter()
        return self._path_resolver

    def _get_platform_config_dir(self) -> str:
        """Get platform default config directory."""
        return str(self._get_path_resolver().get_config_dir())

    def _get_platform_work_dir(self) -> str:
        """Get platform default work directory."""
        return str(self._get_path_resolver().get_work_dir())

    def _get_platform_logs_dir(self) -> str:
        """Get platform default logs directory."""
        return str(self._get_path_resolver().get_logs_dir())

    @abstractmethod
    def get_scripts_directory(self) -> Path | None:
        """Return the path to the scheduler's scripts directory, or None if not applicable."""
        pass

    def get_template_paths(self) -> list[str]:
        """Get template file paths driven by the set of active provider types.

        For each active provider type, resolve the per-scheduler filename (which
        may be provider-name-based for HostFactory, or type-based for the default
        scheduler) and then the generic ``<type>_templates.json`` counterpart.
        The shared ``templates.json`` is always appended last so that operator-managed
        generic files are consulted after provider-specific ones.  Any duplicate
        paths produced by the loop are removed while preserving order.
        """
        paths: list[str] = []

        try:
            provider_config = self._provider_port.get_provider_config()
            active_providers = provider_config.get_active_providers() if provider_config else []

            # Collect unique active provider types in declaration order.
            seen_types: list[str] = []
            for p in active_providers:
                pt = getattr(p, "type", None)
                if pt and pt not in seen_types:
                    seen_types.append(pt)

            if not seen_types:
                # No configured providers — fall back to the single-provider path
                # using whatever the registry / environment reports.
                provider_name = self._get_provider_name()
                provider_type = self._get_active_provider_type()
                per_scheduler = self.get_templates_filename(provider_name, provider_type)
                path = self._paths_port.resolve_file("template", per_scheduler)
                if path not in paths:
                    paths.append(path)
                type_path = self._paths_port.resolve_file(
                    "template", f"{provider_type}_templates.json"
                )
                if type_path not in paths:
                    paths.append(type_path)
            else:
                provider_name = self._get_provider_name()
                for provider_type in seen_types:
                    per_scheduler = self.get_templates_filename(provider_name, provider_type)
                    path = self._paths_port.resolve_file("template", per_scheduler)
                    if path not in paths:
                        paths.append(path)
                    type_path = self._paths_port.resolve_file(
                        "template", f"{provider_type}_templates.json"
                    )
                    if type_path not in paths:
                        paths.append(type_path)

        except Exception as e:
            from orb.infrastructure.logging.logger import get_logger

            logger = get_logger(__name__)
            logger.debug("Failed to get provider info for template path resolution: %s", e)

        # Always include the generic templates file last; it is a first-class option
        # independent of any provider type.
        generic_path = self._paths_port.resolve_file("template", "templates.json")
        if generic_path not in paths:
            paths.append(generic_path)

        return paths

    def template_file_type(self, path: str) -> Optional[str]:
        """Provider type the templates file at ``path`` belongs to, or None.

        An active provider instance claims the files named after its type or,
        for the scheduler's own naming, after its instance name.  A file
        claimed by exactly one provider type has that type; the shared
        ``templates.json`` and a file claimed by several types have none.
        """
        try:
            provider_config = self.config_manager.get_provider_config()
            instances = provider_config.get_active_providers() if provider_config else []
            base = Path(path).name
            types = {
                str(inst.type)
                for inst in instances
                if base
                in {
                    f"{inst.type}_templates.json",
                    self.get_templates_filename(inst.name, inst.type),
                }
            }
        except Exception as e:
            self.logger.debug("Could not resolve the provider type of %s: %s", path, e)
            return None
        return next(iter(types)) if len(types) == 1 else None

    def get_templates_filename(
        self, provider_name: str, provider_type: str, config: dict | None = None
    ) -> str:
        """Get templates filename with config override support."""
        if config:
            template_config = config.get("template", {})
            patterns = template_config.get("filename_patterns", {})

            if pattern := patterns.get(self._templates_filename_pattern_key()):
                return pattern.format(provider_name=provider_name, provider_type=provider_type)

            if config_filename := template_config.get("templates_filename"):
                return config_filename

        return self._templates_filename_fallback(provider_name, provider_type)

    def _templates_filename_pattern_key(self) -> str:
        """Pattern key to look up in config filename_patterns. Override per strategy."""
        return "provider_type"

    def _templates_filename_fallback(self, provider_name: str, provider_type: str) -> str:
        """Fallback filename when no config is present. Override per strategy."""
        return f"{provider_type}_templates.json"

    def format_template_for_display(self, template: TemplateDTO) -> dict[str, Any]:
        """Default implementation - clean to_dict without scheduler-specific formatting."""
        return template.to_dict()

    def format_template_for_provider(self, template: TemplateDTO) -> dict[str, Any]:
        """Default implementation - clean to_dict without scheduler-specific formatting."""
        return template.to_dict()

    @staticmethod
    def _unwrap_request_id(value: Any) -> str | None:
        """Unwrap a request_id that may be a plain value, a dict with 'value', or an object with .value."""
        if value is None:
            return None
        if isinstance(value, dict) and "value" in value:
            return str(value["value"])
        if not isinstance(value, (str, int, float, bool, dict)) and hasattr(value, "value"):
            return str(value.value)
        return str(value)

    def _delegate_load_to_strategy(
        self, scheduler_type: str, template_path: str, provider_override: Any = None
    ) -> "list[dict[str, Any]] | None":
        """Delegate template loading to the strategy that owns the given scheduler type.

        Uses the scheduler registry to resolve the correct strategy class, then
        constructs a minimal instance with the same injected dependencies so that
        template defaults are applied consistently.

        Returns None when the scheduler type is not registered or construction fails,
        allowing the caller to fall back to best-effort loading.
        """
        from orb.infrastructure.scheduler.registry import get_scheduler_registry
        from orb.infrastructure.template.configuration_manager import (
            TemplateConfigurationError,
        )

        registry = get_scheduler_registry()
        if not registry.is_registered(scheduler_type):
            mismatch_action = "warn"
            if self._config_value_port is not None:
                try:
                    mismatch_action = getattr(
                        self._value_port.app_config.scheduler,
                        "on_scheduler_mismatch",
                        "warn",
                    )
                except Exception as e:
                    # Config unavailable — default to warn so mismatch doesn't hard-fail
                    self.logger.debug("Could not read on_scheduler_mismatch config: %s", e)

            if mismatch_action == "fail":
                raise TemplateConfigurationError(
                    f"Scheduler type '{scheduler_type}' not registered and on_scheduler_mismatch=fail"
                )
            elif mismatch_action == "warn":
                self.logger.warning(
                    "Scheduler type '%s' not registered, cannot delegate template loading",
                    scheduler_type,
                )
            # "ignore" — suppress the warning entirely
            return None

        try:
            strategy_class = registry.get_strategy_class(scheduler_type)
            delegate = strategy_class(
                template_defaults_service=self._template_defaults_service,
                config_port=self._config_manager,
                config_value_port=self._config_value_port,
                provider_config_port=self._provider_config_port,
                config_paths_port=self._config_paths_port,
                logger=self._logger,
                provider_registry_service=self._provider_registry_service,
                path_resolver=self._path_resolver,
            )
            return delegate.load_templates_from_path(template_path, provider_override)
        except TemplateConfigurationError:
            raise
        except Exception as e:
            self.logger.warning(
                "Failed to delegate template loading to '%s' strategy: %s", scheduler_type, e
            )
            return None

    @staticmethod
    def _coerce_to_dict(request_data: Any) -> dict[str, Any]:
        """Coerce request_data to a plain dict regardless of its type."""
        if hasattr(request_data, "model_dump"):
            return request_data.model_dump()
        if hasattr(request_data, "to_dict"):
            return request_data.to_dict()
        if isinstance(request_data, dict):
            return request_data
        try:
            return dict(request_data)
        except Exception:
            return {}
