"""Template factory for creating provider-specific templates with extensions."""

from abc import ABC, abstractmethod
from typing import Any, Optional, Protocol

from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.template.template_aggregate import _DEPRECATED_ALIASES, Template


class TemplateFactoryPort(Protocol):
    """Port for template factory following DIP."""

    def create_template(
        self, template_data: dict[str, Any], provider_type: Optional[str] = None
    ) -> Template:  # type: ignore[return]  # protocol stub: body intentionally empty
        """Create appropriate template type based on provider."""
        pass

    def supports_provider(self, provider_type: str) -> bool:  # type: ignore[return]  # protocol stub: body intentionally empty
        """Check if factory supports a provider type."""
        pass

    def get_registered_template_classes(self) -> dict[str, type]:  # type: ignore[return]  # protocol stub: body intentionally empty
        """Return the provider-type -> template class map known to the factory."""
        pass


class BaseTemplateFactory(ABC):
    """Abstract base template factory."""

    @abstractmethod
    def create_template(
        self, template_data: dict[str, Any], provider_type: Optional[str] = None
    ) -> Template:
        """Create appropriate template type based on provider."""

    @abstractmethod
    def supports_provider(self, provider_type: str) -> bool:
        """Check if factory supports a provider type."""


class TemplateFactory(BaseTemplateFactory):
    """Factory for creating provider-specific templates with extensions.

    This factory follows the Factory Pattern and integrates with the template
    extension registry to create appropriate template types based on provider.
    It follows SOLID principles:
    - SRP: Single responsibility of creating templates
    - OCP: Open for extension (new providers), closed for modification
    - DIP: Depends on abstractions (ports) not concretions
    """

    def __init__(
        self,
        extension_registry: Optional[Any] = None,
        logger: Optional[LoggingPort] = None,
    ) -> None:
        """Initialize template factory.

        Args:
            extension_registry: Registry for provider extensions (injected by infrastructure layer)
            logger: Logger port for logging factory operations
        """
        self._extension_registry = extension_registry
        self._logger = logger

        # Registry of provider-specific template classes
        self._provider_template_classes: dict[str, type] = {}

    def register_provider_template_class(self, provider_type: str, template_class: type) -> None:
        """Register a provider-specific template class.

        Args:
            provider_type: The provider type (e.g., 'aws', 'provider1', 'provider2')
            template_class: The template class for this provider
        """
        if not issubclass(template_class, Template):
            raise ValueError(f"Template class must inherit from Template, got {template_class}")

        self._provider_template_classes[provider_type] = template_class

        if self._logger:
            self._logger.debug("Registered template class for provider: %s", provider_type)

    def create_template(
        self, template_data: dict[str, Any], provider_type: Optional[str] = None
    ) -> Template:
        """Create appropriate template type based on provider.

        Args:
            template_data: Template configuration data
            provider_type: Provider type to create template for

        Returns:
            Template instance (provider-specific if available, otherwise core Template)
        """
        # Determine provider type if not provided
        if not provider_type:
            provider_type = self._determine_provider_type(template_data)

        # Log template creation
        if self._logger:
            self._logger.debug("Creating template for provider: %s", provider_type)

        # Create provider-specific template if available
        if provider_type and provider_type in self._provider_template_classes:
            try:
                template_class = self._provider_template_classes[provider_type]
                # A deprecated alias next to its canonical key is a duplicate; strict
                # provider templates reject it as an extra input.
                template_data = {
                    k: v
                    for k, v in template_data.items()
                    if not (k in _DEPRECATED_ALIASES and _DEPRECATED_ALIASES[k] in template_data)
                }
                template = template_class(**template_data)

                if self._logger:
                    self._logger.debug(
                        "Created %s template: %s", provider_type, template.template_id
                    )

                return template
            except Exception as e:
                # A template its provider rejects is invalid; it is not
                # downgraded to a core template that skips those checks.
                if self._logger:
                    self._logger.error("Failed to create %s template: %s", provider_type, e)
                raise

        # No provider-specific class: build a core template
        try:
            template = Template(**template_data)

            if self._logger:
                self._logger.debug("Created core template: %s", template.template_id)

            return template
        except Exception as e:
            if self._logger:
                self._logger.error("Failed to create core template: %s", e)
            raise

    def supports_provider(self, provider_type: str) -> bool:
        """Check if factory supports a provider type.

        Args:
            provider_type: The provider type to check

        Returns:
            True if the provider is supported (has registered template class)
        """
        return provider_type in self._provider_template_classes

    def get_supported_providers(self) -> list[str]:
        """Get list of supported provider types.

        Returns:
            List of provider types that have registered template classes
        """
        return list(self._provider_template_classes.keys())

    def get_registered_template_classes(self) -> dict[str, type]:
        """Return the provider-type -> template class map known to the factory.

        Consumed by the template-defaults merge so it can derive alias groups
        from concrete provider template subclasses (which declare top-level
        ``AliasChoices`` fields the base ``Template`` does not).
        """
        return dict(self._provider_template_classes)

    def _determine_provider_type(self, template_data: dict[str, Any]) -> Optional[str]:
        """Determine provider type from template data.

        Args:
            template_data: Template configuration data

        Returns:
            Provider type if determinable, None otherwise
        """
        # Check explicit provider_type field
        if "provider_type" in template_data:
            return template_data["provider_type"]

        # Check provider_name field and extract type
        if "provider_name" in template_data:
            provider_name = template_data["provider_name"]
            if isinstance(provider_name, str) and "-" in provider_name:
                return provider_name.split("-")[0]

        return None

    def create_template_with_extensions(
        self,
        template_data: dict[str, Any],
        provider_type: Optional[str] = None,
        extension_data: Optional[dict[str, Any]] = None,
    ) -> Template:
        """Create template with provider extensions applied.

        Args:
            template_data: Core template configuration data
            provider_type: Provider type to create template for
            extension_data: Additional extension configuration data

        Returns:
            Template instance with extensions applied
        """
        # Merge extension data if provided
        if extension_data:
            merged_data = {**template_data, **extension_data}
        else:
            merged_data = template_data.copy()

        # Apply extension defaults from registry
        if (
            provider_type
            and self._extension_registry is not None
            and self._extension_registry.has_extension(provider_type)
        ):
            extension_defaults = self._extension_registry.get_extension_defaults(
                provider_type, extension_data
            )
            # Extension defaults have lower priority than explicit template data
            merged_data = {**extension_defaults, **merged_data}

        return self.create_template(merged_data, provider_type)
