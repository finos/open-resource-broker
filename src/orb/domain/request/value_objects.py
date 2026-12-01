"""Request-specific value objects orchestrator.

This module provides a centralized interface to all request value objects organized by category:
- Request types and statuses (RequestType, RequestStatus, MachineResult)
- Request identifiers (RequestId, MachineReference, ResourceIdentifier)
- Request metadata and configuration (RequestTimeout, MachineCount, RequestTag, etc.)
"""

from .request_identifiers import MachineReference, RequestId, ResourceIdentifier
from .request_metadata import (
    MachineCount,
    RequestConfiguration,
    RequestTag,
    RequestTimeout,
    TemplateReferenceInfo,
)

# Import all value objects from specialized modules
from .request_types import MachineResult, RequestStatus, RequestType

# Export all value objects
__all__: list[str] = [
    "TemplateReferenceInfo",
    "MachineCount",
    "MachineReference",
    "MachineResult",
    "RequestConfiguration",
    # Request identifiers
    "RequestId",
    "RequestStatus",
    "RequestTag",
    # Request metadata and configuration
    "RequestTimeout",
    # Request types and statuses
    "RequestType",
    "ResourceIdentifier",
]
