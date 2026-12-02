"""Template infrastructure components."""

from .configuration_manager import TemplateConfigurationManager
from .configured_template_repository import ConfiguredTemplateRepository
from .template_cache_service import (
    NoOpTemplateCacheService,
    TemplateCacheService,
    create_template_cache_service,
)

__all__: list[str] = [
    "NoOpTemplateCacheService",
    # Caching components
    "TemplateCacheService",
    # Core template system
    "TemplateConfigurationManager",
    # Repository implementation
    "ConfiguredTemplateRepository",
    "create_template_cache_service",
]
