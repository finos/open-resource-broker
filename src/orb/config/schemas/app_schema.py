"""Main application configuration schema."""

import os
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .cli_schema import CliConfig
from .common_schema import (
    EventsConfig,
    NamingConfig,
    RequestConfig,
    ResourceConfig,
)
from .logging_schema import LoggingConfig
from .metrics_schema import MetricsConfig
from .native_spec_schema import NativeSpecConfig
from .observability_schema import OtelConfig
from .performance_schema import CircuitBreakerConfig, PerformanceConfig
from .provider_strategy_schema import ProviderConfig
from .scheduler_schema import SchedulerConfig
from .server_schema import ServerConfig
from .storage_schema import StorageConfig
from .template_schema import TemplateConfig
from .ui_schema import UIConfig


class AppConfig(BaseModel):
    """Application configuration."""

    # Secrets live in nested settings; their values never belong in an error text
    model_config = ConfigDict(hide_input_in_errors=True)

    version: str = Field("2.0.0", description="Configuration version")
    provider: ProviderConfig
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    naming: NamingConfig = Field(default_factory=NamingConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    metrics: MetricsConfig = Field(default_factory=MetricsConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    observability: OtelConfig = Field(default_factory=OtelConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    template: Optional[TemplateConfig] = None
    events: EventsConfig = Field(default_factory=EventsConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    storage: StorageConfig = Field(default_factory=StorageConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    resource: ResourceConfig = Field(default_factory=ResourceConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    request: RequestConfig = Field(default_factory=RequestConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    circuit_breaker: CircuitBreakerConfig = Field(default_factory=CircuitBreakerConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    performance: PerformanceConfig = Field(default_factory=PerformanceConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    server: ServerConfig = Field(default_factory=ServerConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    cli: CliConfig = Field(default_factory=CliConfig)
    ui: UIConfig = Field(default_factory=UIConfig)  # type: ignore[arg-type]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    native_spec: NativeSpecConfig = Field(default_factory=NativeSpecConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    environment: str = Field("development", description="Environment")
    debug: bool = Field(False, description="Debug mode")
    allow_destructive_admin: bool = Field(
        False,
        description=(
            "Enable destructive administrative endpoints (e.g. POST /admin/database/wipe). "
            "MUST be False in production. Defaults to False so the feature is opt-in and "
            "requires explicit configuration in the environment's config file."
        ),
    )
    scripts_dir: Optional[str] = Field(None, description="Path to ORB provider scripts directory")

    @model_validator(mode="after")
    def ensure_template_config(self) -> "AppConfig":
        """Ensure template configuration is present."""
        if self.template is None:
            object.__setattr__(
                self,
                "template",
                TemplateConfig(),  # type: ignore[call-arg]  # every field has a default; the checker's generated __init__ asks for the aliased names
            )
        return self

    def get_config_file_path(self) -> str:
        """Build full config file path using scheduler + provider type."""
        config_root = self.scheduler.get_config_root()
        # Get provider type directly from config without DI container
        provider_type = self._get_selected_provider_type()
        # Generate provider-specific config file name
        config_file = f"{provider_type}prov_config.json"
        return os.path.join(config_root, config_file)

    def _get_selected_provider_type(self) -> str:
        """Get provider type directly from config without circular dependency."""
        # Get first active provider directly from config
        active_providers = self.provider.get_active_providers()
        if active_providers:
            return active_providers[0].type

        from orb.domain.base.exceptions import ConfigurationError

        raise ConfigurationError(
            "Cannot determine provider type: no active provider is configured. "
            "Run 'orb init' to configure a provider."
        )

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """
        Validate environment.

        Args:
            v: Value to validate

        Returns:
            Validated value

        Raises:
            ValueError: If environment is invalid
        """
        valid_environments = ["development", "testing", "staging", "production"]
        if v not in valid_environments:
            raise ValueError(f"Environment must be one of {valid_environments}")
        return v


def validate_config(config: dict[str, Any]) -> AppConfig:
    """
    Validate configuration.

    Args:
        config: Configuration to validate

    Returns:
        Validated configuration

    Raises:
        ValueError: If configuration is invalid
    """
    # Rebuild model to ensure all forward references are resolved
    AppConfig.model_rebuild()
    return AppConfig(**config)
