"""Template Configuration Manager

Orchestrates template services while delegating to scheduler strategies.
Provides focused orchestration logic for template operations.

Architecture Principles:
- Delegates file operations to scheduler strategies
- Uses dedicated services for caching and storage
- Maintains clean separation of concerns
- Preserves existing public interface
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from orb.application.ports.scheduler_port import SchedulerPort
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.domain.base.exceptions import (
    ConfigurationError,
    EntityNotFoundError,
)
from orb.domain.base.ports.event_publisher_port import EventPublisherPort
from orb.domain.base.ports.logging_port import LoggingPort
from orb.domain.template.exceptions import TemplateValidationError
from orb.domain.template.rejection import TemplateRejection
from orb.infrastructure.di.injectable import injectable

from .dtos import TemplateDTO
from .factories import TemplateDTOFactory
from .provider_rules import ProviderTemplateRules, rejection_reason
from .row_loader import load_rows
from .services.template_storage_service import TemplateStorageService
from .template_cache_service import TemplateCacheService, create_template_cache_service

if TYPE_CHECKING:
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.application.services.template_defaults_service import TemplateDefaultsService
    from orb.domain.template.factory import TemplateFactoryPort


class TemplateConfigurationError(ConfigurationError):
    """Base exception for template configuration errors."""


class TemplateNotFoundError(EntityNotFoundError):
    """Exception raised when a template is not found."""


@dataclass
class TemplateFileMetadata:
    """Metadata for template files."""

    path: Path
    provider: str
    file_type: str
    priority: int
    last_modified: datetime


@injectable
class TemplateConfigurationManager:
    """
    Template Configuration Manager.

    This class orchestrates template operations by delegating to:
    - Scheduler strategies for file operations and field mapping
    - Cache service for performance optimization
    - Persistence service for CRUD operations
    - Template defaults service for hierarchical configuration

    Responsibilities:
    - Orchestrate template loading via scheduler strategy
    - Coordinate caching and storage services
    - Provide integrated template access interface
    - Handle template validation and events
    """

    def __init__(
        self,
        config_manager: ConfigurationManager,
        scheduler_strategy: SchedulerPort,
        logger: LoggingPort,
        cache_service: Optional[TemplateCacheService] = None,
        storage_service: Optional[TemplateStorageService] = None,
        event_publisher: Optional[EventPublisherPort] = None,
        template_defaults_service: Optional["TemplateDefaultsService"] = None,
        provider_registry_service: Optional["ProviderRegistryService"] = None,
        template_factory: Optional["TemplateFactoryPort"] = None,
        registry: Optional[Any] = None,
    ) -> None:
        """
        Initialize the template configuration manager.

        Args:
            config_manager: Configuration manager for paths and settings
            scheduler_strategy: Strategy for file operations and field mapping
            logger: Logger for operations and debugging
            cache_service: Optional cache service (creates default if None)
            storage_service: Optional storage service (creates default if None)
            event_publisher: Optional event publisher for domain events
            template_defaults_service: Optional service for template defaults
            provider_registry_service: Optional provider registry service for provider operations
            template_factory: Optional factory for creating provider-specific templates
            registry: Optional provider registry port for template validation
        """
        self.config_manager = config_manager
        self.scheduler_strategy = scheduler_strategy
        self.logger = logger
        self.event_publisher = event_publisher
        self.template_defaults_service = template_defaults_service
        self.provider_registry_service = provider_registry_service
        self._registry = registry
        if template_factory is None:
            from orb.domain.template.factory import TemplateFactory

            template_factory = TemplateFactory()
        self.template_factory = template_factory

        # Templates the last load skipped, by id. Replaced on every load.
        self._rejections: dict[str, TemplateRejection] = {}

        # Initialize services
        self.cache_service = cache_service or create_template_cache_service("ttl", logger)
        self.storage_service = storage_service or TemplateStorageService(
            scheduler_strategy, logger, event_publisher
        )

        self.logger.info("Template configuration manager initialized")

    async def load_templates(
        self, force_refresh: bool = False, provider_override: Optional[str] = None
    ) -> list[TemplateDTO]:
        """
        Load all templates using cache service and scheduler strategy.

        Args:
            force_refresh: Force reload even if cached
            provider_override: Load templates for this provider instead of the
                active one. These loads bypass the cache, so they never replace
                the cached templates for the active provider.

        Returns:
            List of TemplateDTO objects
        """
        if force_refresh:
            self.cache_service.invalidate()

        if provider_override:
            return await self._load_templates_from_scheduler(provider_override)

        return await self.cache_service.get_or_load(self._load_templates_from_scheduler)

    async def _load_templates_from_scheduler(
        self, provider_override: Optional[str] = None
    ) -> list[TemplateDTO]:
        """Load templates using scheduler strategy with batch AMI resolution.

        A templates file that cannot be read or parsed raises
        ``TemplateConfigurationError``; a single template that cannot be
        converted is logged and skipped.
        """
        # Get template file paths and load raw rows off the event loop so
        # scheduler-strategy active-provider lookups (which probe health on a
        # cold cache under HEALTH_BASED) and file reads never block asyncio.
        template_paths = await asyncio.to_thread(self.scheduler_strategy.get_template_paths)
        if not template_paths:
            self.logger.warning("No template paths available from scheduler strategy")
            return []

        all_template_dicts, file_types = await asyncio.to_thread(
            load_rows, self.scheduler_strategy, template_paths, provider_override
        )

        # Drop templates whose declared provider_type is not in the active set.
        # This prevents inactive-provider templates loaded from a shared
        # templates.json from appearing in the listing.
        all_template_dicts = self._filter_templates_by_active_providers(
            all_template_dicts, provider_override
        )

        # Apply batch image resolution before converting to DTOs
        resolved_template_dicts = await self._batch_resolve_images(all_template_dicts)

        # Apply deduplication to remove duplicate templates
        resolved_template_dicts = self._deduplicate_template_dicts(resolved_template_dicts)

        all_templates = self._convert_template_dicts(
            resolved_template_dicts,
            record_rejections=provider_override is None,
            file_types=file_types,
        )
        self.logger.debug("Loaded %s templates from scheduler strategy", len(all_templates))
        return all_templates

    def _convert_template_dicts(
        self,
        template_dicts: list[dict[str, Any]],
        record_rejections: bool = True,
        file_types: Optional[dict[str, str]] = None,
    ) -> list[TemplateDTO]:
        """Convert template dicts to DTOs, logging and skipping any that fail.

        Each skipped template is recorded as a ``TemplateRejection`` so lookups
        can report why it is missing. ``file_types`` maps a template id to the
        provider type of its file. Only the load behind the cached active
        templates replaces the recorded rejections.
        """
        all_templates = []
        rejections: dict[str, TemplateRejection] = {}
        rules = ProviderTemplateRules(
            getattr(self, "_registry", None), self.config_manager, self.logger
        )
        validators: dict[Any, Any] = {}
        for template_dict in template_dicts:
            try:
                dto = self._convert_dict_to_template_dto(template_dict)
                row_id = str(template_dict.get("template_id") or template_dict.get("templateId"))
                file_type = (file_types or {}).get(row_id)
                rule_errors = rules.load_errors(template_dict, validators, file_type)
                if rule_errors:
                    raise TemplateValidationError("; ".join(rule_errors))
                for warning in rules.load_warnings(template_dict, validators, file_type):
                    self.logger.warning(
                        "Template %s names no provider type or API and fails provider rules: "
                        "%s (this will be rejected in a future release)",
                        row_id,
                        warning,
                    )
                all_templates.append(dto)
            except Exception as e:
                template_id = (
                    template_dict.get("template_id") or template_dict.get("templateId")
                    if isinstance(template_dict, dict)
                    else None
                )
                self.logger.error(
                    "Skipping template %s: cannot convert it to a template: %s",
                    template_id or "unknown",
                    e,
                )
                if template_id:
                    rejections[str(template_id)] = TemplateRejection(
                        template_id=str(template_id),
                        reason=rejection_reason(e),
                        row=dict(template_dict),
                    )
        if record_rejections:
            self._rejections = rejections
        return all_templates

    async def get_template_rejection(self, template_id: str) -> Optional[TemplateRejection]:
        """Return why *template_id* was skipped at load, or None if it was not."""
        await self.load_templates()
        return self._rejections.get(template_id)

    def _convert_dict_to_template_dto(
        self, template_dict: dict[str, Any], file_metadata: Optional[TemplateFileMetadata] = None
    ) -> TemplateDTO:
        """Convert template dictionary to TemplateDTO with defaults applied."""
        # Extract template ID (scheduler strategy should have normalized this)
        template_id = template_dict.get("template_id", template_dict.get("templateId", ""))

        if not template_id:
            raise ValueError("Template missing required template_id field")

        # AMI resolution is already done in _batch_resolve_images, no need to do it again
        # Template defaults are applied by the scheduler strategy before this point.

        # Create domain Template object from dict with defaults
        # Use factory so provider-specific subclasses (e.g. AWSTemplate) are constructed,
        # preserving fields that base Template silently drops (extra="ignore").
        template_domain = self.template_factory.create_template(template_dict)

        # Convert domain → DTO using factory (factory owns the TemplateExtensionRegistry call)
        return TemplateDTOFactory().from_domain(template_domain)

    def _get_active_provider_types(self) -> set[str]:
        """Return the set of active provider type strings, or an empty set on failure."""
        try:
            provider_config = self.config_manager.get_provider_config()
            if provider_config is None:
                return set()
            active = provider_config.get_active_providers()
            return {t for p in active if (t := getattr(p, "type", None)) is not None}
        except Exception as e:
            self.logger.debug("Could not read active provider types for template filter: %s", e)
            return set()

    def _override_provider_type(self, provider_override: str) -> Optional[str]:
        """Type of the override instance when it is listed in config.providers, else None."""
        try:
            provider_config = self.config_manager.get_provider_config()
            for provider in getattr(provider_config, "providers", None) or []:
                if provider.name == provider_override:
                    return getattr(provider, "type", None)
        except Exception as e:
            self.logger.debug(
                "Could not read provider type for override %s: %s", provider_override, e
            )
        return None

    def _filter_templates_by_active_providers(
        self, template_dicts: list[dict[str, Any]], provider_override: Optional[str] = None
    ) -> list[dict[str, Any]]:
        """Remove templates whose provider_type is not in the active-provider set.

        Templates with no provider_type field are kept so that legacy or
        un-typed templates continue to load without disruption.
        When the active-provider set cannot be determined the full list is
        returned unchanged. An override instance's own type is also admitted,
        so an override load keeps that provider's rows when it is not active.
        """
        active_types = self._get_active_provider_types()
        if active_types and provider_override:
            override_type = self._override_provider_type(provider_override)
            if override_type:
                active_types = active_types | {override_type}
        if not active_types:
            # Cannot determine active types — keep everything to avoid silent data loss.
            # Log a WARNING so operators can see there are no active providers; templates
            # belonging to broken/uninitialised providers will be visible in listings.
            self.logger.warning(
                "No active provider types found; returning all %d templates unfiltered. "
                "Templates for broken or uninitialised providers may appear in listings.",
                len(template_dicts),
            )
            return template_dicts

        kept: list[dict[str, Any]] = []
        for tpl in template_dicts:
            declared_type = tpl.get("provider_type")
            tpl_name = tpl.get("template_id") or tpl.get("templateId", "<unknown>")
            if not declared_type:
                # Retain templates with no provider_type or with an empty-string provider_type.
                if declared_type is None:
                    self.logger.debug("Retaining template '%s': legacy no provider_type", tpl_name)
                else:
                    self.logger.debug("Retaining template '%s': empty provider_type", tpl_name)
                kept.append(tpl)
            elif declared_type in active_types:
                kept.append(tpl)
            else:
                self.logger.debug(
                    "Dropping template '%s' with provider_type='%s' (active types: %s)",
                    tpl_name,
                    declared_type,
                    sorted(active_types),
                )
        return kept

    def _resolve_active_provider_once(self) -> Optional[str]:
        """Resolve the active provider name from configuration exactly once.

        Uses the injected provider_registry_service when available, falls back
        to direct config access. Returns None if no provider can be determined.
        """
        if self.provider_registry_service:
            try:
                result = self.provider_registry_service.select_active_provider()
                return result.provider_instance
            except Exception as e:
                self.logger.debug("Provider registry selection failed: %s", e)

        # Fallback: direct config access
        try:
            provider_config = self.config_manager.get_provider_config()
            if provider_config:
                active_providers = provider_config.get_active_providers()
                if active_providers:
                    return active_providers[0].name
        except Exception as e:
            self.logger.debug("Direct provider config access failed: %s", e)

        return None

    def _determine_provider_instance(
        self, template_dict: dict[str, Any], default_provider: Optional[str] = None
    ) -> Optional[str]:
        """Return provider instance for a template, falling back to default_provider."""
        return template_dict.get("provider_name") or default_provider

    async def _batch_resolve_images(
        self, template_dicts: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Batch resolve image IDs from specifications using provider registry."""
        try:
            # Fast-path: skip everything if no SSM specs present
            all_specs = self._extract_image_specifications(template_dicts)
            if not all_specs:
                return template_dicts

            # Resolve active provider once in an executor so HEALTH_BASED probes
            # never stall the event loop, then check whether image resolution is needed.
            default_provider = await asyncio.to_thread(self._resolve_active_provider_once)
            if not self._is_image_resolution_enabled(provider_name=default_provider, resolved=True):
                return template_dicts

            templates_by_provider = self._group_templates_by_provider(
                template_dicts, default_provider=default_provider
            )

            resolved_templates = []
            for provider_instance, templates in templates_by_provider.items():
                if provider_instance is None:
                    resolved_templates.extend(templates)
                    continue
                image_specifications = self._extract_image_specifications(templates)
                if image_specifications:
                    resolved_images = await self._resolve_images_via_provider(
                        provider_instance, image_specifications
                    )
                    templates = self._apply_resolved_images(templates, resolved_images)
                resolved_templates.extend(templates)

            return resolved_templates

        except Exception as e:
            self.logger.error("Batch image resolution failed: %s", e)
            return template_dicts

    def _is_image_resolution_enabled(
        self, *, provider_name: Optional[str] = None, resolved: bool = False
    ) -> bool:
        """Return True when the active provider requires SSM / image-ID resolution.

        Delegates to the active provider strategy's
        :meth:`~orb.providers.aws.strategy.aws_provider_strategy.AWSProviderStrategy.is_image_resolution_needed`
        classmethod so the decision is provider-owned and does not require the
        configuration manager to hard-code AWS-specific knowledge.

        Falls back to ``True`` (i.e. attempt resolution) when the active
        provider cannot be determined — better to attempt resolution than to
        skip it silently on a provider that needs it.
        """
        try:
            if not self.provider_registry_service:
                return True
            if not resolved:
                provider_name = self._resolve_active_provider_once()
            if not provider_name:
                return True
            strategy = self.provider_registry_service.get_or_create_strategy(provider_name)
            if strategy is None:
                return True
            return bool(type(strategy).is_image_resolution_needed())
        except Exception:
            return True

    def _group_templates_by_provider(
        self, template_dicts: list[dict[str, Any]], default_provider: Optional[str] = None
    ) -> dict[Optional[str], list[dict[str, Any]]]:
        """Group templates by provider instance."""
        groups: dict[Optional[str], list[dict[str, Any]]] = {}
        for template_dict in template_dicts:
            provider_instance = self._determine_provider_instance(template_dict, default_provider)
            if provider_instance not in groups:
                groups[provider_instance] = []
            groups[provider_instance].append(template_dict)
        return groups

    def _extract_image_specifications(self, templates: list[dict[str, Any]]) -> list[str]:
        """Extract unique image specifications from templates."""
        specifications = set()
        for template_dict in templates:
            image_id = (
                template_dict.get("machine_image")
                or template_dict.get("image_id")
                or template_dict.get("imageId")
            )
            if image_id and image_id.startswith("/aws/service/"):
                specifications.add(image_id)
        return list(specifications)

    async def _resolve_images_via_provider(
        self, provider_instance: str, image_specifications: list[str]
    ) -> dict[str, str]:
        """Resolve image specifications via provider registry service."""
        if not self.provider_registry_service:
            self.logger.debug("Provider registry service not available, skipping image resolution")
            return {}

        try:
            from orb.providers.base.strategy import ProviderOperation, ProviderOperationType

            operation = ProviderOperation(
                operation_type=ProviderOperationType.RESOLVE_IMAGE,
                image_specifications=image_specifications,
            )

            result = await self.provider_registry_service.execute_operation(
                provider_instance, operation
            )

            if result.success and result.data:
                return result.data.get("resolved_images", {})
            else:
                self.logger.warning(
                    "Image resolution failed for provider %s: %s",
                    provider_instance,
                    result.error_message,
                )
                return {}

        except Exception as e:
            self.logger.warning("Image resolution failed for provider %s: %s", provider_instance, e)
            return {}

    def _apply_resolved_images(
        self, templates: list[dict[str, Any]], resolved_images: dict[str, str]
    ) -> list[dict[str, Any]]:
        """Apply resolved images to templates."""
        resolved_templates = []
        for template_dict in templates:
            resolved_template = template_dict.copy()

            image_id = (
                resolved_template.get("machine_image")
                or resolved_template.get("image_id")
                or resolved_template.get("imageId")
            )
            if image_id and image_id in resolved_images:
                resolved_ami = resolved_images[image_id]
                if "machine_image" in resolved_template:
                    resolved_template["machine_image"] = resolved_ami
                if "image_id" in resolved_template:
                    resolved_template["image_id"] = resolved_ami
                if "imageId" in resolved_template:
                    resolved_template["imageId"] = resolved_ami

            resolved_templates.append(resolved_template)
        return resolved_templates

    async def get_template_by_id(self, template_id: str) -> Optional[TemplateDTO]:
        """
        Get a specific template by ID.

        Args:
            template_id: Template identifier

        Returns:
            TemplateDTO if found, None otherwise

        Raises:
            TemplateConfigurationError: If template loading fails
            ValidationError: If template_id is invalid
        """
        try:
            # Validate input
            if not template_id or not isinstance(template_id, str):
                raise TemplateValidationError("Template ID must be a non-empty string")

            # Load templates (uses cache)
            templates = await self.load_templates()

            # Find template by ID
            for template in templates:
                if template.template_id == template_id:
                    self.logger.debug("Retrieved template %s", template_id)
                    return template

            self.logger.debug("Template %s not found", template_id)
            return None

        except TemplateValidationError:
            raise
        except Exception as e:
            self.logger.error("Failed to get template %s: %s", template_id, e)
            raise TemplateConfigurationError(f"Failed to retrieve template {template_id}: {e!s}")

    async def get_templates_by_provider(self, provider_api: str) -> list[TemplateDTO]:
        """
        Get templates filtered by provider API.

        Args:
            provider_api: Provider API identifier

        Returns:
            List of templates for the specified provider
        """
        templates = await self.load_templates()
        filtered_templates = [
            t for t in templates if getattr(t, "provider_api", None) == provider_api
        ]

        self.logger.debug(
            "Found %s templates for provider %s", len(filtered_templates), provider_api
        )
        return filtered_templates

    async def get_all_templates(self) -> list[TemplateDTO]:
        """Get all templates (alias for load_templates for compatibility)."""
        return await self.load_templates()

    def get_all_templates_sync(self) -> list[TemplateDTO]:
        """Get all templates synchronously for adapter compatibility."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.get_all_templates())
        # Loop is running — fall back to direct template loading
        return self._load_templates_sync()

    def _load_templates_sync(self) -> list[TemplateDTO]:
        """Load templates synchronously as fallback when event loop is running.

        Raises ``TemplateConfigurationError`` when a templates file cannot be
        read or parsed, as the async path does.
        """
        template_paths = self.scheduler_strategy.get_template_paths()
        if not template_paths:
            return []
        all_template_dicts, file_types = load_rows(self.scheduler_strategy, template_paths, None)
        return self._convert_template_dicts(
            all_template_dicts, record_rejections=False, file_types=file_types
        )

    async def save_template(self, template: TemplateDTO) -> None:
        """
        Save template using storage service.

        Args:
            template: Template to save
        """
        try:
            await self.storage_service.save_template(template)

            # Invalidate cache to ensure fresh data on next load
            self.cache_service.invalidate()

            self.logger.info("Saved template %s", template.template_id)

        except Exception as e:
            self.logger.error("Failed to save template %s: %s", template.template_id, e)
            raise

    async def delete_template(self, template_id: str) -> None:
        """
        Delete template using storage service.

        Args:
            template_id: Template identifier to delete
        """
        try:
            await self.storage_service.delete_template(template_id)
            self.logger.info("Deleted template %s", template_id)

        except Exception as e:
            self.logger.error("Failed to delete template %s: %s", template_id, e)
            raise

        finally:
            # Always invalidate cache so stale entries don't block subsequent creates
            self.cache_service.invalidate()

    def get_template(self, template_id: str) -> Optional[TemplateDTO]:
        """Get template by ID synchronously for compatibility."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.get_template_by_id(template_id))
        # Loop already running — use sync fallback to avoid nested asyncio.run()
        templates = self._load_templates_sync()
        return next((t for t in templates if t.template_id == template_id), None)

    async def validate_template(
        self, template: TemplateDTO, provider_instance: Optional[str] = None
    ) -> dict[str, Any]:
        """
        Validate template configuration.

        Args:
            template: Template to validate
            provider_instance: Optional provider instance for capability validation

        Returns:
            Dictionary with validation results
        """
        validation_result = {
            "template_id": template.template_id,
            "is_valid": True,
            "errors": [],
            "warnings": [],
            "supported_features": [],
            "validation_time": datetime.now(),
        }

        try:
            # Basic validation
            self._validate_basic_template_structure(template, validation_result)

            # Provider capability validation (if available via registry)
            if provider_instance:
                await self._validate_with_provider_registry(
                    template, provider_instance, validation_result
                )

            self.logger.info(
                "Template validation completed for %s: %s",
                template.template_id,
                "valid" if validation_result["is_valid"] else "invalid",
            )

            return validation_result

        except Exception as e:
            self.logger.error("Template validation failed for %s: %s", template.template_id, e)
            validation_result["is_valid"] = False
            validation_result["errors"].append(f"Validation error: {e!s}")
            return validation_result

    def _validate_basic_template_structure(
        self, template: TemplateDTO, result: dict[str, Any]
    ) -> None:
        """Validate basic template structure and required fields."""
        # Check required fields
        if not template.template_id:
            result["is_valid"] = False
            result["errors"].append("Template ID is required")

        if not template.provider_api:
            result["is_valid"] = False
            result["errors"].append("Provider API is required")

        if template.max_instances <= 0:
            result["warnings"].append("Max instances should be greater than 0")
        elif template.max_instances > 1000:
            result["warnings"].append(
                "Max instances is very high (>1000), consider if this is intentional"
            )

        # Check scheduler_type metadata mismatch
        template_scheduler_type = (
            template.metadata.get("scheduler_type") if isinstance(template.metadata, dict) else None
        )
        if template_scheduler_type is not None:
            active_scheduler_type = None
            mismatch_action = "warn"
            try:
                active_scheduler_type = self.config_manager.app_config.scheduler.type
                mismatch_action = getattr(
                    self.config_manager.app_config.scheduler, "on_scheduler_mismatch", "warn"
                )
            except Exception as e:
                self.logger.debug("Could not read scheduler config for mismatch check: %s", e)

            if active_scheduler_type and template_scheduler_type != active_scheduler_type:
                msg = (
                    f"Template '{template.template_id}' has scheduler_type "
                    f"'{template_scheduler_type}' but active scheduler is '{active_scheduler_type}'"
                )
                if mismatch_action == "fail":
                    result["is_valid"] = False
                    result["errors"].append(msg)
                elif mismatch_action == "warn":
                    result["warnings"].append(msg)
                # "ignore" — add nothing

        self.logger.debug("Basic validation completed for template %s", template.template_id)

    async def _validate_with_provider_registry(
        self, template: TemplateDTO, provider_instance: str, result: dict[str, Any]
    ) -> None:
        """Validate template against provider capabilities via registry."""
        try:
            # Convert TemplateDTO to Template domain object for validation
            from orb.domain.template.template_aggregate import Template

            # Create minimal Template object for validation
            domain_template = Template(
                template_id=template.template_id,
                name=template.name,
                provider_api=template.provider_api,
            )

            # Use provider registry for validation
            registry = self._registry
            if registry is None:
                result["warnings"].append("Provider registry not available for template validation")
                return
            if not hasattr(registry, "validate_template_requirements"):
                result["warnings"].append("Provider registry does not support template validation")
                return
            capability_result = registry.validate_template_requirements(
                domain_template, provider_instance, "strict"
            )

            # Merge capability validation results
            if not capability_result.is_valid:
                result["is_valid"] = False
                result["errors"].extend(capability_result.errors)

            result["warnings"].extend(capability_result.warnings)
            result["supported_features"].extend(capability_result.supported_features)

            self.logger.debug(
                "Provider capability validation completed for template %s",
                template.template_id,
            )

        except Exception as e:
            self.logger.warning(
                "Provider capability validation failed for template %s: %s",
                template.template_id,
                e,
            )
            result["warnings"].append(f"Could not validate provider capabilities: {e!s}")

    def clear_cache(self) -> None:
        """Clear template cache."""
        self.cache_service.invalidate()
        self.logger.info("Cleared template cache")

    def _deduplicate_template_dicts(
        self, template_dicts: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Deduplicate template dictionaries by template_id."""
        if not template_dicts:
            return []

        seen_ids = set()
        unique_templates = []

        for template_dict in template_dicts:
            template_id = template_dict.get("template_id", template_dict.get("templateId", ""))
            if template_id and template_id not in seen_ids:
                seen_ids.add(template_id)
                unique_templates.append(template_dict)

        self.logger.debug(
            "Deduplicated %d templates to %d unique", len(template_dicts), len(unique_templates)
        )
        return unique_templates


# Factory function for dependency injection
def create_template_configuration_manager(
    config_manager: ConfigurationManager,
    scheduler_strategy: SchedulerPort,
    logger: LoggingPort,
    template_factory: Optional["TemplateFactoryPort"] = None,
) -> TemplateConfigurationManager:
    """
    Create TemplateConfigurationManager.

    This function provides a clean way to create the manager with
    dependency injection.
    """
    return TemplateConfigurationManager(
        config_manager=config_manager,
        scheduler_strategy=scheduler_strategy,
        logger=logger,
        template_factory=template_factory,
    )
