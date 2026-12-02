"""Template infrastructure components."""

from .configuration_manager import TemplateConfigurationManager
from .template_cache_service import (
    NoOpTemplateCacheService,
    TemplateCacheService,
    create_template_cache_service,
)
from .configured_template_repository import ConfiguredTemplateRepository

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
