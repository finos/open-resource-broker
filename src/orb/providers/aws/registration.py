"""AWS Provider Registration - Register AWS provider with the provider registry."""

import json
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

# Use TYPE_CHECKING to avoid direct infrastructure import
if TYPE_CHECKING:
    from orb.config.schemas.provider_strategy_schema import ProviderInstanceConfig
    from orb.domain.base.ports import LoggingPort
    from orb.providers.registry import ProviderRegistry

# Template extension imports for our new functionality
from orb.domain.template.factory import TemplateFactory
from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.registry.template_extension_registry import TemplateExtensionRegistry
from orb.providers.aws.domain.template.aws_template_dto_config import AWSTemplateDTOConfig
from orb.providers.aws.domain.template.value_objects import migrate_legacy_on_demand_strategy
from orb.providers.base.config_input import (
    provider_config_mapping,
    provider_instance_name,
    warn_unknown_config_keys,
)

_module_logger = get_logger(__name__)


def create_aws_strategy(provider_config: Any) -> Any:
    """
    Create AWS provider strategy from configuration.

    Args:
        provider_config: Provider instance configuration

    Returns:
        Configured AWSProviderStrategy instance
    """
    from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
    from orb.providers.aws.configuration.config import AWSProviderConfig
    from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy

    try:
        # Handle AWSProviderConfig object directly
        if isinstance(provider_config, AWSProviderConfig):
            aws_config = provider_config
            provider_instance_config = None
            provider_name = None
        # Handle ProviderInstanceConfig object
        elif hasattr(provider_config, "config"):
            # ProviderInstanceConfig object
            config_data = provider_config.config
            provider_instance_config = provider_config
            provider_name = provider_config.name
            # Create AWS configuration
            aws_config = AWSProviderConfig(**config_data)
        else:
            # Raw config dict
            config_data = provider_config
            provider_instance_config = None
            provider_name = None
            # Create AWS configuration
            aws_config = AWSProviderConfig(**(config_data or {}))

        # Create a simple logger adapter for now
        # The DI container will inject the appropriate logger later if needed
        logger = LoggingAdapter()

        config_port = None
        config_sections_port = None
        config_paths_port = None
        config_value_port = None
        try:
            from orb.domain.base.ports import (
                ConfigPathsPort,
                ConfigSectionsPort,
                ConfigValuePort,
                ProviderConfigPort,
            )
            from orb.infrastructure.di.container import get_container

            _container = get_container()
            config_port = _container.get(ProviderConfigPort)
            config_sections_port = _container.get(ConfigSectionsPort)
            config_paths_port = _container.get(ConfigPathsPort)
            config_value_port = _container.get(ConfigValuePort)
        except Exception as e:
            logger.debug("Could not get config port from DI container: %s", e)

        console_port = None
        try:
            from orb.domain.base.ports.console_port import ConsolePort
            from orb.infrastructure.di.container import get_container

            console_port = get_container().get(ConsolePort)
        except Exception as e:
            logger.debug("Could not get console port from DI container: %s", e)

        # Create AWS provider strategy
        strategy = AWSProviderStrategy(
            config=aws_config,
            logger=logger,
            provider_name=provider_name,
            provider_instance_config=provider_instance_config,
            config_port=config_port,
            console=console_port,
            config_sections_port=config_sections_port,
            config_paths_port=config_paths_port,
            config_value_port=config_value_port,
        )

        # Initialize the strategy
        if not strategy.initialize():
            raise RuntimeError("Failed to initialize AWS provider strategy")

        with suppress(Exception):
            from orb.domain.base.ports.health_check_port import HealthCheckPort
            from orb.infrastructure.di.container import get_container
            from orb.providers.aws.health import (
                lazy_aws_client_getter,
                register_aws_health_checks,
            )
            from orb.providers.health_scoping import (
                connectivity_check_kind,
                is_default_provider_instance,
            )

            # Register connectivity checks only for the default/active instance
            # so a secondary AWS instance cannot drag the overall status down.
            provider_cfg = config_port.get_provider_config() if config_port else None
            if config_port is not None and is_default_provider_instance(
                provider_name, provider_cfg
            ):
                health_check = get_container().get(HealthCheckPort)
                try:
                    _storage_strategy = (
                        config_sections_port.get_storage_strategy()
                        if config_sections_port is not None
                        else "json"
                    )
                except Exception:
                    _storage_strategy = "json"
                # When AWS is the sole enabled provider its connectivity gates
                # readiness (kind="core"); with multiple providers it does not.
                register_aws_health_checks(
                    health_check,
                    # Resolved on first check execution so creating the strategy
                    # (as ``orb init`` does) never opens an AWS session.
                    lazy_aws_client_getter(lambda: strategy.aws_client),
                    _storage_strategy,
                    kind=connectivity_check_kind(provider_cfg),
                )

        # Set provider name for identification
        if hasattr(strategy, "name") and provider_name:
            strategy.name = provider_name  # type: ignore[misc]  # name is set on AWSProviderStrategy dynamically, outside its declared attributes

        return strategy

    except ImportError as e:
        raise ImportError(f"AWS provider strategy not available: {e!s}")
    except Exception as e:
        raise RuntimeError(f"Failed to create AWS strategy: {e!s}")


def create_aws_config(data: "ProviderInstanceConfig | Mapping[str, Any]") -> Any:
    """
    Create AWS configuration from data dictionary.

    Args:
        data: Configuration data dictionary

    Returns:
        Configured AWSProviderConfig instance
    """
    try:
        from orb.providers.aws.configuration.config import AWSProviderConfig

        # AWSProviderConfig inherits from BaseSettings, so env vars are automatically loaded
        settings = provider_config_mapping(data)
        if isinstance(settings, Mapping):
            warn_unknown_config_keys(
                AWSProviderConfig,
                settings,
                provider_instance_name(data),
                _module_logger,
                consumed_keys=("aws_connection_timeout", "connection_timeout_ms"),
            )
        return AWSProviderConfig(**settings)
    except ImportError as e:
        raise ImportError(f"AWS configuration not available: {e!s}")
    except Exception as e:
        raise RuntimeError(f"Failed to create AWS config: {e!s}")


def register_aws_provider_settings() -> None:
    """Register AWSProviderConfig with the provider settings registry."""
    try:
        from orb.config.schemas.provider_settings_registry import ProviderSettingsRegistry
        from orb.providers.aws.configuration.config import AWSProviderConfig

        # Idempotency guard: skip if already registered.
        if ProviderSettingsRegistry.get_or_none("aws") is not None:
            return

        # Register AWSProviderConfig as the settings class for AWS providers
        ProviderSettingsRegistry.register_provider_settings("aws", AWSProviderConfig)

    except ImportError:
        # Registry not available, skip registration
        pass
    except Exception as e:
        raise RuntimeError(f"Failed to register AWS provider settings: {e!s}")


def create_aws_resolver() -> Any:
    """
    Create AWS template resolver.

    Returns:
        AWS template resolver instance
    """
    # Image resolution is now handled by a generic service; return None to
    # indicate no legacy resolver is needed.
    return None


def create_aws_validator(provider_config: Any = None) -> Any:
    """
    Create AWS template validator.

    Args:
        provider_config: AWSProviderConfig instance or raw config dict

    Returns:
        AWSValidationAdapter instance, or None if config unavailable
    """
    try:
        from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
        from orb.providers.aws.configuration.config import AWSProviderConfig
        from orb.providers.aws.infrastructure.adapters.aws_validation_adapter import (
            AWSValidationAdapter,
        )

        if provider_config is None:
            return None

        if isinstance(provider_config, AWSProviderConfig):
            aws_config = provider_config
        elif hasattr(provider_config, "config"):
            aws_config = AWSProviderConfig(**provider_config.config)
        elif isinstance(provider_config, dict):
            aws_config = AWSProviderConfig(**provider_config)
        else:
            return None

        return AWSValidationAdapter(config=aws_config, logger=LoggingAdapter())
    except Exception as e:
        raise RuntimeError(f"Failed to create AWS validator: {e!s}")


def _load_aws_default_api() -> Optional[str]:
    """Extract the default provider API from aws_defaults.json.

    Returns the value at provider.provider_defaults.aws.template_defaults.provider_api,
    or None if the file cannot be read or the key is absent.
    """
    try:
        defaults_file = Path(__file__).parent / "config" / "aws_defaults.json"
        data = json.loads(defaults_file.read_text())
        return (
            data.get("provider", {})
            .get("provider_defaults", {})
            .get("aws", {})
            .get("template_defaults", {})
            .get("provider_api")
        )
    except Exception as e:
        _module_logger.debug("Could not read AWS default provider API from defaults file: %s", e)
        return None


def _load_aws_strategy_class() -> type:
    """Import the strategy class on demand so registration does not load the SDK."""
    from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy

    return AWSProviderStrategy


def register_aws_provider(
    registry: "Optional[ProviderRegistry]" = None,
    logger: "Optional[LoggingPort]" = None,
    instance_name: Optional[str] = None,
) -> None:
    """Register AWS provider with the provider registry.

    Args:
        registry: Provider registry instance (optional)
        logger: Logger port for logging (optional)
        instance_name: Optional instance name for multi-instance support
    """
    if registry is None:
        # Import here to avoid circular dependencies
        from orb.providers.registry import get_provider_registry

        registry = get_provider_registry()

    try:
        if instance_name:
            # Register as named instance
            registry.register_provider_instance(
                provider_type="aws",
                instance_name=instance_name,
                strategy_factory=create_aws_strategy,
                config_factory=create_aws_config,
                resolver_factory=create_aws_resolver,
                validator_factory=create_aws_validator,
            )
        else:
            # Register as provider type (backward compatibility)
            registry.register_provider(
                provider_type="aws",
                strategy_factory=create_aws_strategy,
                config_factory=create_aws_config,
                resolver_factory=create_aws_resolver,
                validator_factory=create_aws_validator,
                strategy_class_loader=_load_aws_strategy_class,
                default_api=_load_aws_default_api(),
                template_row_migration=migrate_legacy_on_demand_strategy,
            )

        # Register AWS template store
        # _register_aws_template_store(logger)

        # Register AWS template adapter (following adapter/port pattern)
        # _register_aws_template_adapter(logger)

        if logger:
            logger.info("AWS provider registered successfully")

    except Exception as e:
        if logger:
            logger.error("Failed to register AWS provider: %s", str(e))
        raise


def _register_aws_template_store(logger: "Optional[LoggingPort]" = None) -> None:
    """Register AWS template store - DISABLED: Template system consolidated.

    Template functionality has been consolidated into the integrated TemplateConfigurationManager.
    Provider-specific template logic is now handled by the scheduler strategy pattern.
    """
    if logger:
        logger.debug("AWS template store registration skipped - using integrated template system")
    # No-op: Template system has been consolidated


def _register_aws_template_adapter(logger: "Optional[LoggingPort]" = None) -> None:
    """Register AWS template adapter with the DI container."""
    try:
        from orb.domain.base.ports.template_adapter_port import TemplateAdapterPort
        from orb.infrastructure.di.container import get_container
        from orb.providers.aws.infrastructure.adapters.template_adapter import (
            AWSTemplateAdapter,
            create_aws_template_adapter,
        )

        container = get_container()

        # Register AWS template adapter factory
        def aws_template_adapter_factory(container_instance):
            """Create AWS template adapter."""
            from orb.config.managers.configuration_manager import ConfigurationManager
            from orb.domain.base.ports import LoggingPort, ProviderConfigPort
            from orb.providers.aws.infrastructure.aws_client import AWSClient

            aws_client = container_instance.get(AWSClient)
            logger_port = container_instance.get(LoggingPort)
            config_port = container_instance.get(ProviderConfigPort)
            config_mgr = container_instance.get(ConfigurationManager)

            return create_aws_template_adapter(aws_client, logger_port, config_port, config_mgr)

        # Register the adapter with DI container
        container.register_singleton(AWSTemplateAdapter, aws_template_adapter_factory)
        container.register_singleton(TemplateAdapterPort, aws_template_adapter_factory)

        if logger:
            logger.info("AWS template adapter registered successfully")

    except Exception as e:
        if logger:
            logger.warning("Failed to register AWS template adapter: %s", e, exc_info=True)


def register_aws_provider_instance(provider_instance, logger=None) -> bool:
    """Register AWS provider instance with Provider Registry."""
    try:
        if logger:
            logger.debug("Registering AWS provider instance: %s", provider_instance.name)

        from orb.providers.registry import get_provider_registry

        registry = get_provider_registry()

        # Register AWS as provider type if not already registered
        if not registry.is_provider_registered("aws"):
            registry.register_provider(
                provider_type="aws",
                strategy_factory=create_aws_strategy,
                config_factory=create_aws_config,
                resolver_factory=create_aws_resolver,
                validator_factory=create_aws_validator,
                strategy_class_loader=_load_aws_strategy_class,
                template_row_migration=migrate_legacy_on_demand_strategy,
            )

        # Register the specific provider instance
        registry.register_provider_instance(
            provider_type="aws",
            instance_name=provider_instance.name,
            strategy_factory=create_aws_strategy,
            config_factory=create_aws_config,
            resolver_factory=create_aws_resolver,
            validator_factory=create_aws_validator,
        )

        if logger:
            logger.debug(
                "Successfully registered AWS provider instance: %s", provider_instance.name
            )
        return True

    except Exception as e:
        # Extract the config snippet that was attempted so operators can diagnose
        # the failure without grepping code.
        config_data = getattr(provider_instance, "config", None) or {}
        if logger:
            logger.error(
                "Failed to register AWS provider instance '%s': %s  "
                "(config keys attempted: region=%r, profile=%r)",
                provider_instance.name,
                e,
                config_data.get("region"),
                config_data.get("profile"),
                exc_info=True,
            )
        return False


def register_aws_extensions(logger: Optional["LoggingPort"] = None) -> None:
    """Register AWS template extensions with the global registry.

    This function should be called during application startup to ensure
    AWS extensions are available for template processing.

    Args:
        logger: Optional logger for registration messages
    """
    try:
        # Idempotency guard: skip if already registered.
        if TemplateExtensionRegistry.has_extension("aws"):
            return

        # Register AWS DTO config as the typed provider_config class for TemplateDTO
        # serialisation.  AWSTemplateDTOConfig covers the fields that were previously
        # split between the top-level TemplateDTO and the opaque metadata dict.
        TemplateExtensionRegistry.register_extension("aws", AWSTemplateDTOConfig)

        if logger:
            logger.debug("AWS template extensions registered successfully")

    except Exception as e:
        error_msg = f"Failed to register AWS template extensions: {e}"
        if logger:
            logger.error(error_msg, exc_info=True)
        raise


def register_aws_template_factory(
    factory: TemplateFactory, logger: Optional["LoggingPort"] = None
) -> None:
    """Register AWS template class with the template factory.

    Args:
        factory: Template factory to register AWS template with
        logger: Optional logger for registration messages
    """
    try:
        # Try to import and register AWS template class
        try:
            from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate

            factory.register_provider_template_class("aws", AWSTemplate)

            if logger:
                logger.info("AWS template class registered with factory")

        except ImportError:
            # AWS template class doesn't exist yet, that's okay
            if logger:
                logger.debug("AWS template class not available, using core template")

    except Exception as e:
        error_msg = f"Failed to register AWS template factory: {e}"
        if logger:
            logger.error(error_msg, exc_info=True)
        # Don't raise here - factory registration is optional


def register_aws_auth_strategies(logger: "Optional[LoggingPort]" = None) -> None:
    """Register AWS authentication strategies with the auth registry.

    Registers the ``iam`` and ``cognito`` strategies so that ``AuthRegistry``
    can resolve them without server.py importing provider-specific classes.

    Args:
        logger: Optional logger for registration messages
    """
    try:
        from orb.infrastructure.auth.registry import LazyAuthStrategy, get_auth_registry

        registry = get_auth_registry()

        if not registry.is_registered("iam"):
            registry.register_strategy(
                "iam", LazyAuthStrategy("orb.providers.aws.auth.iam_strategy", "IAMAuthStrategy")
            )
            if logger:
                logger.debug("AWS IAM auth strategy registered")

        if not registry.is_registered("cognito"):
            registry.register_strategy(
                "cognito",
                LazyAuthStrategy("orb.providers.aws.auth.cognito_strategy", "CognitoAuthStrategy"),
            )
            if logger:
                logger.debug("AWS Cognito auth strategy registered")

    except ImportError as e:
        if logger:
            logger.warning("AWS auth strategies not available: %s", e)
    except Exception as e:
        if logger:
            logger.error("Failed to register AWS auth strategies: %s", e, exc_info=True)
        raise


def initialize_aws_provider(
    template_factory: Optional[TemplateFactory] = None,
    logger: Optional["LoggingPort"] = None,
) -> None:
    """Initialize AWS provider components.

    This is the main initialization function that should be called during
    application startup to set up all AWS provider components.

    Performs each satellite registration step directly so that this module
    does not need to import :mod:`orb.providers.aws.provider_plugin`, keeping
    the dependency graph one-directional (provider_plugin → registration).

    Args:
        template_factory: Optional template factory to register AWS components with
        logger: Optional logger for initialization messages
    """
    from orb.providers.aws.configuration.config import AWSProviderConfig
    from orb.providers.base.registration import (
        ProviderRegistrationSpec,
        register_provider_complete,
    )

    def _register_auth(log: Optional["LoggingPort"]) -> None:
        register_aws_auth_strategies(log)

    def _register_storage(log: Optional["LoggingPort"]) -> None:
        from orb.providers.aws.resilience.retry_classifier import register_aws_retry_classifier

        register_aws_retry_classifier()
        try:
            from orb.infrastructure.storage.registry import get_storage_registry
            from orb.providers.aws.storage.registration import (
                register_aurora_storage,
                register_dynamodb_storage,
            )

            _storage_registry = get_storage_registry()
            if not _storage_registry.is_registered("dynamodb"):
                register_dynamodb_storage(_storage_registry, log)
            if not _storage_registry.is_registered("aurora"):
                register_aurora_storage(_storage_registry, log)
        except ImportError:
            # Storage backend extras not installed; skip DynamoDB/Aurora registration silently.
            pass

    # Resolve the optional CLI-spec, field-mapping and defaults-loader instances
    # under their own import guards so a missing extra module leaves the
    # corresponding spec field ``None`` (register_provider_complete then skips
    # that step) rather than aborting the whole registration.
    cli_spec_instance: Optional[Any] = None
    try:
        from orb.providers.aws.cli.aws_cli_spec import AWSCLISpec

        cli_spec_instance = AWSCLISpec()
    except ImportError:
        # Optional CLI-spec module is not installed; leaving the instance None
        # is acceptable — registration skips the CLI-spec step.
        pass

    field_mapping_instance: Optional[Any] = None
    try:
        from orb.providers.aws.scheduler.hostfactory_field_mapping import AWSFieldMapping

        field_mapping_instance = AWSFieldMapping()
    except ImportError:
        # Optional field-mapping module is not installed; leaving the instance
        # None is acceptable — registration skips the field-mapping step.
        pass

    defaults_loader_instance: Optional[Any] = None
    try:
        from orb.providers.aws.defaults_loader import AWSDefaultsLoader

        defaults_loader_instance = AWSDefaultsLoader()
    except ImportError:
        # Optional defaults-loader module is not installed; leaving the instance
        # None is acceptable — registration skips the defaults-loader step.
        pass

    # AWSTemplate is resolved under a guard; register_provider_complete only
    # runs the template-class step when both the class and the factory are set.
    template_class: Optional[type] = None
    try:
        from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate

        template_class = AWSTemplate
    except ImportError:
        # Optional template-aggregate module is not installed; leaving the class
        # None is acceptable — registration skips the template-class step.
        pass

    # The eight guarded registration steps run in canonical order inside
    # register_provider_complete (settings, DTO ext, auth, template class,
    # CLI spec, field mapping, defaults loader, storage) with the shared
    # idempotency guard against ``_initialized_providers``.
    spec = ProviderRegistrationSpec(
        provider_name="aws",
        settings_class=AWSProviderConfig,
        dto_config_class=AWSTemplateDTOConfig,
        register_auth=_register_auth,
        template_class=template_class,
        template_factory=template_factory,
        cli_spec_instance=cli_spec_instance,
        field_mapping_instance=field_mapping_instance,
        defaults_loader_instance=defaults_loader_instance,
        extra_init=_register_storage,
    )
    register_provider_complete(spec, logger)


def is_aws_provider_registered() -> bool:
    """Check if AWS provider is correctly registered.

    Returns:
        True if AWS extensions are registered
    """
    return TemplateExtensionRegistry.has_extension("aws")


def register_aws_services_with_di(container) -> None:
    """Register AWS utility services with DI container (not provider instances)."""
    from orb.domain.base.ports import LoggingPort

    logger = container.get(LoggingPort)

    try:
        # Register AMICacheService + ImageResolver (AWS-backed).
        # Guarded so that a second call (e.g. during tests) is a no-op.
        from orb.domain.template.image_resolver import ImageResolver
        from orb.infrastructure.caching.ami_cache_service import AMICacheService
        from orb.providers.aws.domain.services.ami_resolver import AWSAMIResolver

        if not container.is_registered(AMICacheService):
            container.register_singleton(AMICacheService, lambda _c: AMICacheService())
        if not container.is_registered(ImageResolver):
            container.register_singleton(
                ImageResolver,
                lambda c: AWSAMIResolver(cache_service=c.get(AMICacheService)),
            )

        # Register AWS Template Adapter
        from orb.domain.base.ports.template_adapter_port import TemplateAdapterPort
        from orb.providers.aws.infrastructure.adapters.template_adapter import AWSTemplateAdapter

        def create_aws_template_adapter(c):
            from orb.infrastructure.template.configuration_manager import (
                TemplateConfigurationManager,
            )
            from orb.providers.aws.infrastructure.aws_client import AWSClient

            template_config_manager = c.get(TemplateConfigurationManager)
            aws_client = c.get(AWSClient)
            logger_port = c.get(LoggingPort)

            return AWSTemplateAdapter(template_config_manager, aws_client, logger_port)

        container.register_singleton(TemplateAdapterPort, create_aws_template_adapter)
        logger.debug("AWS Template Adapter registered with DI container")

        # Register the AWS template example generator into the per-provider registry.
        # The handler factory is constructed with no AWS client because
        # generate_example_templates only calls handler classmethods — no live
        # AWS connection is needed.
        from orb.infrastructure.registry.template_example_generator_registry import (
            TemplateExampleGeneratorRegistry,
        )
        from orb.providers.aws.adapters.template_example_generator_adapter import (
            AWSTemplateExampleGeneratorAdapter,
        )
        from orb.providers.aws.infrastructure.aws_handler_factory import AWSHandlerFactory

        aws_handler_factory = AWSHandlerFactory(aws_client=None, logger=logger)  # type: ignore[arg-type]  # __init__ declares aws_client as AWSClient; the value passed is None
        TemplateExampleGeneratorRegistry.register(
            "aws", AWSTemplateExampleGeneratorAdapter(aws_handler_factory=aws_handler_factory)
        )
        logger.debug(
            "AWS TemplateExampleGeneratorAdapter registered in TemplateExampleGeneratorRegistry"
        )

        logger.debug("AWS utility services registered with DI container")

    except Exception as e:
        logger.warning(
            "Failed to register AWS utility services with DI container: %s", e, exc_info=True
        )


# ---------------------------------------------------------------------------
# Entry-point plugin hook — invoked by ``orb.providers`` entry-point group.
# ---------------------------------------------------------------------------

_REGISTERED_PROVIDERS: list[str] = []
"""Module-level sentinel used by ``register_aws_plugin`` to prevent double-registration.

Populated (value ``"aws"`` appended) on the first successful call so that
re-importing this module or calling the hook a second time is a safe no-op.
"""


def register_aws_plugin() -> None:
    """Entry-point hook for the ``orb.providers`` entry-point group.

    Zero-argument, idempotent.  Backwards-compatible wrapper that calls
    :func:`register_aws_provider` directly, keeping the dependency graph
    one-directional (provider_plugin → registration) with no reverse import.

    Preserved for backwards-compatibility with any external caller that imports
    this function directly.  New code should prefer
    ``AWSPlugin.register_plugin()``.
    """
    if "aws" in _REGISTERED_PROVIDERS:
        return
    register_aws_provider()
    _REGISTERED_PROVIDERS.append("aws")
