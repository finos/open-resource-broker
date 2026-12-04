"""AWS Handler Registry Service - Manages AWS handlers and their configurations."""

from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports import LoggingPort

if TYPE_CHECKING:
    from orb.providers.aws.infrastructure.aws_handler_factory import AWSHandlerFactory
    from orb.providers.aws.infrastructure.handlers.base_handler import AWSHandler


class PluginHandlerMixin:
    """Plugin handler registration for the AWS strategy (same contract as K8s)."""

    _handler_registry: Optional["AWSHandlerRegistry"]

    @property
    def _extra_handler_classes(self) -> dict[str, type]:
        """Per-instance plugin map, shared by reference with the factory and registry."""
        return self.__dict__.setdefault("_plugin_handler_classes", {})

    def register_handler(self, provider_api: str, handler_class: type) -> None:
        """Register a plugin handler class for a ``provider_api`` key.

        The factory instantiates the class with the kwargs ``aws_client``,
        ``logger``, ``aws_ops``, ``launch_template_manager``, ``machine_adapter``,
        ``config_port`` and ``provider_name``; subclass ``AWSHandler`` to accept them.

        Registration is per strategy instance. Registering the same class again
        is a no-op. A plugin key is served by handler lookup and resource-instance
        discovery; it is not gated by provider handler config and is not used for
        provisioning.

        Raises:
            ValueError: empty or non-string key, a built-in API name or alias, or
                a different class already registered under the key.
        """
        from orb.providers.aws.domain.template.value_objects import ProviderApi

        if not isinstance(provider_api, str) or not provider_api:
            raise ValueError(f"provider_api must be a non-empty string, got {provider_api!r}")
        built_in = {api.value for api in ProviderApi}
        if provider_api in built_in or self.resolve_api_alias(provider_api) in built_in:  # type: ignore[attr-defined]  # resolve_api_alias is declared on the strategy that mixes this class in, not on PluginHandlerMixin
            raise ValueError(
                f"provider_api {provider_api!r} is a built-in AWS API; cannot override."
            )
        existing = self._extra_handler_classes.get(provider_api)
        if existing is not None and existing is not handler_class:
            raise ValueError(
                f"provider_api {provider_api!r} is already registered to a "
                f"different handler class ({existing!r}); refusing to overwrite."
            )
        self._extra_handler_classes[provider_api] = handler_class

    def unregister_handler(self, provider_api: str) -> None:
        """Remove a plugin handler and its cached instances (tests, plugin reload)."""
        self._extra_handler_classes.pop(provider_api, None)
        if self._handler_registry:
            self._handler_registry.forget_handler(provider_api)


class AWSHandlerRegistry:
    """Service for managing AWS handlers and their configurations."""

    def __init__(
        self,
        handler_factory: "AWSHandlerFactory",
        provider_instance_config: Optional[Any],
        provider_defaults: Optional[Any],
        logger: LoggingPort,
        extra_handler_classes: Optional[dict[str, type]] = None,
    ):
        self._handler_factory = handler_factory
        self._provider_instance_config = provider_instance_config
        self._provider_defaults = provider_defaults
        self._logger = logger
        self._handler_cache = {}
        # Plugin keys: shared by reference with the strategy and factory.
        self._extra_handler_classes = {} if extra_handler_classes is None else extra_handler_classes

    def forget_handler(self, handler_type: str) -> None:
        """Drop cached instances for a key so a re-registered class is rebuilt."""
        self._handler_cache.pop(handler_type, None)
        self._handler_factory.forget_handler(handler_type)

    def get_handler(self, handler_type: str) -> Optional["AWSHandler"]:
        """Get handler instance for the specified type."""
        if not self._handler_factory:
            self._logger.warning("No handler factory available")
            return None

        # Registered plugin keys are not gated by effective config (as in K8s);
        # built-in keys still are.
        effective_configs = self.get_effective_handler_configs()
        if (
            handler_type not in effective_configs
            and handler_type not in self._extra_handler_classes
        ):
            self._logger.warning("Handler %s not available in configuration", handler_type)
            return None

        # Use cached handler if available
        if handler_type in self._handler_cache:
            return self._handler_cache[handler_type]

        try:
            handler = self._handler_factory.create_handler(handler_type)
            self._handler_cache[handler_type] = handler
            return handler
        except Exception as e:
            self._logger.error("Failed to create handler %s: %s", handler_type, e)
            return None

    def get_available_handlers(self) -> dict[str, Any]:
        """Get all available handler instances."""
        effective_configs = self.get_effective_handler_configs()
        handlers = {}

        for handler_type in effective_configs:
            handler = self.get_handler(handler_type)
            if handler:
                handlers[handler_type] = handler

        return handlers

    def get_effective_handler_configs(self) -> dict[str, Any]:
        """Get effective handler configurations from provider instance config."""
        if self._provider_instance_config and hasattr(
            self._provider_instance_config, "get_effective_handlers"
        ):
            try:
                result = self._provider_instance_config.get_effective_handlers(
                    self._provider_defaults
                )
                if isinstance(result, dict):
                    return result
                else:
                    self._logger.warning(
                        "get_effective_handlers returned %s instead of dict", type(result)
                    )
            except Exception as e:
                self._logger.warning("Failed to get effective handlers from config: %s", e)

        # Fallback: all available handlers with proper config
        from orb.providers.aws.domain.template.value_objects import ProviderApi

        return {api.value: {"enabled": True} for api in ProviderApi}

    def get_supported_apis(self) -> list[str]:
        """Get list of supported API types."""
        return list(self.get_effective_handler_configs().keys())

    def clear_cache(self) -> None:
        """Clear the handler cache."""
        self._handler_cache.clear()
