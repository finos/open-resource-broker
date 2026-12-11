"""
Open Resource Broker SDK main client implementation.

Provides a clean, async-first API that leverages the existing
application service and CQRS infrastructure with automatic
handler discovery for zero code duplication.
"""

import asyncio
import copy
import json
import time
from contextlib import suppress
from typing import Any, Callable, Dict, Optional

from orb.bootstrap import Application
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.infrastructure.di.container import create_container
from orb.interface.format_selection import FormatSelector

from .config import SDKConfig
from .discovery import MethodInfo, SDKMethodDiscovery
from .exceptions import (
    ConfigurationError,
    NotFoundError,
    ProviderError,
    RequestTimeoutError,
    SDKError,
)
from .middleware import SDKMiddleware, build_middleware_chain

# Terminal request statuses eligible for bulk cleanup when the caller does not
# specify an explicit status filter. Non-terminal rows are rejected downstream.
_TERMINAL_REQUEST_STATUSES: tuple[str, ...] = (
    "complete",
    "failed",
    "cancelled",
    "partial",
    "timeout",
)


def _iso(value: Any) -> Optional[str]:
    """ISO-8601 string for a datetime; strings and None pass through."""
    return value.isoformat() if hasattr(value, "isoformat") else value


class ORBClient:
    """
    Main SDK interface for Open Resource Broker operations.

    Provides automatic method discovery from existing CQRS handlers,
    ensuring zero code duplication while maintaining clean architecture
    principles and full integration with the existing system.

    Usage:
        async with ORBClient(provider_type="aws") as sdk:
            templates = await sdk.list_templates(active_only=True)
            request = await sdk.create_request(template_id="basic", count=5)
            status = await sdk.get_request_status(request_id=request.id)

    Deprecation notice
    ------------------
    The ``region`` and ``profile`` constructor kwargs were removed in v1.7 and
    are now available as backward-compatibility shims forwarding to
    ``provider_config``.  They will be removed in v2.0.  Pass
    ``provider_config={"region": ..., "profile": ...}`` instead.
    """

    # Class-level defaults keep instances built without __init__ usable.
    _template_cache: Optional[dict[str, tuple[float, dict]]] = None
    _template_cache_gen: int = 0

    def __init__(
        self,
        provider: Optional[str] = None,
        config: "Optional[dict[str, Any] | SDKConfig]" = None,
        config_path: Optional[str] = None,
        app_config: Optional[dict[str, Any]] = None,
        scheduler: Optional[str] = None,
        provider_type: Optional[str] = None,
        provider_name: Optional[str] = None,
        provider_config: Optional[dict[str, Any]] = None,
        dry_run: Optional[bool] = None,
        template_cache_ttl_seconds: Optional[float] = None,
        region: Optional[str] = None,  # DEPRECATED — use provider_config
        profile: Optional[str] = None,  # DEPRECATED — use provider_config
        **kwargs,
    ) -> None:
        """
        Initialise the Open Resource Broker SDK.

        Args:
            provider: **Deprecated and ignored.** The provider comes from the template;
                      use ``provider_type`` / ``provider_name`` to narrow selection.
            config: SDK configuration dictionary (timeout, log_level, etc.)
            config_path: Path to configuration file
            app_config: Application config dict — replaces config.json on disk.
                        Pass the same structure as config.json to run without filesystem.
            scheduler: Scheduler strategy override (e.g. ``"default"`` or ``"hostfactory"``).
            provider_type: Provider type filter. Narrows which provider is selected when
                           multiple providers are registered (e.g. ``"k8s"``). Passed
                           through to Input DTOs on each operation.
            provider_name: Provider instance name. Selects a specific named provider
                           instance (e.g. ``"my-k8s-cluster"``). Passed through to
                           Input DTOs on each operation.
            provider_config: Provider-specific key/value pairs (e.g. ``{"region": "us-east-1"}``).
            dry_run: Run in dry-run mode — provider operations are mocked so nothing is
                     provisioned. Mirrors the CLI ``--dry-run`` flag.
            template_cache_ttl_seconds: Seconds this client reuses ``list_templates``
                     results. ``0`` (the default) disables the cache. Templates changed
                     outside this client are not seen until the lifetime ends or
                     ``clear_cache()`` is called.
            region: **Deprecated.** Use ``provider_config={"region": ...}`` instead.
            profile: **Deprecated.** Use ``provider_config={"profile": ...}`` instead.
            **kwargs: Additional configuration options
        """
        # Backward-compat shim: merge deprecated region/profile into provider_config.
        if region is not None or profile is not None:
            import warnings

            warnings.warn(
                "ORBClient(region=..., profile=...) is deprecated and will be removed "
                "in the next major release; pass "
                "provider_config={'region': ..., 'profile': ...} instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            merged = dict(provider_config or {})
            if region is not None:
                merged.setdefault("region", region)
            if profile is not None:
                merged.setdefault("profile", profile)
            provider_config = merged

        # Configuration setup
        if isinstance(config, SDKConfig):
            # Caller passed a pre-built SDKConfig instance — use it directly.
            self._config = config
        elif config:
            self._config = SDKConfig.from_dict(config)
        elif config_path:
            self._config = SDKConfig.from_file(config_path)
        else:
            self._config = SDKConfig.from_env()

        # Override with explicit parameters
        if provider is not None:
            from .config import warn_provider_deprecated

            warn_provider_deprecated(stacklevel=3)
            self._config.provider = provider
        if scheduler is not None:
            self._config.scheduler = scheduler
        if config_path:
            self._config.config_path = config_path
        if provider_type is not None:
            self._config.provider_type = provider_type
        if provider_name is not None:
            self._config.provider_name = provider_name
        if provider_config is not None:
            self._config.provider_config = {**self._config.provider_config, **provider_config}
        if dry_run is not None:
            self._config.dry_run = dry_run
        if template_cache_ttl_seconds is not None:
            self._config.template_cache_ttl_seconds = template_cache_ttl_seconds

        # Add any additional kwargs to custom config
        if kwargs:
            self._config.custom_config.update(kwargs)

        # Validate configuration
        self._config.validate()

        # Application-level config dict (replaces config.json)
        self._app_config = app_config

        # Internal components (lazy initialization)
        self._app: Optional[Application] = None
        self._container = None
        self._query_bus = None
        self._command_bus = None
        self._discovery: Optional[SDKMethodDiscovery] = None
        self._methods: dict[str, Callable] = {}
        self._middlewares: list[SDKMiddleware] = []
        self._initialized = False
        self._template_cache = {}

    async def initialize(self) -> bool:
        """
        Initialize the SDK with the configured provider and settings.

        Returns:
            bool: True if initialization successful

        Raises:
            ConfigurationError: If configuration is invalid
            ProviderError: If provider initialization fails
            SDKError: If SDK initialization fails
        """
        if self._initialized:
            return True

        try:
            # skip_validation=True bypasses StartupValidator (sys.exit) in Application.__init__.
            # We still validate config_path existence here so callers get a clean
            # ConfigurationError instead of a cryptic downstream failure.
            import os

            if self._config.config_path and not os.path.exists(self._config.config_path):
                raise ConfigurationError(
                    f"Configuration file not found: {self._config.config_path}"
                )

            # Build the caller's configuration first and seed it into the isolated
            # container as it is created, so nothing resolves a default-discovery
            # manager before it (the scheduler override included: the scheduler
            # strategy is read when the container's services first use it).
            cm = ConfigurationManager(
                config_file=self._config.config_path, config_dict=self._app_config
            )
            if self._config.scheduler:
                cm.override_scheduler_strategy(self._config.scheduler)

            # Create an isolated container so multiple ORBClient instances in the
            # same process don't share state via the module-level singleton.
            self._container = create_container(config_manager=cm)

            # skip_validation=True bypasses StartupValidator (sys.exit) in Application.__init__
            self._app = Application(
                config_path=self._config.config_path,
                config_dict=self._app_config,
                skip_validation=True,
                container=self._container,
                config_manager=cm,
            )

            if not await self._app.initialize(dry_run=self._config.dry_run):
                raise ProviderError(
                    f"Failed to initialize {self._config.provider_type or 'configured'} provider",
                    provider=self._config.provider_type,
                )

            # Get CQRS buses directly from the initialized application
            self._query_bus = self._app.get_query_bus()
            self._command_bus = self._app.get_command_bus()

            if not self._query_bus or not self._command_bus:
                raise ConfigurationError("CQRS buses not available")

            # Resolve scheduler formatting from DI container (graceful fallback if not registered)
            from orb.application.ports.scheduler_port import SchedulerPort

            scheduler_port = self._container.get_optional(SchedulerPort)

            # Initialize method discovery with scheduler formatting
            self._discovery = SDKMethodDiscovery(scheduler_port=scheduler_port)

            # Auto-discover all handler methods using CQRS buses
            self._methods = await self._discovery.discover_cqrs_methods(
                self._query_bus, self._command_bus
            )

            self._wrap_cache_invalidating_methods()

            # Dynamically add methods to SDK instance.
            # Skip names that have explicit orchestrator-backed implementations
            # defined directly on this class — those take precedence.
            for method_name, method_func in self._methods.items():
                if method_name not in self._EXPLICIT_METHODS:
                    setattr(self, method_name, method_func)

            # Apply middleware if any were added before initialization
            if self._middlewares:
                self._apply_middleware_to_methods()

            self._initialized = True
            return True

        except SystemExit as e:
            # Defensive catch: if any downstream code calls sys.exit, convert it so
            # the SDK never kills the caller's process.
            raise ConfigurationError(f"Configuration validation failed (exit code {e.code})") from e
        except Exception as e:
            if isinstance(e, (SDKError, ConfigurationError, ProviderError)):
                raise
            raise SDKError(f"SDK initialization failed: {e!s}")

    async def cleanup(self) -> None:
        """Clean up resources and connections."""

        # Deliver in-flight domain events before the container and telemetry go away.
        with suppress(Exception):
            from orb.domain.base.ports import EventPublisherPort

            if self._container is not None:
                drain = getattr(self._container.get_optional(EventPublisherPort), "drain", None)
                if drain is not None:
                    await drain()

        with suppress(Exception):
            if self._app and hasattr(self._app, "cleanup"):
                await self._app.cleanup()

        # Flush OTel providers; idempotent, and a no-op when telemetry is not configured.
        try:
            from orb.bootstrap.telemetry import shutdown_telemetry

            shutdown_telemetry()
        except Exception:  # Never let telemetry flush abort SDK cleanup.
            from orb.infrastructure.logging.logger import get_logger

            get_logger(__name__).debug("Telemetry flush failed on SDK cleanup", exc_info=True)

        self._initialized = False
        self._methods.clear()
        self.clear_cache()

        if self._container:
            self._container.clear()
            self._container = None

        # Remove dynamically added methods (skip explicit orchestrator-backed methods)
        if self._discovery:
            for method_name in self._discovery.list_available_methods():
                if method_name not in self._EXPLICIT_METHODS and hasattr(self, method_name):
                    delattr(self, method_name)

    # Context manager support
    async def __aenter__(self) -> "ORBClient":
        """Async context manager entry."""
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit with cleanup."""
        await self.cleanup()

    # SDK introspection methods
    def list_available_methods(self) -> list[str]:
        """
        List all available SDK methods discovered from handlers.

        Returns:
            List of method names available on this SDK instance
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        return sorted(self._EXPLICIT_METHODS | set(self._methods.keys()))

    def get_method_info(self, method_name: str) -> Optional[MethodInfo]:
        """
        Get information about a specific SDK method.

        Args:
            method_name: Name of the method to get info for

        Returns:
            MethodInfo object with method details, or None if not found
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        if not self._discovery:
            return None

        return self._discovery.get_method_info(method_name)

    def get_method_parameters(self, method_name: str) -> Optional[Dict[str, str]]:
        """
        Get supported parameters for a specific SDK method, including CLI-style aliases.

        Args:
            method_name: Name of the method to get parameters for

        Returns:
            Dict mapping parameter names (including CLI aliases) to CQRS parameter names,
            or None if method not found
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        method_info = self.get_method_info(method_name)
        if not method_info:
            return None

        from .parameter_mapping import ParameterMapper

        return ParameterMapper.get_supported_parameters(method_info.original_class)

    def get_methods_by_type(self, handler_type: str) -> list[str]:
        """
        Get methods filtered by handler type.

        Args:
            handler_type: 'command' or 'query'

        Returns:
            List of method names for the specified handler type
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        if not self._discovery:
            return []

        methods = []
        for method_name in self._discovery.list_available_methods():
            method_info = self._discovery.get_method_info(method_name)
            if method_info and method_info.handler_type == handler_type:
                methods.append(method_name)

        return methods

    # Configuration and status methods
    @property
    def provider(self) -> Optional[str]:
        """Get the provider setting.

        Returns the deprecated ``provider`` value when the caller set one
        (emitting a ``DeprecationWarning``), otherwise ``provider_type``.
        """
        if self._config.provider is not None:
            import warnings

            warnings.warn(
                "ORBClient.provider returns the deprecated 'provider' setting, which "
                "is ignored; read config.provider_type instead. It will be removed "
                "in the next minor release.",
                DeprecationWarning,
                stacklevel=2,
            )
        return self._reported_provider()

    def _reported_provider(self) -> Optional[str]:
        """Provider value for display: the caller's legacy setting, else provider_type."""
        if self._config.provider is not None:
            return self._config.provider
        return self._config.provider_type

    @property
    def initialized(self) -> bool:
        """Check if SDK is initialized."""
        return self._initialized

    @property
    def config(self) -> SDKConfig:
        """Get the SDK configuration."""
        return self._config

    def get_stats(self) -> dict[str, Any]:
        """
        Get SDK statistics and information.

        Returns:
            Dictionary with SDK statistics
        """
        if not self._initialized:
            return {
                "initialized": False,
                "provider": self._reported_provider(),
                "provider_type": self._config.provider_type,
                "methods_discovered": 0,
            }

        command_methods = self.get_methods_by_type("command")
        query_methods = self.get_methods_by_type("query")

        return {
            "initialized": True,
            "provider": self._reported_provider(),
            "provider_type": self._config.provider_type,
            "methods_discovered": len(self._methods),
            "command_methods": len(command_methods),
            "query_methods": len(query_methods),
            "available_methods": list(self._methods.keys()),
        }

    async def batch(self, operations: list) -> list[Any]:
        """
        Execute multiple SDK operations concurrently and return results in order.

        Uses asyncio.gather under the hood. If any operation raises, the exception
        is captured and included in the results list rather than re-raised.

        Args:
            operations: List of awaitables returned by SDK methods

        Returns:
            List of results in the same order as the input operations.
            Failed operations have their exception instance at that index.

        Raises:
            SDKError: If the SDK is not initialized
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        if not operations:
            return []

        return list(await asyncio.gather(*operations, return_exceptions=True))

    def add_middleware(self, middleware: SDKMiddleware) -> None:
        """
        Add middleware to the SDK method execution pipeline.

        Middleware is applied in order — first added is outermost (called first).
        Can be called before or after initialization.

        Args:
            middleware: SDKMiddleware instance to add
        """
        self._middlewares.append(middleware)

        # Re-wrap already-discovered methods if initialized
        if self._initialized:
            self._apply_middleware_to_methods()

    # Discovered commands that change what list_templates returns: they alter
    # configuration, provider registration, provider operations or provider health.
    # Query handlers never mutate, and the template commands are explicit methods
    # that clear the cache themselves.
    _CACHE_INVALIDATING_METHODS: frozenset[str] = frozenset(
        {
            "set_configuration",
            "reload_provider_config",
            "register_provider_strategy",
            "execute_provider_operation",
            "update_provider_health",
        }
    )

    def _wrap_cache_invalidating_methods(self) -> None:
        """Make discovered configuration and provider commands clear the template cache."""

        def invalidating(method: Callable) -> Callable:
            async def call(**kwargs: Any) -> Any:
                try:
                    return await method(**kwargs)
                finally:
                    self.clear_cache()

            return call

        for name in self._CACHE_INVALIDATING_METHODS & self._methods.keys():
            self._methods[name] = invalidating(self._methods[name])

    def _apply_middleware_to_methods(self) -> None:
        """Re-wrap all discovered methods with the current middleware chain."""
        for method_name, raw_method in self._methods.items():
            wrapped = build_middleware_chain(self._middlewares, method_name, raw_method)
            setattr(self, method_name, wrapped)

    # Names of methods that have explicit orchestrator-backed implementations below.
    # The setattr loop in initialize() skips these so discovery does not overwrite them.
    _EXPLICIT_METHODS: frozenset[str] = frozenset(
        {
            "request_machines",
            "get_request_status",
            "list_requests",
            "list_return_requests",
            "return_machines",
            "cancel_request",
            "list_machines",
            "get_machine",
            "list_templates",
            "get_template",
            "create_template",
            "update_template",
            "delete_template",
            "validate_template",
            "refresh_templates",
            "get_request_summary",
            "get_provisioning_stats",
            "get_request_correlation",
            "get_active_machine_count",
            "get_request_metrics",
            "get_machine_health",
        }
    )

    # --- Orchestrator-backed explicit methods ---
    # Each method resolves its orchestrator from the operation catalog and calls
    # it directly, bypassing the CQRS bus discovery layer for these core
    # operations. The rendered body comes from the shared ResponseFormattingService
    # (the same seam CLI/REST/MCP use), so the SDK's response shape stays in lockstep
    # with the other interfaces. The SDK returns the bare response body — the
    # rendered InterfaceResponse data — and drops the interface exit code.

    async def _dispatch_catalog(self, key: str, dto: Any, format: Optional[str] = None) -> dict:
        """Run a catalog operation and return the SDK response body.

        Resolves the operation's orchestrator and the ResponseFormattingService
        from the container, executes the orchestrator with the caller-bound input
        DTO, renders the output through the catalog's SDK renderer, and returns the
        rendered body (``InterfaceResponse.data``) without the interface exit code.
        """
        from orb.interface.catalog import OPERATION_CATALOG, Interface

        assert self._container is not None  # noqa: S101  # type-narrowing; callers always check self._initialized before invoking this helper
        entry = OPERATION_CATALOG[key]
        orchestrator = self._container.get(entry.orchestrator)
        formatter = self._container.get(FormatSelector).select(format)
        result = await orchestrator.execute(dto)
        return entry.renderer_for(Interface.SDK)(formatter, result).data

    async def request_machines(
        self,
        template_id: str,
        count: int,
        *,
        overrides: "dict[str, Any] | None" = None,
        **kwargs,
    ) -> dict:
        """Request machines via AcquireMachinesOrchestrator.

        Equivalent to: orb machines request <template_id> <count>

        Args:
            template_id: Template to provision from.
            count: Number of machines to request.
            overrides: Per-request adjustments to the template, applied for this
                request only; the stored template is not modified. Allowed keys:
                ``subnet_ids``, ``security_group_ids``, ``machine_types``,
                ``machine_types_ondemand``, ``machine_types_priority``,
                ``price_type``, ``max_price``, ``network_zones``,
                ``public_ip_assignment`` and ``tags`` (merged over the template
                tags). ``subnet_ids``, ``security_group_ids`` and
                ``machine_types`` may not be empty, ``price_type`` must be a
                known price type, and tags must be strings outside the
                reserved ``orb:`` and ``aws:`` prefixes. ``network_zones`` only
                takes effect on providers that place machines by zone (GCP).
                Identity, credential and bootstrap fields (for example
                ``machine_role``, ``machine_ssh_key``, ``machine_bootstrap``)
                cannot be overridden, and unknown keys are rejected.
            **kwargs: ``wait``, ``timeout_seconds``, ``additional_data``.
        """
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import AcquireMachinesInput

        return await self._dispatch_catalog(
            "request_machines",
            AcquireMachinesInput(
                template_id=template_id,
                requested_count=count,
                wait=kwargs.get("wait", False),
                timeout_seconds=kwargs.get("timeout_seconds", 300),
                additional_data=kwargs.get("additional_data", {}),
                template_overrides=dict(overrides or {}),
            ),
            format=kwargs.get("format"),
        )

    async def get_request_status(
        self,
        request_ids: "list | None" = None,
        *,
        request_id: "str | None" = None,
        **kwargs,
    ) -> dict:
        """Get status for one or more requests via GetRequestStatusOrchestrator.

        Accepts either ``request_ids`` (list) or ``request_id`` (str, singular alias
        for single-ID callers).  Both are merged into a single list before dispatch.
        """
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        # Resolve the list of IDs from either parameter name.
        ids: list = list(request_ids) if request_ids is not None else []
        if request_id is not None:
            if request_id not in ids:
                ids.append(request_id)

        from orb.application.services.orchestration.dtos import GetRequestStatusInput

        return await self._dispatch_catalog(
            "get_request_status",
            GetRequestStatusInput(
                request_ids=ids,
                all_requests=kwargs.get("all_requests", False),
                verbose=kwargs.get("verbose", False),
                wait=kwargs.get("wait", False),
                timeout_seconds=kwargs.get("timeout_seconds", 300),
            ),
            format=kwargs.get("format"),
        )

    async def list_requests(self, **kwargs) -> dict:
        """List requests via ListRequestsOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ListRequestsInput

        return await self._dispatch_catalog(
            "list_requests",
            ListRequestsInput(
                status=kwargs.get("status"),
                limit=kwargs.get("limit", 50),
                offset=kwargs.get("offset", 0),
                cursor=kwargs.get("cursor"),
                sync=kwargs.get("sync", False),
                provider_name=kwargs.get("provider_name") or self._config.provider_name,
                provider_type=kwargs.get("provider_type") or self._config.provider_type,
                filter_expressions=kwargs.get("filter_expressions") or [],
                # A datetime or an ISO-8601 string; a naive datetime is read as UTC.
                start_time=_iso(kwargs.get("start_time")),
                end_time=_iso(kwargs.get("end_time")),
            ),
            format=kwargs.get("format"),
        )

    async def return_machines(self, machine_ids: list, **kwargs) -> dict:
        """Return machines via ReturnMachinesOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ReturnMachinesInput

        return await self._dispatch_catalog(
            "return_machines",
            ReturnMachinesInput(
                machine_ids=list(machine_ids),
                all_machines=kwargs.get("all_machines", False),
                force=kwargs.get("force", False),
                wait=kwargs.get("wait", False),
                timeout_seconds=kwargs.get("timeout_seconds", 300),
                provider_name=kwargs.get("provider_name") or self._config.provider_name,
                provider_type=kwargs.get("provider_type") or self._config.provider_type,
            ),
            format=kwargs.get("format"),
        )

    async def cancel_request(self, request_id: str, **kwargs) -> dict:
        """Cancel a request via CancelRequestOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import CancelRequestInput

        return await self._dispatch_catalog(
            "cancel_request",
            CancelRequestInput(
                request_id=request_id,
                reason=kwargs.get("reason", "Cancelled via API"),
            ),
            format=kwargs.get("format"),
        )

    async def list_machines(self, **kwargs) -> dict:
        """List machines via ListMachinesOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ListMachinesInput

        return await self._dispatch_catalog(
            "list_machines",
            ListMachinesInput(
                status=kwargs.get("status"),
                provider_name=kwargs.get("provider_name") or self._config.provider_name,
                provider_type=kwargs.get("provider_type") or self._config.provider_type,
                request_id=kwargs.get("request_id"),
                limit=kwargs.get("limit", 100),
                offset=kwargs.get("offset", 0),
                cursor=kwargs.get("cursor"),
                timestamp_format=kwargs.get("timestamp_format"),
                filter_expressions=kwargs.get("filter_expressions") or [],
            ),
            format=kwargs.get("format"),
        )

    async def get_machine(self, machine_id: str, **kwargs) -> dict:
        """Get a single machine via GetMachineOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import GetMachineInput
        from orb.application.services.orchestration.get_machine import GetMachineOrchestrator

        orchestrator = self._container.get(GetMachineOrchestrator)
        result = await orchestrator.execute(GetMachineInput(machine_id=machine_id))
        if result.machine is None:
            raise NotFoundError("Machine", machine_id)

        from orb.interface.catalog import OPERATION_CATALOG, Interface

        formatter = self._container.get(FormatSelector).select(kwargs.get("format"))
        entry = OPERATION_CATALOG["get_machine"]
        return entry.renderer_for(Interface.SDK)(formatter, result).data

    async def list_templates(self, **kwargs) -> dict:
        """List templates via ListTemplatesOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ListTemplatesInput

        ttl = self._config.template_cache_ttl_seconds
        active_only = kwargs.get("active_only", True)
        provider_name = kwargs.get("provider_name") or self._config.provider_name
        provider_type = kwargs.get("provider_type") or self._config.provider_type
        provider_api = kwargs.get("provider_api")
        limit = kwargs.get("limit", 50)
        offset = kwargs.get("offset", 0)
        filter_expressions = kwargs.get("filter_expressions") or []
        fmt = kwargs.get("format")

        key = ""
        generation = self._template_cache_gen
        if ttl > 0:
            key = json.dumps(
                [
                    active_only,
                    provider_name,
                    provider_type,
                    provider_api,
                    limit,
                    offset,
                    filter_expressions,
                    fmt,
                ],
                sort_keys=True,
                default=str,
            )
            hit = (self._template_cache or {}).get(key)
            if hit is not None and time.monotonic() < hit[0]:
                return copy.deepcopy(hit[1])

        result = await self._dispatch_catalog(
            "list_templates",
            ListTemplatesInput(
                active_only=active_only,
                provider_name=provider_name,
                provider_type=provider_type,
                provider_api=provider_api,
                limit=limit,
                offset=offset,
                filter_expressions=filter_expressions,
            ),
            format=fmt,
        )

        # A mutation or clear_cache() that finished while the load ran bumps the
        # generation; the result may predate it, so it is returned but not stored.
        if ttl > 0 and self._template_cache_gen == generation:
            if self._template_cache is None:
                self._template_cache = {}
            self._template_cache[key] = (time.monotonic() + ttl, copy.deepcopy(result))
        return result

    def clear_cache(self) -> None:
        """Drop cached ``list_templates`` results so the next call reloads them."""
        if self._template_cache:
            self._template_cache.clear()
        self._template_cache_gen += 1

    async def get_template(self, template_id: str, **kwargs) -> dict:
        """Get a single template via GetTemplateOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import GetTemplateInput
        from orb.application.services.orchestration.get_template import GetTemplateOrchestrator

        orchestrator = self._container.get(GetTemplateOrchestrator)
        result = await orchestrator.execute(GetTemplateInput(template_id=template_id))
        if result.template is None:
            raise NotFoundError("Template", template_id)

        from orb.interface.catalog import OPERATION_CATALOG, Interface

        formatter = self._container.get(FormatSelector).select(kwargs.get("format"))
        entry = OPERATION_CATALOG["get_template"]
        return entry.renderer_for(Interface.SDK)(formatter, result).data

    async def create_template(
        self, template_id: str, provider_api: str, image_id: str, **kwargs
    ) -> dict:
        """Create a template via CreateTemplateOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import CreateTemplateInput

        # Named kwargs extracted explicitly; everything else goes into configuration
        _explicit = {
            "format",
            "name",
            "description",
            "machine_type",
            "instance_type",
            "tags",
            "configuration",
        }
        extra = {k: v for k, v in kwargs.items() if k not in _explicit}
        configuration = {**extra, **kwargs.get("configuration", {})}

        try:
            return await self._dispatch_catalog(
                "create_template",
                CreateTemplateInput(
                    template_id=template_id,
                    provider_api=provider_api,
                    image_id=image_id,
                    name=kwargs.get("name"),
                    description=kwargs.get("description"),
                    machine_type=kwargs.get("machine_type"),
                    instance_type=kwargs.get("instance_type"),
                    tags=kwargs.get("tags", {}),
                    configuration=configuration,
                ),
                format=kwargs.get("format"),
            )
        finally:
            self.clear_cache()

    async def update_template(self, template_id: str, **kwargs) -> dict:
        """Update a template via UpdateTemplateOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import UpdateTemplateInput

        # Named kwargs extracted explicitly; everything else goes into configuration
        _explicit = {
            "format",
            "name",
            "description",
            "machine_type",
            "instance_type",
            "image_id",
            "configuration",
        }
        extra = {k: v for k, v in kwargs.items() if k not in _explicit}
        configuration = {**extra, **kwargs.get("configuration", {})}

        try:
            return await self._dispatch_catalog(
                "update_template",
                UpdateTemplateInput(
                    template_id=template_id,
                    name=kwargs.get("name"),
                    description=kwargs.get("description"),
                    machine_type=kwargs.get("machine_type"),
                    instance_type=kwargs.get("instance_type"),
                    image_id=kwargs.get("image_id"),
                    configuration=configuration,
                ),
                format=kwargs.get("format"),
            )
        finally:
            self.clear_cache()

    async def delete_template(self, template_id: str, **kwargs) -> dict:
        """Delete a template via DeleteTemplateOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import DeleteTemplateInput
        from orb.domain.base.exceptions import EntityNotFoundError

        try:
            return await self._dispatch_catalog(
                "delete_template",
                DeleteTemplateInput(template_id=template_id),
                format=kwargs.get("format"),
            )
        except EntityNotFoundError:
            raise NotFoundError("Template", template_id)
        finally:
            self.clear_cache()

    async def validate_template(self, **kwargs) -> dict:
        """Validate a template via ValidateTemplateOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ValidateTemplateInput

        return await self._dispatch_catalog(
            "validate_template",
            ValidateTemplateInput(
                template_id=kwargs.get("template_id"),
                config=kwargs.get("config"),
            ),
            format=kwargs.get("format"),
        )

    async def refresh_templates(self, **kwargs) -> dict:
        """Refresh templates via RefreshTemplatesOrchestrator with unified formatting."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import RefreshTemplatesInput

        try:
            return await self._dispatch_catalog(
                "refresh_templates",
                RefreshTemplatesInput(provider_name=kwargs.get("provider_name")),
                format=kwargs.get("format"),
            )
        finally:
            self.clear_cache()

    async def show_template(self, template_id: str) -> Any:
        """Show template details (CLI-style convenience method).

        Equivalent to: orb templates show <template_id>
        Maps to: get_template()
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        return await self.get_template(template_id=template_id)

    async def get_template_or_none(self, *, template_id: str, **kwargs: Any) -> Any:
        """Return template details, or None if the template does not exist."""
        try:
            return await self.get_template(template_id=template_id, **kwargs)
        except NotFoundError:
            return None

    async def health_check(self) -> Any:
        """Check provider health (CLI-style convenience method).

        Equivalent to: orb providers health
        Maps to: get_provider_health()
        """
        if not self._initialized:
            raise SDKError(
                "SDK not initialized. Call initialize() or use as async context manager."
            )

        return await self.get_provider_health()

    # --- CQRS method stubs (overridden at runtime by SDKMethodDiscovery) ---
    # These stubs exist solely for IDE autocompletion and static type checking.
    # At runtime each is replaced by setattr() in initialize() with the real
    # async callable wired to the CQRS bus.

    async def get_configuration(self, **kwargs: Any) -> Any:
        pass

    # Request operations
    async def get_request(self, *, request_id: str, **kwargs: Any) -> Any:
        pass

    async def list_return_requests(self, **kwargs: Any) -> Any:
        """List return requests via ListReturnRequestsOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")
        assert self._container is not None  # noqa: S101  # type-narrowing; self._initialized guard above already raises SDKError

        from orb.application.services.orchestration.dtos import ListReturnRequestsInput

        return await self._dispatch_catalog(
            "list_return_requests",
            ListReturnRequestsInput(
                status=kwargs.get("status"),
                limit=kwargs.get("limit", 50),
                offset=kwargs.get("offset", 0),
                cursor=kwargs.get("cursor"),
                provider_name=kwargs.get("provider_name") or self._config.provider_name,
                provider_type=kwargs.get("provider_type") or self._config.provider_type,
                filter_expressions=kwargs.get("filter_expressions") or [],
            ),
            format=kwargs.get("format"),
        )

    async def list_active_requests(self, **kwargs: Any) -> Any:
        pass

    async def get_provisioning_stats(self, **kwargs: Any) -> Any:
        """Duration statistics for completed requests via GetProvisioningStatsOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.services.orchestration.dtos import GetProvisioningStatsInput

        return await self._dispatch_catalog(
            "get_provisioning_stats",
            GetProvisioningStatsInput(
                window=kwargs.get("window") or "24h",
                provider_name=kwargs.get("provider_name"),
                template_id=kwargs.get("template_id"),
            ),
            format=kwargs.get("format"),
        )

    async def get_request_correlation(self, *, request_id: str, **kwargs: Any) -> Any:
        """A request with its logs, traces and metrics via GetRequestCorrelationOrchestrator."""
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.services.orchestration.dtos import GetRequestCorrelationInput

        return await self._dispatch_catalog(
            "get_request_correlation",
            GetRequestCorrelationInput(request_id=request_id),
            format=kwargs.get("format"),
        )

    async def get_request_summary(self, *, request_id: str, **kwargs: Any) -> dict[str, Any]:
        """Get a per-request machine breakdown via GetRequestSummaryQuery.

        Dispatches straight to the query bus (no orchestrator) and returns the
        ``RequestSummaryDTO`` serialised to a plain dict.
        """
        if not self._initialized or self._query_bus is None:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.dto.queries import GetRequestSummaryQuery
        from orb.domain.base.exceptions import EntityNotFoundError

        try:
            result = await self._query_bus.execute(GetRequestSummaryQuery(request_id=request_id))
        except EntityNotFoundError:
            raise NotFoundError("Request", request_id)
        return result.to_dict()

    async def create_request(self, *, template_id: str, count: int = 1, **kwargs: Any) -> Any:
        pass

    async def create_return_request(self, *, machine_ids: list[str], **kwargs: Any) -> Any:
        pass

    async def update_request_status(self, *, request_id: str, **kwargs: Any) -> Any:
        pass

    async def complete_request(self, *, request_id: str, **kwargs: Any) -> Any:
        pass

    async def sync_request(self, *, request_id: str, **kwargs: Any) -> Any:
        pass

    async def populate_machine_ids(self, *, request_id: str, **kwargs: Any) -> Any:
        pass

    # Machine operations
    async def get_active_machine_count(self, **kwargs: Any) -> int:
        """Get the count of active machines via GetActiveMachineCountQuery.

        Dispatches straight to the query bus (no orchestrator) and returns the
        handler's integer result.
        """
        if not self._initialized or self._query_bus is None:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.dto.queries import GetActiveMachineCountQuery

        return await self._query_bus.execute(GetActiveMachineCountQuery())

    async def get_request_metrics(self, **kwargs: Any) -> dict[str, Any]:
        """Get time-windowed request metrics via GetRequestMetricsQuery.

        Dispatches straight to the query bus (no orchestrator) and returns the
        handler's metrics dict. Accepts optional ``start_date``, ``end_date``
        (ISO-8601 strings) and ``group_by`` keyword arguments.
        """
        if not self._initialized or self._query_bus is None:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.request.queries import GetRequestMetricsQuery

        return await self._query_bus.execute(
            GetRequestMetricsQuery(
                start_date=kwargs.get("start_date"),
                end_date=kwargs.get("end_date"),
                group_by=kwargs.get("group_by", "status"),
            )
        )

    async def get_machine_health(self, *, machine_id: str, **kwargs: Any) -> Any:
        """Get machine health via GetMachineHealthQuery.

        Dispatches straight to the query bus (no orchestrator) and returns the
        ``MachineHealthDTO`` serialised to a plain dict. Pass ``machine_id`` and
        an optional ``refresh`` flag; ``refresh=True`` triggers a live provider
        health check instead of returning the persisted snapshot.
        """
        if not self._initialized or self._query_bus is None:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.application.dto.queries import GetMachineHealthQuery
        from orb.domain.base.exceptions import EntityNotFoundError

        try:
            result = await self._query_bus.execute(
                GetMachineHealthQuery(
                    machine_id=machine_id,
                    refresh=kwargs.get("refresh", False),
                )
            )
        except EntityNotFoundError:
            raise NotFoundError("Machine", machine_id)
        return result.to_dict()

    async def update_machine_status(self, *, machine_id: str, **kwargs: Any) -> Any:
        pass

    async def cleanup_machine_resources(self, **kwargs: Any) -> Any:
        pass

    # Provider operations
    async def get_provider_health(self, **kwargs: Any) -> Any:
        pass

    async def list_available_providers(self, **kwargs: Any) -> Any:
        pass

    async def get_provider_capabilities(self, **kwargs: Any) -> Any:
        pass

    async def get_provider_metrics(self, **kwargs: Any) -> Any:
        pass

    async def get_provider_strategy_config(self, **kwargs: Any) -> Any:
        pass

    async def execute_provider_operation(self, **kwargs: Any) -> Any:
        pass

    async def register_provider_strategy(self, **kwargs: Any) -> Any:
        pass

    async def update_provider_health(self, **kwargs: Any) -> Any:
        pass

    # Bulk operations
    async def get_multiple_requests(self, *, request_ids: list[str], **kwargs: Any) -> Any:
        pass

    async def get_multiple_templates(self, *, template_ids: list[str], **kwargs: Any) -> Any:
        pass

    async def get_multiple_machines(self, *, machine_ids: list[str], **kwargs: Any) -> Any:
        pass

    # Cleanup operations
    async def cleanup_old_requests(
        self,
        *,
        older_than_days: Optional[int] = None,
        statuses: Optional[list[str]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Hard-delete terminal request rows (no machine cascade).

        Delegates to :class:`CleanupDatabaseService.bulk_cleanup`, targeting the
        supplied terminal ``statuses`` (defaulting to all terminal statuses) and
        optionally restricting to rows older than ``older_than_days``.

        Logs a warning for each Kubernetes provider instance whose orphan GC deletes
        pods without a request record (``orphan_gc_enabled``, ``auto_cleanup_orphans``
        and ``orb_instance_id`` all set).
        """
        return await self._run_bulk_cleanup(
            statuses=statuses,
            older_than_days=older_than_days,
            include_machines=False,
        )

    async def cleanup_all_resources(
        self,
        *,
        older_than_days: Optional[int] = None,
        statuses: Optional[list[str]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Hard-delete terminal request rows and cascade-delete their machines.

        Delegates to :class:`CleanupDatabaseService.bulk_cleanup` with
        ``include_machines=True``.

        Logs a warning for each Kubernetes provider instance whose orphan GC deletes
        pods without a request record (``orphan_gc_enabled``, ``auto_cleanup_orphans``
        and ``orb_instance_id`` all set).
        """
        return await self._run_bulk_cleanup(
            statuses=statuses,
            older_than_days=older_than_days,
            include_machines=True,
        )

    async def _run_bulk_cleanup(
        self,
        *,
        statuses: Optional[list[str]],
        older_than_days: Optional[int],
        include_machines: bool,
    ) -> Dict[str, Any]:
        """Resolve the cleanup service and run ``bulk_cleanup`` off the event loop."""
        import functools

        from orb.application.services.admin.cleanup_database import CleanupDatabaseService

        assert self._container is not None  # noqa: S101  # type-narrowing; callers always check self._initialized before invoking this helper
        service = self._container.get(CleanupDatabaseService)

        target_statuses = statuses if statuses else list(_TERMINAL_REQUEST_STATUSES)

        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None,
            functools.partial(
                service.bulk_cleanup,
                statuses=target_statuses,
                older_than_days=older_than_days,
                include_machines=include_machines,
                caller_id="sdk",
            ),
        )
        return {
            "requests_deleted": result.requests_deleted,
            "machines_deleted": result.machines_deleted,
            "details": list(result.details),
        }

    # Storage operations
    async def list_storage_strategies(self, **kwargs: Any) -> Any:
        pass

    async def get_storage_health(self, **kwargs: Any) -> Any:
        pass

    async def get_storage_metrics(self, **kwargs: Any) -> Any:
        pass

    # Scheduler operations
    async def list_scheduler_strategies(self, **kwargs: Any) -> Any:
        pass

    async def get_scheduler_configuration(self, **kwargs: Any) -> Any:
        pass

    async def validate_scheduler_configuration(self, **kwargs: Any) -> Any:
        pass

    # System / config operations
    async def get_configuration_section(self, *, section: str, **kwargs: Any) -> Any:
        pass

    async def get_provider_config(self, **kwargs: Any) -> Any:
        pass

    async def validate_provider_config(self, **kwargs: Any) -> Any:
        pass

    async def get_system_status(self, **kwargs: Any) -> Any:
        pass

    async def validate_storage(self, **kwargs: Any) -> Any:
        pass

    async def validate_mcp(self, **kwargs: Any) -> Any:
        pass

    async def validate_provider_state(self, **kwargs: Any) -> Any:
        pass

    async def reload_provider_config(self, **kwargs: Any) -> Any:
        pass

    async def set_configuration(self, **kwargs: Any) -> Any:
        pass

    async def wait_for_request(
        self,
        request_id: str,
        *,
        timeout: float = 300.0,
        poll_interval: float = 10.0,
    ) -> dict[str, Any]:
        """Poll until the request reaches a terminal status or timeout expires.

        Raises:
            SDKError: If the SDK is not initialized.
            TimeoutError: If timeout expires before terminal status.
        """
        if not self._initialized:
            raise SDKError("SDK not initialized. Use as async context manager.")

        from orb.domain.request.request_types import RequestStatus

        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            status_result = await self.get_request_status(request_ids=[request_id], verbose=False)
            requests = status_result.get("requests", []) if isinstance(status_result, dict) else []
            result = requests[0] if requests else {}
            status_str = (
                result.get("status", "")
                if isinstance(result, dict)
                else getattr(result, "status", "")
            )
            try:
                if RequestStatus(status_str).is_terminal():
                    return result
            except ValueError:
                # Invalid or unknown status string; treat as non-terminal and continue polling.
                pass

            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise RequestTimeoutError(request_id=request_id, timeout=timeout)
            await asyncio.sleep(min(poll_interval, remaining))

    async def wait_for_return(
        self,
        return_request_id: str,
        *,
        timeout: float = 300.0,
        poll_interval: float = 10.0,
    ) -> dict[str, Any]:
        """Poll until the return request reaches a terminal status or timeout expires."""
        return await self.wait_for_request(
            return_request_id,
            timeout=timeout,
            poll_interval=poll_interval,
        )

    def __repr__(self) -> str:
        """Return string representation of SDK instance."""
        status = "initialized" if self._initialized else "not initialized"
        method_count = len(self._methods) if self._initialized else 0
        return f"ORBClient(provider_type='{self._config.provider_type}', status='{status}', methods={method_count})"


# Backward-compatible aliases
OpenResourceBroker = ORBClient
ORB = ORBClient
