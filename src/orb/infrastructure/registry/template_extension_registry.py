"""Template extension registry for provider-specific extensions."""

from typing import Any, Optional

from pydantic import BaseModel

from orb.domain.template.extensions import TemplateExtension


class TemplateExtensionRegistry:
    """Registry for provider-specific template extensions.

    This registry follows the Open/Closed Principle - it's open for extension
    (new providers can be added) but closed for modification (existing code
    doesn't need to change when new providers are added).
    """

    _extensions: dict[str, type[BaseModel]] = {}
    _extension_instances: dict[str, TemplateExtension] = {}

    @classmethod
    def register_extension(cls, provider_type: str, extension_class: type[BaseModel]) -> None:
        """Register a provider-specific extension configuration class.

        Args:
            provider_type: The provider type (e.g., 'aws', 'provider1', 'provider2')
            extension_class: The Pydantic model class for the extension configuration
        """
        if not issubclass(extension_class, BaseModel):
            raise ValueError(f"Extension class must be a Pydantic BaseModel, got {extension_class}")

        cls._extensions[provider_type] = extension_class

    @classmethod
    def register_extension_instance(
        cls, provider_type: str, extension_instance: TemplateExtension
    ) -> None:
        """Register a provider-specific extension instance.

        Args:
            provider_type: The provider type (e.g., 'aws', 'provider1', 'provider2')
            extension_instance: The extension instance implementing TemplateExtension
        """
        if not isinstance(extension_instance, TemplateExtension):
            raise ValueError(
                f"Extension instance must implement TemplateExtension, got {type(extension_instance)}"
            )

        cls._extension_instances[provider_type] = extension_instance

    @classmethod
    def get_or_none(cls, provider_type: str) -> Optional[type[BaseModel]]:
        """Return the extension *class* for *provider_type*, or ``None`` if not registered.

        Explicit optional lookup used by the provider-completeness assertion and
        any other caller that documents "no extension is acceptable".  Delegates
        to :meth:`get_extension_class`.
        """
        return cls.get_extension_class(provider_type)

    @classmethod
    def get_extension_class(cls, provider_type: str) -> Optional[type[BaseModel]]:
        """Get extension configuration class for a provider.

        Args:
            provider_type: The provider type to get extension class for

        Returns:
            The extension configuration class or None if not registered
        """
        return cls._extensions.get(provider_type)

    @classmethod
    def get_extension_instance(cls, provider_type: str) -> Optional[TemplateExtension]:
        """Get extension instance for a provider.

        Args:
            provider_type: The provider type to get extension instance for

        Returns:
            The extension instance or None if not registered
        """
        return cls._extension_instances.get(provider_type)

    @classmethod
    def has_extension(cls, provider_type: str) -> bool:
        """Check if a provider has registered extensions.

        Args:
            provider_type: The provider type to check

        Returns:
            True if the provider has registered extensions
        """
        return provider_type in cls._extensions or provider_type in cls._extension_instances

    @classmethod
    def get_supported_providers(cls) -> list[str]:
        """Get list of providers with registered extensions.

        Returns:
            List of provider types that have registered extensions
        """
        all_providers = set(cls._extensions.keys()) | set(cls._extension_instances.keys())
        return list(all_providers)

    @classmethod
    def create_extension_config(
        cls, provider_type: str, config_data: dict[str, Any]
    ) -> Optional[BaseModel]:
        """Create an extension configuration instance for a provider.

        Args:
            provider_type: The provider type
            config_data: The configuration data to create the extension with

        Returns:
            The created extension configuration instance or None if provider not registered
        """
        extension_class = cls.get_extension_class(provider_type)
        if extension_class:
            return extension_class(**config_data)
        return None

    @classmethod
    def get_extension_defaults(
        cls, provider_type: str, config_data: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """Get template defaults from provider extension.

        Args:
            provider_type: The provider type
            config_data: Optional configuration data to create extension with

        Returns:
            Dictionary of template defaults from the extension
        """
        # Try extension instance first
        extension_instance = cls.get_extension_instance(provider_type)
        if extension_instance:
            return extension_instance.to_template_defaults()

        # Try creating from extension class
        if config_data:
            extension_config = cls.create_extension_config(provider_type, config_data)
            if extension_config and hasattr(extension_config, "to_template_defaults"):
                return extension_config.to_template_defaults()  # type: ignore[attr-defined]  # to_template_defaults is not declared on BaseModel; it exists on the runtime object

        return {}

    @classmethod
    def clear_registry(cls) -> None:
        """Clear all registered extensions (mainly for testing)."""
        cls._extensions.clear()
        cls._extension_instances.clear()


class TemplateExtensionRegistryAdapter:
    """Instance adapter that satisfies ``TemplateExtensionRegistryPort``.

    Delegates every call to the ``TemplateExtensionRegistry`` classmethods so
    that callers in the application layer receive an ordinary injected object
    rather than reaching for the global registry directly.
    """

    def get_extension_defaults(
        self, provider_type: str, config_data: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """Delegate to ``TemplateExtensionRegistry.get_extension_defaults``."""
        return TemplateExtensionRegistry.get_extension_defaults(provider_type, config_data)

    def get_extension_class(self, provider_type: str) -> Optional[type[BaseModel]]:
        """Delegate to ``TemplateExtensionRegistry.get_extension_class``."""
        return TemplateExtensionRegistry.get_extension_class(provider_type)


# Convenience functions for common operations
def register_provider_extension(provider_type: str, extension_class: type[BaseModel]) -> None:
    """Register a provider extension."""
    TemplateExtensionRegistry.register_extension(provider_type, extension_class)


def get_provider_extension_defaults(
    provider_type: str, config_data: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Get provider extension defaults."""
    return TemplateExtensionRegistry.get_extension_defaults(provider_type, config_data)


def has_provider_extension(provider_type: str) -> bool:
    """Check if provider has extensions."""
    return TemplateExtensionRegistry.has_extension(provider_type)
