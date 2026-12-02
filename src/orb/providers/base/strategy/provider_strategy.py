"""Provider Strategy Pattern - Core strategy interface and value objects.

This module implements the Strategy pattern for provider operations, allowing
runtime selection and switching of provider strategies while maintaining
clean separation of concerns and SOLID principles compliance.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from orb.monitoring.health import HealthCheck

from pydantic import BaseModel, ConfigDict, model_validator

from orb.config.schemas.provider_base import BaseProviderConfig
from orb.domain.base.operations import OperationType as ProviderOperationType

# ProviderOperationType is the domain OperationType re-exported under its
# historical provider-layer name — this used to be a second, independently
# declared enum with identical members, which risked drifting from the
# domain enum. A single canonical enum is now defined once in
# orb.domain.base.operations and re-exported here so every existing
# ProviderOperationType.* call site keeps working unchanged.


@dataclass
class ProviderOperation:
    """Value object representing a provider operation to be executed."""

    operation_type: ProviderOperationType
    parameters: dict[str, Any]
    context: Optional[dict[str, Any]] = None

    def __post_init__(self) -> None:
        """Validate operation parameters after initialization."""
        if not isinstance(self.parameters, dict):
            raise ValueError("Operation parameters must be a dictionary")

        if self.context is not None and not isinstance(self.context, dict):
            raise ValueError("Operation context must be a dictionary or None")


class ProviderResult(BaseModel):
    """Value object representing the result of a provider operation."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    success: bool
    data: Any = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    metadata: dict[str, Any] = {}
    routing_info: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def error_message_required_on_failure(self) -> "ProviderResult":
        if not self.success and not self.error_message:
            raise ValueError("error_message is required when success=False")
        return self

    @classmethod
    def success_result(
        cls, data: Any = None, metadata: Optional[dict[str, Any]] = None
    ) -> "ProviderResult":
        """Create a successful result."""
        return cls(success=True, data=data, metadata=metadata or {})

    @classmethod
    def error_result(
        cls,
        error_message: str,
        error_code: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> "ProviderResult":
        """Create an error result."""
        return cls(
            success=False,
            error_message=error_message,
            error_code=error_code,
            metadata=metadata or {},
        )


class ProviderCapabilities(BaseModel):
    """Value object representing provider capabilities and features."""

    provider_type: str
    supported_operations: list[ProviderOperationType]
    supported_apis: list[str] = []
    features: dict[str, Any] = {}
    limitations: dict[str, Any] = {}
    performance_metrics: dict[str, Any] = {}

    def supports_operation(self, operation: ProviderOperationType) -> bool:
        """Check if provider supports a specific operation."""
        return operation in self.supported_operations

    def get_feature(self, feature_name: str, default: Any = None) -> Any:
        """Get a specific feature value."""
        return self.features.get(feature_name, default)


class ProviderHealthStatus(BaseModel):
    """Value object representing provider health status."""

    is_healthy: bool
    status_message: str
    last_check_time: Optional[str] = None
    response_time_ms: Optional[float] = None
    error_details: Optional[dict[str, Any]] = None

    @classmethod
    def healthy(
        cls,
        message: str = "Provider is healthy",
        response_time_ms: Optional[float] = None,
    ) -> "ProviderHealthStatus":
        """Create a healthy status."""
        return cls(is_healthy=True, status_message=message, response_time_ms=response_time_ms)

    @classmethod
    def unhealthy(
        cls, message: str, error_details: Optional[dict[str, Any]] = None
    ) -> "ProviderHealthStatus":
        """Create an unhealthy status."""
        return cls(is_healthy=False, status_message=message, error_details=error_details or {})


class ProviderStrategy(ABC):
    """
    Abstract base class for provider strategies.

    This interface defines the contract that all provider strategies must implement.
    It follows the Strategy pattern to allow runtime selection and switching of
    provider implementations while maintaining clean separation of concerns.

    The strategy pattern enables:
    - Runtime provider switching
    - Provider composition and chaining
    - Fallback and resilience strategies
    - Load balancing across providers
    - Easy testing and mocking
    """

    def __init__(self, config: BaseProviderConfig) -> None:
        """
        Initialize the provider strategy with configuration.

        Args:
            config: Provider-specific configuration

        Raises:
            ValueError: If configuration is invalid
        """
        self._config = config
        self._initialized = False

    @property
    @abstractmethod
    def provider_type(self) -> str:
        """
        Get the provider type identifier.

        Returns:
            String identifier for the provider type (e.g., 'aws', 'provider1', 'provider2')
        """

    @property
    def is_initialized(self) -> bool:
        """Check if the strategy is initialized."""
        return self._initialized

    @abstractmethod
    def initialize(self) -> bool:
        """
        Initialize the provider strategy.

        This method should set up any necessary connections, validate configuration,
        and prepare the strategy for operation execution.

        Returns:
            True if initialization successful, False otherwise

        Raises:
            ProviderError: If initialization fails critically
        """

    @abstractmethod
    async def execute_operation(self, operation: ProviderOperation) -> ProviderResult:
        """
        Execute a provider operation using this strategy.

        This is the core method of the strategy pattern that executes
        provider-specific operations based on the operation type and parameters.

        Args:
            operation: The operation to execute

        Returns:
            Result of the operation execution

        Raises:
            ProviderError: If operation execution fails
            ValueError: If operation is not supported
        """

    async def execute_operation_async(self, operation: ProviderOperation) -> ProviderResult:
        """
        Execute a provider operation asynchronously.

        Default implementation runs sync version in thread pool.
        Subclasses can override for native async implementation.

        Args:
            operation: The operation to execute

        Returns:
            Result of the operation execution
        """
        import asyncio
        import concurrent.futures

        # Run sync version in thread pool to avoid blocking event loop
        loop = asyncio.get_running_loop()
        with concurrent.futures.ThreadPoolExecutor() as executor:
            return await loop.run_in_executor(executor, self.execute_operation, operation)  # type: ignore[arg-type]

    async def start_daemon_services(self) -> None:
        """Start background services that require an asyncio event loop.

        Default implementation is a no-op.  Providers that maintain background
        tasks (watch streams, periodic reconcilers, garbage collectors) override
        this to start them.

        Lifecycle contract:

        * ``initialize`` must be cheap and synchronous: validate config, set up
          lazy state, return ``True``.  No I/O, no event-loop work, no
          background tasks.
        * ``start_daemon_services`` runs after ``initialize`` succeeds and only
          in long-lived daemon contexts (the REST API server).  CLI commands
          never call it because they don't keep a loop running long enough for
          background tasks to be useful and shouldn't pay the cost.

        Implementations must be idempotent: calling more than once is safe.
        """
        return

    def configure_leader_gating(self, enabled: bool) -> None:
        """Tell the provider whether leader election decides who runs singleton work.

        When ``enabled``, services that must run on one replica at a time are not
        started by :meth:`start_daemon_services`; the server starts them through
        :meth:`start_leader_services` while this replica holds leadership.
        Default implementation is a no-op.
        """
        return

    def start_leader_services(self) -> None:
        """Start the services that must run on exactly one replica.

        Called synchronously from the event loop when this replica gains
        leadership; it must not block. Default implementation is a no-op.
        Implementations must be idempotent.
        """
        return

    async def stop_leader_services(self) -> None:
        """Stop the services started by :meth:`start_leader_services`.

        Called when this replica loses leadership or shuts down. Default
        implementation is a no-op. Implementations must be idempotent.
        """
        return

    @abstractmethod
    def get_capabilities(self) -> ProviderCapabilities:
        """
        Get the capabilities and features of this provider strategy.

        Returns:
            Provider capabilities including supported operations and features
        """

    @abstractmethod
    def check_health(self) -> ProviderHealthStatus:
        """
        Check the health status of this provider strategy.

        This method should verify that the provider is operational and
        can handle requests. It's used for health monitoring and
        strategy selection decisions.

        Returns:
            Current health status of the provider
        """

    @classmethod
    @abstractmethod
    def generate_provider_name(cls, config: dict[str, Any]) -> str:
        """Generate provider name based on provider-specific components.

        Args:
            config: Provider configuration dict

        Returns:
            Provider name following provider-specific convention
        """

    @abstractmethod
    def parse_provider_name(self, provider_name: str) -> dict[str, str]:
        """Parse provider name back to components.

        Args:
            provider_name: Provider name to parse

        Returns:
            Dict with provider-specific components
        """

    @abstractmethod
    def get_provider_name_pattern(self) -> str:
        """Get the naming pattern for this provider type.

        Returns:
            Pattern string describing the provider-specific naming convention
        """

    @classmethod
    def get_available_credential_sources(cls) -> list[dict]:
        """Get available credential sources for this provider.

        Each entry in the returned list must contain:

        - ``name`` (str | None): technical identifier passed to
          ``test_credentials`` as ``credential_source``.
        - ``description`` (str): human-readable label shown in ``orb init``.
        - ``config_delta`` (dict): provider-config keys to merge into the
          provider config when this source is selected.  The base
          ``init_command_handler`` calls ``provider_config.update(config_delta)``
          so providers declare exactly which keys they populate.  An empty dict
          means the selected source contributes no extra config keys (e.g. an
          environment-credential entry that needs no profile name).

        Returns:
            List of credential source dicts.  Default implementation returns
            an empty list (providers that ship no credential discovery skip the
            selection step entirely).
        """
        return []

    @classmethod
    def test_credentials(cls, credential_source: Optional[str] = None, **kwargs) -> dict:
        """Test credentials and return metadata.

        Args:
            credential_source: Optional credential source identifier
            **kwargs: Additional parameters (region, etc.)

        Returns:
            Dict with success status and metadata.
            Default implementation returns failure.
        """
        return {"success": False, "error": "Credential testing not implemented"}

    @classmethod
    def release_init_resources(cls) -> None:
        """Release init-scoped state for this provider.

        Called once at the end of every ``orb init`` run for each provider type
        used.  Providers that cache credentials or clients while the wizard
        runs clear those caches and close any open resources here.  The default
        implementation does nothing.
        """
        pass

    @classmethod
    def get_credential_requirements(cls) -> dict:
        """Get required credential parameters for this provider.

        Returns:
            Dict mapping parameter names to requirement info.
            Default implementation returns empty dict.
        """
        return {}

    @classmethod
    def get_operational_requirements(cls) -> dict:
        """What's needed to operate after authentication (e.g. region, project).

        Returns a dict of param_name -> {"required": bool, "description": str}.
        Asked after credentials are tested successfully.
        """
        return {}

    @classmethod
    def get_ui_column_schema(cls) -> list[Any]:
        """Return UI column descriptors contributed by this provider strategy.

        Each descriptor is a :class:`~orb.application.dto.system.UIColumnDescriptor`
        instance declaring a column the UI should render for a given resource type.

        The import is deferred so that provider packages without the application
        DTO layer installed can still load without error.

        Declared as a ``@classmethod`` so callers can retrieve the schema from
        the class directly — no instance (and therefore no live AWS credentials
        or I/O) is required.

        Default implementation returns an empty list — providers opt in by
        overriding this method.  Existing provider strategies that do not
        override remain fully backward-compatible.

        Returns:
            List of UIColumnDescriptor instances (may be empty).
        """
        return []

    @classmethod
    def get_cli_extra_config_keys(cls) -> set[str]:
        """Return the set of infrastructure_defaults keys that belong in provider
        config rather than template_defaults.

        Override in provider-specific strategies.
        Default is empty — no keys are config-only.
        """
        return set()

    @classmethod
    def get_cli_provider_config(cls, args: Any) -> dict[str, Any]:
        """Extract provider-specific config keys from parsed CLI args.

        Returns a dict of key/value pairs that should populate the
        ``provider_instance.config`` block written by ``orb init``.  The
        returned dict is passed through the init helpers as a single
        ``provider_config`` argument rather than spreading individual
        positional parameters such as ``region`` and ``profile``.

        Override in provider-specific strategies to expose the full set of
        provider config fields.  The base implementation returns an empty
        dict so providers that have not yet adopted this slot are unaffected.

        Args:
            args: Parsed argparse.Namespace from the ``orb init`` invocation.

        Returns:
            Dict mapping provider config key names to their CLI-sourced values.
        """
        return {}

    @classmethod
    def get_resource_id_pattern(cls) -> Optional[str]:
        """Return a regex pattern that validates provider-specific resource IDs.

        Return ``None`` (default) when the provider does not enforce a
        resource-ID naming convention.  Return a regex string when the
        provider issues predictable IDs that should be validated at the
        storage / API boundary — e.g. AWS's ``i-<hex>`` instance IDs.

        Declared as a ``@classmethod`` so callers can retrieve the pattern from
        the class directly — no instance (and therefore no live credentials or
        I/O) is required.

        Returns:
            Regex pattern string, or ``None`` if no pattern is enforced.
        """
        return None

    @classmethod
    def get_cli_infrastructure_defaults(cls, args: Any) -> dict[str, Any]:
        """Extract provider-specific infrastructure defaults from parsed CLI args.

        Override in provider-specific strategies.
        Default returns empty dict.
        """
        return {}

    def register_health_checks(self, health_check: "HealthCheck") -> None:
        """Register provider-specific health checks.

        Default is a no-op. Override in provider-specific strategies.

        Args:
            health_check: HealthCheck instance
        """
        pass

    def resolve_api_alias(self, raw_api: str) -> str:
        """Resolve a provider API name to its canonical form.

        Default implementation is a passthrough — subclasses override to map
        legacy or alternate names to the canonical registry key.

        Args:
            raw_api: Raw API name from template or request data.

        Returns:
            Canonical API name for this provider.
        """
        return raw_api

    @abstractmethod
    def cleanup(self) -> None:
        """
        Clean up resources used by the strategy.

        This method should be called when the strategy is no longer needed
        to ensure resource cleanup (connections, handles, etc.).
        Default implementation does nothing - override if cleanup is needed.
        """
        pass

    def __enter__(self) -> "ProviderStrategy":
        """Context manager entry."""
        if not self._initialized and not self.initialize():
            raise RuntimeError(f"Failed to initialize {self.provider_type} provider strategy")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit with cleanup."""
        self.cleanup()
