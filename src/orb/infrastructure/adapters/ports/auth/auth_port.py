"""Generic authentication port interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class AuthStatus(Enum):
    """Authentication status enumeration."""

    SUCCESS = "success"
    FAILED = "failed"
    EXPIRED = "expired"
    INVALID = "invalid"
    INSUFFICIENT_PERMISSIONS = "insufficient_permissions"


@dataclass
class AuthContext:
    """Authentication context containing request information."""

    # Request information
    method: str
    path: str
    headers: dict[str, str]
    query_params: dict[str, str]

    # Client information
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    # The direct TCP socket peer address, as seen by the ASGI server, never
    # resolved through X-Forwarded-For or any other client-supplied header
    # (unlike ``client_ip``, which may honour a trusted reverse proxy's
    # forwarded header). Strategies that grant access based on the caller
    # being on the local host (e.g. a loopback-only admin token) must use
    # this field, never ``client_ip``, so that a request routed through a
    # trusted proxy cannot spoof a loopback origin via a forwarded header.
    direct_client_ip: Optional[str] = None

    # Additional context
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AuthResult:
    """Result of authentication attempt."""

    status: AuthStatus
    user_id: Optional[str] = None
    user_roles: list[str] = field(default_factory=list)
    permissions: list[str] = field(default_factory=list)
    # A non-reversible identifier for the credential (e.g. a hash of the raw
    # token), not the raw credential itself. AuthResult is attached wholesale
    # to request.state, so the raw token must never be retrievable from this
    # field. Strategies that need to reference the original credential (e.g.
    # for a denylist) do so with the raw value directly, outside AuthResult.
    token: Optional[str] = None
    expires_at: Optional[int] = None  # Unix timestamp
    error_message: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    # A fresh credential that should replace the one just presented. The middleware
    # moves it into a response header and never keeps it on the request.
    replacement_token: Optional[str] = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.user_roles is None:
            self.user_roles = []
        if self.permissions is None:
            self.permissions = []
        if self.metadata is None:
            self.metadata = {}

    @property
    def is_authenticated(self) -> bool:
        """Check if authentication was successful."""
        return self.status == AuthStatus.SUCCESS

    @property
    def is_expired(self) -> bool:
        """Check if authentication is expired."""
        return self.status == AuthStatus.EXPIRED

    def has_permission(self, permission: str) -> bool:
        """Check if user has specific permission."""
        return permission in self.permissions

    def has_role(self, role: str) -> bool:
        """Check if user has specific role."""
        return role in self.user_roles


class AuthPort(ABC):
    """Generic authentication port interface."""

    @abstractmethod
    async def authenticate(self, context: AuthContext) -> AuthResult:
        """
        Authenticate a request based on the provided context.

        Args:
            context: Authentication context with request information

        Returns:
            Authentication result with user information and permissions
        """

    @abstractmethod
    async def validate_token(self, token: str) -> AuthResult:
        """
        Validate an authentication token.

        Args:
            token: Authentication token to validate

        Returns:
            Authentication result with validation status
        """

    @abstractmethod
    async def refresh_token(self, refresh_token: str) -> AuthResult:
        """
        Refresh an authentication token.

        Args:
            refresh_token: Refresh token to use for getting new access token

        Returns:
            Authentication result with new token information
        """

    @abstractmethod
    async def revoke_token(self, token: str) -> bool:
        """
        Revoke an authentication token.

        Args:
            token: Token to revoke

        Returns:
            True if token was successfully revoked
        """

    @abstractmethod
    def get_strategy_name(self) -> str:
        """
        Get the name of the authentication strategy.

        Returns:
            Strategy name (e.g., 'oauth', 'iam', 'none')
        """

    @abstractmethod
    def is_enabled(self) -> bool:
        """
        Check if authentication is enabled.

        Returns:
            True if authentication is enabled
        """
