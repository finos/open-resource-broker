"""Capability interfaces that ``ProviderStrategy`` is composed of.

Callers that need only one capability (for example the UI column schema) depend
on that interface instead of the whole strategy.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Optional

from typing_extensions import Self

if TYPE_CHECKING:
    from orb.monitoring.health import HealthCheck
    from orb.providers.base.strategy.provider_strategy import (
        ProviderCapabilities,
        ProviderHealthStatus,
        ProviderOperation,
        ProviderResult,
    )


class ProviderLifecycle(ABC):
    """Lifecycle of a provider strategy: initialise, release and context management."""

    _initialized: bool

    @property
    @abstractmethod
    def provider_type(self) -> str:
        """Provider type identifier (e.g. 'aws')."""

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
    def cleanup(self) -> None:
        """
        Clean up resources used by the strategy.

        This method should be called when the strategy is no longer needed
        to ensure resource cleanup (connections, handles, etc.).
        Default implementation does nothing - override if cleanup is needed.
        """
        pass

    @classmethod
    def release_init_resources(cls) -> None:
        """Release init-scoped state for this provider.

        Called once at the end of every ``orb init`` run for each provider type
        used.  Providers that cache credentials or clients while the wizard
        runs clear those caches and close any open resources here.  The default
        implementation does nothing.
        """
        pass

    def __enter__(self) -> Self:
        """Context manager entry."""
        if not self._initialized and not self.initialize():
            raise RuntimeError(f"Failed to initialize {self.provider_type} provider strategy")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit with cleanup."""
        self.cleanup()


class ProviderExecution(ABC):
    """Run operations and report what the provider can do and how healthy it is."""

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
            return await loop.run_in_executor(executor, self.execute_operation, operation)  # type: ignore[arg-type]  # returns CoroutineType[Any, Any, ProviderResult] where the declared type is ProviderResult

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


class ProviderNaming(ABC):
    """Provider naming conventions and resource-ID patterns."""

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


class ProviderCredentials(ABC):
    """Credential discovery and verification for ``orb init``."""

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


class ProviderCliMetadata(ABC):
    """Provider contributions to the CLI and UI: columns, config keys and defaults."""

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
    def get_cli_infrastructure_defaults(cls, args: Any) -> dict[str, Any]:
        """Extract provider-specific infrastructure defaults from parsed CLI args.

        Override in provider-specific strategies.
        Default returns empty dict.
        """
        return {}
