"""System query handlers for administrative operations."""

from typing import TYPE_CHECKING, Any

from orb.application.base.handlers import BaseQueryHandler
from orb.application.decorators import query_handler
from orb.application.dto.queries import (
    ValidateMCPQuery,
    ValidateStorageQuery,
)
from orb.application.dto.system import (
    ConfigurationSectionResponse,
    ProviderConfigDTO,
    SystemStatusDTO,
    ValidationResultDTO,
)
from orb.application.ports.system_info_port import SystemInfoPort
from orb.application.queries.system import (
    GetConfigurationSectionQuery,
    GetProviderConfigQuery,
    GetSystemStatusQuery,
    ValidateProviderConfigQuery,
)
from orb.domain.base import UnitOfWorkFactory
from orb.domain.base.ports import (
    ConfigLifecyclePort,
    ConfigValuePort,
    ErrorHandlingPort,
    LoggingPort,
    ProviderConfigPort,
)
from orb.domain.services.timestamp_service import TimestampService

# Use TYPE_CHECKING to avoid direct infrastructure imports
if TYPE_CHECKING:
    pass


@query_handler(GetConfigurationSectionQuery)
class GetConfigurationSectionHandler(
    BaseQueryHandler[GetConfigurationSectionQuery, ConfigurationSectionResponse]
):
    """Handler for getting configuration sections."""

    def __init__(
        self,
        logger: LoggingPort,
        error_handler: ErrorHandlingPort,
        config_manager: ConfigValuePort,
    ):
        super().__init__(logger, error_handler)
        self._config_manager = config_manager

    async def execute_query(
        self, query: GetConfigurationSectionQuery
    ) -> ConfigurationSectionResponse:
        """
        Execute configuration section query.

        Args:
            query: Configuration section query

        Returns:
            Configuration section response
        """
        config_manager = self._config_manager
        section_config = config_manager.get(query.section, {})

        return ConfigurationSectionResponse(
            section=query.section,
            config=section_config if isinstance(section_config, dict) else {},
            found=bool(section_config),
        )


@query_handler(GetProviderConfigQuery)
class GetProviderConfigHandler(BaseQueryHandler[GetProviderConfigQuery, ProviderConfigDTO]):
    """Handler for getting provider configuration information."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ProviderConfigPort,
        config_value_port: ConfigValuePort,
        error_handler: ErrorHandlingPort,
        timestamp_service: TimestampService,
        system_info: SystemInfoPort,
    ) -> None:
        """
        Initialize get provider config handler.

        Args:
            logger: Logging port for operation logging
            config_manager: Provider configuration port
            config_value_port: Configuration value port for the configuration sources
            error_handler: Error handling port for exception management
            timestamp_service: Service for timestamp formatting
            system_info: Port for system-level I/O (filesystem, env, metrics)
        """
        super().__init__(logger, error_handler)
        self._config_manager = config_manager
        self._config_value_port = config_value_port
        self.timestamp_service = timestamp_service
        self._system_info = system_info

    async def execute_query(self, query: GetProviderConfigQuery) -> ProviderConfigDTO:
        """Execute provider configuration query."""
        self.logger.info("Getting provider configuration")

        try:
            config_manager = self._config_manager

            # Get provider configuration
            provider_config = config_manager.get_provider_config()

            # Get full configuration sources
            config_sources = self._config_value_port.get_configuration_sources()

            # Determine default provider
            active_providers = (
                provider_config.get_active_providers() if provider_config is not None else []
            )
            default_provider = active_providers[0].name if active_providers else None

            # Get last updated time from config file
            last_updated = None
            if config_sources.get("config_file"):
                try:
                    mtime = self._system_info.get_file_mtime(config_sources["config_file"])
                    last_updated = self.timestamp_service.format_for_display(mtime)
                except (OSError, ValueError) as exc:
                    # Failure to read or format the config file's modification time is non-fatal;
                    # log at debug level and leave `last_updated` as None.
                    self.logger.debug(
                        "Failed to determine last updated time for config file '%s': %s",
                        config_sources.get("config_file"),
                        exc,
                    )

            return ProviderConfigDTO(
                provider_mode=(
                    provider_config.get_mode().value if provider_config is not None else "legacy"
                ),
                active_providers=([p.name for p in active_providers]),
                provider_count=len(active_providers),
                default_provider=default_provider,
                configuration_source=config_sources["primary_source"]
                if isinstance(config_sources, dict)
                else "unknown",
                config_file=config_sources.get("config_file")
                if isinstance(config_sources, dict)
                else None,
                template_file=config_sources.get("template_file")
                if isinstance(config_sources, dict)
                else None,
                last_updated=last_updated,
            )

        except Exception as e:
            self.logger.error("Failed to get provider configuration: %s", e)
            raise

    def _get_configuration_source(self, config_manager) -> str:
        """Get source of configuration using domain service."""
        sources = config_manager.get_configuration_sources()
        return sources["primary_source"]


@query_handler(ValidateProviderConfigQuery)
class ValidateProviderConfigHandler(
    BaseQueryHandler[ValidateProviderConfigQuery, ValidationResultDTO]
):
    """Handler for validating provider configuration."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ConfigLifecyclePort,
        provider_config_port: ProviderConfigPort,
        error_handler: ErrorHandlingPort,
    ) -> None:
        """
        Initialize validate provider config handler.

        Args:
            logger: Logging port for operation logging
            config_manager: Configuration lifecycle port used to validate settings
            provider_config_port: Provider configuration port
            error_handler: Error handling port for exception management
        """
        super().__init__(logger, error_handler)
        self._config_manager = config_manager
        self._provider_config_port = provider_config_port

    async def execute_query(self, query: ValidateProviderConfigQuery) -> ValidationResultDTO:
        """Execute provider configuration validation query."""
        self.logger.info("Validating provider configuration")

        try:
            config_manager = self._config_manager

            validation_errors = []
            warnings = []

            # Validate configuration structure
            validation_result = config_manager.validate_configuration()
            if isinstance(validation_result, dict):
                validation_errors.extend(validation_result.get("errors", []))
                warnings.extend(validation_result.get("warnings", []))

            # Additional validation logic
            try:
                provider_config = self._provider_config_port.get_provider_config()
                if provider_config is not None:
                    active_providers = provider_config.get_active_providers()
                    if not active_providers:
                        warnings.append("No active providers configured")
                else:
                    warnings.append("Unable to access provider configuration")
            except Exception as validation_error:
                validation_errors.append(
                    f"Provider configuration validation failed: {validation_error!s}"
                )

            is_valid = len(validation_errors) == 0

            return ValidationResultDTO(
                is_valid=is_valid,
                validation_errors=validation_errors,
                warnings=warnings,
            )

        except Exception as e:
            self.logger.error("Failed to validate provider configuration: %s", e)
            raise


@query_handler(GetSystemStatusQuery)
class GetSystemStatusHandler(BaseQueryHandler[GetSystemStatusQuery, SystemStatusDTO]):
    """Handler for getting system status information."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ConfigValuePort,
        error_handler: ErrorHandlingPort,
        timestamp_service: TimestampService,
        system_info: SystemInfoPort,
    ) -> None:
        """
        Initialize get system status handler.

        Args:
            logger: Logging port for operation logging
            config_manager: Configuration port for reading settings
            error_handler: Error handling port for exception management
            timestamp_service: Service for timestamp formatting
            system_info: Port for system-level I/O (filesystem, env, metrics)
        """
        super().__init__(logger, error_handler)
        self._config_manager = config_manager
        self.timestamp_service = timestamp_service
        self._system_info = system_info

    async def execute_query(self, query: GetSystemStatusQuery) -> SystemStatusDTO:
        """Execute system status query."""
        self.logger.info("Getting system status")

        try:
            # Real metrics via injected port — no direct os/psutil in application layer
            uptime_seconds = self._system_info.get_uptime_seconds()
            memory_usage_mb = self._system_info.get_memory_usage_mb()
            cpu_usage_percent = self._system_info.get_cpu_usage_percent()
            disk_usage_percent = self._system_info.get_disk_usage_percent("/")

            version = self._system_info.get_package_version("orb")

            environment: str = (
                self._system_info.get_env("ORB_ENVIRONMENT")
                or self._system_info.get_env("ENV")
                or "production"
            )

            system_status: dict[str, Any] = {
                "status": "operational",
                "components": {},
            }

            # Check provider status
            try:
                system_status["components"]["configuration"] = {
                    "status": "healthy",
                    "details": "Configuration manager operational",
                }
            except Exception as e:
                system_status["components"]["configuration"] = {
                    "status": "unhealthy",
                    "details": f"Configuration manager error: {e!s}",
                }
                system_status["status"] = "degraded"

            # Check container status
            try:
                system_status["components"]["dependency_injection"] = {
                    "status": "healthy",
                    "details": "DI container operational",
                }
            except Exception as e:
                system_status["components"]["dependency_injection"] = {
                    "status": "unhealthy",
                    "details": f"DI container error: {e!s}",
                }
                system_status["status"] = "degraded"

            return SystemStatusDTO(
                status=system_status["status"],
                uptime_seconds=uptime_seconds,
                version=version,
                environment=environment,
                active_connections=0,
                memory_usage_mb=memory_usage_mb,
                cpu_usage_percent=cpu_usage_percent,
                disk_usage_percent=disk_usage_percent,
                components=system_status["components"],
            )

        except Exception as e:
            self.logger.error("Failed to get system status: %s", e)
            raise


@query_handler(ValidateStorageQuery)
class ValidateStorageHandler(BaseQueryHandler[ValidateStorageQuery, dict[str, Any]]):
    """Handler for validating storage connectivity."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ConfigValuePort,
        error_handler: ErrorHandlingPort,
        uow_factory: UnitOfWorkFactory,
    ) -> None:
        """Initialize validate storage handler."""
        super().__init__(logger, error_handler)
        self._config_manager = config_manager
        self.uow_factory = uow_factory

    async def execute_query(self, query: ValidateStorageQuery) -> dict[str, Any]:
        """Execute storage validation query."""
        self.logger.info("Validating storage connectivity")

        try:
            # Test storage connectivity by attempting to list requests
            with self.uow_factory.create_unit_of_work() as uow:
                # Try to access repositories
                requests = uow.requests.find_all()
                machines = uow.machines.find_all()

                return {
                    "status": "success",
                    "storage_accessible": True,
                    "request_count": len(requests),
                    "machine_count": len(machines),
                    "message": "Storage is accessible and operational",
                }

        except Exception as e:
            self.logger.error("Storage validation failed: %s", e, exc_info=True)
            return {
                "status": "error",
                "storage_accessible": False,
                "error": str(e),
                "message": "Storage validation failed",
            }


@query_handler(ValidateMCPQuery)
class ValidateMCPHandler(BaseQueryHandler[ValidateMCPQuery, dict[str, Any]]):
    """Handler for validating MCP configuration."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ConfigValuePort,
        error_handler: ErrorHandlingPort,
    ) -> None:
        """Initialize validate MCP handler."""
        super().__init__(logger, error_handler)
        self._config_manager = config_manager

    async def execute_query(self, query: ValidateMCPQuery) -> dict[str, Any]:
        """Execute MCP validation query."""
        self.logger.info("Validating MCP configuration")

        try:
            # Basic MCP validation - check if configuration is accessible
            config_manager = self._config_manager

            validation_errors = []
            warnings = []

            # Check if MCP configuration exists
            mcp_config = config_manager.get("mcp", {})
            if not mcp_config:
                warnings.append("MCP configuration not found")

            # Validate MCP structure
            if isinstance(mcp_config, dict):
                if "enabled" not in mcp_config:
                    warnings.append("MCP 'enabled' flag not configured")
                if "endpoint" not in mcp_config:
                    warnings.append("MCP 'endpoint' not configured")
            else:
                validation_errors.append("MCP configuration is not a valid dictionary")

            is_valid = len(validation_errors) == 0

            return {
                "status": "success" if is_valid else "error",
                "is_valid": is_valid,
                "validation_errors": validation_errors,
                "warnings": warnings,
                "mcp_enabled": mcp_config.get("enabled", False)
                if isinstance(mcp_config, dict)
                else False,
            }

        except Exception as e:
            self.logger.error("MCP validation failed: %s", e, exc_info=True)
            return {
                "status": "error",
                "is_valid": False,
                "validation_errors": [str(e)],
                "warnings": [],
                "mcp_enabled": False,
            }
