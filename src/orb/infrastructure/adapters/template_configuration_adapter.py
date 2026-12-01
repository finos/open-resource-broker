"""Template configuration adapter implementing TemplateConfigurationPort."""

from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.base.ports.template_configuration_port import TemplateConfigurationPort
from orb.domain.template.rejection import TemplateRejection
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager
from orb.infrastructure.template.dtos import TemplateDTO
from orb.infrastructure.template.provider_rules import ProviderTemplateRules

# Use TYPE_CHECKING to avoid direct domain import
if TYPE_CHECKING:
    pass


class TemplateConfigurationAdapter(TemplateConfigurationPort):
    """Adapter implementing TemplateConfigurationPort using centralized template configuration manager."""

    def __init__(self, template_manager: TemplateConfigurationManager, logger: LoggingPort) -> None:
        """
        Initialize adapter with template configuration manager and logger.

        Args:
            template_manager: Template configuration manager
            logger: Logging port for structured logging
        """
        self._template_manager = template_manager
        self._logger = logger

    def get_template_manager(self) -> Any:
        """Get template configuration manager."""
        return self._template_manager

    async def load_templates(
        self, provider_override: Optional[str] = None, force_refresh: bool = False
    ) -> list[Any]:
        """Load all templates from configuration (from the sources when ``force_refresh``)."""
        return await self._template_manager.load_templates(
            force_refresh=force_refresh, provider_override=provider_override
        )

    def get_template_config(self, template_id: str) -> Optional[dict[str, Any]]:
        """Get configuration for specific template."""
        template = self._template_manager.get_template(template_id)
        if template:
            return template.model_dump()
        return None

    def validate_template_config(self, config: dict[str, Any]) -> list[str]:
        """Validate template configuration and return errors."""
        errors = []

        # Basic validation
        template_id = config.get("templateId") or config.get("template_id")
        if not template_id:
            errors.append("Template ID is required")

        provider_api = config.get("providerApi") or config.get("provider_api")
        rules = self._provider_rules()
        declared_type = rules.declared_type(config)
        # provider_api is required for non-k8s providers.  For k8s the
        # runtime defaults provider_api to "Pod" when it is absent, so a
        # missing provider_api is not an error on that path.  This check keeps
        # the stamped-type-or-API-map expression: resolving the type from the
        # provider configuration below must not loosen it.
        if not provider_api and declared_type != "k8s":
            errors.append("Provider API is required")

        image_id = config.get("machine_image") or config.get("imageId") or config.get("image_id")
        if not image_id:
            errors.append("Image ID is required")

        # Delegate to the active provider's registered validator so
        # provider-specific rules apply (e.g. the k8s validator rejects an
        # unknown provider_api, a bad namespace, or a per-kind-invalid restart
        # policy).  The provider validator coerces the row to its own typed
        # template internally, so this infrastructure adapter imports no
        # provider package.  Azure and GCP rows are first normalised to the
        # internal field names, since their templates reject unknown keys.  When no
        # provider validator is available the generic checks are the verdict.
        try:
            resolved_type = rules.resolve_type(config, allow_single_instance=True)
            if not resolved_type:
                self._logger.warning(
                    "Provider type not resolved for template %s; provider rules not applied",
                    template_id,
                )
            errors.extend(
                rules.errors(config, allow_single_instance=True, resolved_type=resolved_type)
            )
        except Exception as e:
            self._logger.warning("Template validation failed: %s", e)
            errors.append(f"Template validation error: {e!s}")

        # Build the provider template, as loading does, so a value the provider
        # template rejects is reported here rather than only at load.
        if config.get("template_id"):
            # Unchanged by configuration-based resolution: it reads the declared type.
            conversion_error = self._template_conversion_error(declared_type, config)
            if conversion_error:
                errors.append(conversion_error)

        # De-duplicate while preserving order (generic + provider checks may
        # both flag e.g. a missing image).
        return list(dict.fromkeys(errors))

    def _provider_rules(self) -> ProviderTemplateRules:
        """Provider rules over the manager's registry and configuration."""
        return ProviderTemplateRules(
            getattr(self._template_manager, "_registry", None),
            getattr(self._template_manager, "config_manager", None),
            self._logger,
        )

    def _template_conversion_error(self, provider_type: Any, config: dict[str, Any]) -> str:
        """Return why the provider template cannot be built from *config*, or ''."""
        factory = getattr(self._template_manager, "template_factory", None)
        if factory is None or not hasattr(factory, "create_template"):
            return ""
        try:
            factory.create_template(config, str(provider_type) if provider_type else None)
        except Exception as e:
            return f"Invalid template configuration: {e}"
        return ""

    # Additional convenience methods for application layer

    async def get_template_by_id(self, template_id: str) -> Optional[TemplateDTO]:
        """
        Get template by ID as TemplateDTO.

        Args:
            template_id: Template identifier

        Returns:
            TemplateDTO or None
        """
        return await self._template_manager.get_template_by_id(template_id)

    async def get_template_rejection(self, template_id: str) -> Optional[TemplateRejection]:
        """Return why *template_id* was skipped at load, or None."""
        return await self._template_manager.get_template_rejection(template_id)

    async def get_templates_by_provider(self, provider_api: str) -> list[TemplateDTO]:
        """
        Get templates by provider API as TemplateDTO objects.

        Args:
            provider_api: Provider API identifier

        Returns:
            List of TemplateDTO objects
        """
        all_templates = self._template_manager.get_all_templates_sync()
        return [t for t in all_templates if getattr(t, "provider_api", None) == provider_api]

    def clear_cache(self) -> None:
        """Clear template cache."""
        if hasattr(self._template_manager, "clear_cache"):
            self._template_manager.clear_cache()
            self._logger.debug("Cleared template cache via adapter")

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        return {"cache_type": "unknown", "cache_size": 0}


# Factory function for dependency injection
def create_template_configuration_adapter(
    template_manager: TemplateConfigurationManager, logger: Optional[LoggingPort] = None
) -> "TemplateConfigurationAdapter":
    """
    Create TemplateConfigurationAdapter.

    Args:
        template_manager: Template configuration manager
        logger: Optional logger

    Returns:
        TemplateConfigurationAdapter instance
    """
    if logger is None:
        from orb.infrastructure.adapters.logging_adapter import LoggingAdapter

        logger = LoggingAdapter(__name__)
    return TemplateConfigurationAdapter(template_manager, logger)
