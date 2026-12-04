"""Value objects shared by the provider strategy interfaces."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, model_validator

from orb.domain.base.operations import (
    Operation as ProviderOperation,
    OperationType as ProviderOperationType,
)

__all__ = [
    "ProviderCapabilities",
    "ProviderHealthStatus",
    "ProviderOperation",
    "ProviderOperationType",
    "ProviderResult",
]


class ProviderResult(BaseModel):
    """Value object representing the result of a provider operation."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    success: bool
    data: Any = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    metadata: dict[str, Any] = {}
    routing_info: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def error_message_required_on_failure(self) -> "ProviderResult":
        """Reject a failed result that carries no error message."""
        if not self.success and not self.error_message:
            raise ValueError("error_message is required when success=False")
        return self

    @classmethod
    def success_result(
        cls, data: Any = None, metadata: Optional[dict[str, Any]] = None
    ) -> "ProviderResult":
        """Create a successful result."""
        return cls(success=True, data=data, metadata=metadata or {})

    @classmethod
    def error_result(
        cls,
        error_message: str,
        error_code: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> "ProviderResult":
        """Create an error result."""
        return cls(
            success=False,
            error_message=error_message,
            error_code=error_code,
            metadata=metadata or {},
        )


class ProviderCapabilities(BaseModel):
    """Value object representing provider capabilities and features."""

    provider_type: str
    supported_operations: list[ProviderOperationType]
    supported_apis: list[str] = []
    features: dict[str, Any] = {}
    limitations: dict[str, Any] = {}
    performance_metrics: dict[str, Any] = {}

    def supports_operation(self, operation: ProviderOperationType) -> bool:
        """Check if provider supports a specific operation."""
        return operation in self.supported_operations

    def get_feature(self, feature_name: str, default: Any = None) -> Any:
        """Get a specific feature value."""
        return self.features.get(feature_name, default)


class ProviderHealthStatus(BaseModel):
    """Value object representing provider health status."""

    is_healthy: bool
    status_message: str
    last_check_time: Optional[str] = None
    response_time_ms: Optional[float] = None
    error_details: Optional[dict[str, Any]] = None

    @classmethod
    def healthy(
        cls,
        message: str = "Provider is healthy",
        response_time_ms: Optional[float] = None,
    ) -> "ProviderHealthStatus":
        """Create a healthy status."""
        return cls(is_healthy=True, status_message=message, response_time_ms=response_time_ms)

    @classmethod
    def unhealthy(
        cls, message: str, error_details: Optional[dict[str, Any]] = None
    ) -> "ProviderHealthStatus":
        """Create an unhealthy status."""
        return cls(is_healthy=False, status_message=message, error_details=error_details or {})
