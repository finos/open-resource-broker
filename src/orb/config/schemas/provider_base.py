"""Base configuration model every provider configuration extends."""

from pydantic import BaseModel, ConfigDict


class BaseProviderConfig(BaseModel):
    """Base configuration for providers."""

    model_config = ConfigDict(extra="allow")  # Allow provider-specific config fields

    provider_type: str


# Alias for backward compatibility
ProviderConfig = BaseProviderConfig
