"""Authentication middleware for FastAPI."""

import posixpath
from dataclasses import replace
from typing import Optional

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from orb.api.middleware._utils import get_real_client_ip
from orb.infrastructure.adapters.ports.auth import (
    AuthContext,
    AuthPort,
    AuthResult,
    AuthStatus,
)
from orb.infrastructure.auth.roles import expand_permissions
from orb.infrastructure.logging.logger import AuthAuditLogger, get_logger


class AuthMiddleware(BaseHTTPMiddleware):
    """Authentication middleware with security hardening."""

    def __init__(
        self,
        app,
        auth_port: AuthPort,
        excluded_paths: Optional[list[str]] = None,
        require_auth: bool = True,
        trusted_proxies: Optional[list[str]] = None,
        audit_logger: Optional[AuthAuditLogger] = None,
    ) -> None:
        """
        Initialize authentication middleware.

        Args:
            app: FastAPI application
            auth_port: Authentication port implementation
            excluded_paths: Paths that don't require authentication
            require_auth: Whether authentication is required by default
            trusted_proxies: IP addresses of trusted reverse proxies. X-Forwarded-For is
                only read when the direct client IP is in this list. Empty list (default)
                means always use the direct connection IP.
            audit_logger: Structured security audit logger. A default
                ``AuthAuditLogger`` is created when not supplied so that
                authentication events are always recorded.
        """
        super().__init__(app)
        self.auth_port = auth_port
        self.audit_logger = audit_logger or AuthAuditLogger()
        # Normalize excluded paths (remove trailing slashes, convert to lowercase)
        self.excluded_paths = [
            self._normalize_path(p)
            for p in (
                excluded_paths
                or [
                    "/health",
                    "/docs",
                    "/redoc",
                    "/openapi.json",
                    "/favicon.ico",
                ]
            )
        ]
        self.require_auth = require_auth
        self.trusted_proxies: frozenset[str] = frozenset(trusted_proxies or [])
        self.logger = get_logger(__name__)

    async def dispatch(self, request: Request, call_next):
        """
        Process request through authentication middleware.

        Args:
            request: FastAPI request
            call_next: Next middleware/handler in chain

        Returns:
            Response from downstream handlers
        """
        # Normalize request path for comparison. When the app is mounted under a
        # prefix (embedded UI mounts it at /orb) the full path still carries that
        # prefix, so drop the mount point before matching the excluded paths.
        normalized_path = self._normalize_path(self._strip_mount_prefix(request))

        # Skip authentication for excluded paths (exact match only)
        if self._is_excluded_path(normalized_path):
            self.logger.debug("Skipping auth for excluded path: %s", request.url.path)
            return await call_next(request)

        # Skip authentication if not required and auth is disabled
        if not self.require_auth and not self.auth_port.is_enabled():
            self.logger.debug("Authentication not required and disabled")
            return await call_next(request)

        # Authentication, request-state stamping and audit logging fail closed: any
        # error here yields a 500 and the request never reaches the route.
        try:
            # Create authentication context
            auth_context = self._create_auth_context(request)

            # Perform authentication
            auth_result = await self.auth_port.authenticate(auth_context)

            # Handle authentication result
            if not auth_result.is_authenticated:
                return self._handle_auth_failure(auth_result, auth_context)

            # Expand roles to permissions once, here, so every consumer sees the same list.
            permissions = expand_permissions(auth_result.user_roles, auth_result.permissions)
            # The replacement credential, if any, leaves only through a response header.
            replacement_token = auth_result.replacement_token
            auth_result = replace(auth_result, permissions=permissions, replacement_token=None)

            # Add authentication info to request state
            request.state.auth_result = auth_result
            request.state.user_id = auth_result.user_id
            request.state.user_roles = auth_result.user_roles
            request.state.permissions = permissions

            self.logger.info(
                "Authentication successful for user: %s from IP: %s",
                auth_result.user_id,
                auth_context.client_ip,
            )
            self.audit_logger.log_auth_success(
                user_id=auth_result.user_id,
                client_ip=auth_context.client_ip,
                path=auth_context.path,
                method=auth_context.method,
                auth_strategy=self._strategy_name(),
            )
        except Exception as e:
            self.logger.error("Authentication middleware error: %s", e, exc_info=True)
            return self._internal_error_response()

        # Route errors are deliberately outside the try block above: they propagate to
        # the application's exception handlers and keep their own status codes.
        response = await call_next(request)

        # A downstream route dependency may reject an authenticated principal
        # with a 403 (insufficient permission). Audit that as PERMISSION_DENIED
        # so authorization failures are captured alongside authentication ones.
        if response.status_code == status.HTTP_403_FORBIDDEN:
            self.audit_logger.log_permission_denied(
                user_id=auth_result.user_id,
                client_ip=auth_context.client_ip,
                path=auth_context.path,
                method=auth_context.method,
                auth_strategy=self._strategy_name(),
            )

        # The token the client presented is not echoed back — reflecting it in responses
        # would expose it to proxy logs, browser devtools, and Referer header leakage.
        # Only a freshly issued replacement is sent, and never cached.
        if replacement_token:
            response.headers["X-ORB-Replacement-Token"] = replacement_token
            response.headers["Cache-Control"] = "no-store"

        return response

    @staticmethod
    def _internal_error_response() -> JSONResponse:
        """500 response in the API's standard error envelope, without internal detail."""
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An internal server error occurred",
                },
            },
        )

    def _normalize_path(self, path: str) -> str:
        """
        Normalize path for secure comparison.

        Args:
            path: Request path

        Returns:
            Normalized path
        """
        # Remove trailing slashes
        normalized = path.rstrip("/")
        # Convert to lowercase for case-insensitive comparison
        normalized = normalized.lower()
        # Resolve path traversal attempts
        normalized = posixpath.normpath(normalized)
        # Remove any remaining .. or . components
        parts = [p for p in normalized.split("/") if p and p not in (".", "..")]
        return "/" + "/".join(parts) if parts else "/"

    @staticmethod
    def _strip_mount_prefix(request: Request) -> str:
        """Return the request path relative to the ASGI mount point (``root_path``)."""
        path = request.url.path
        root_path = request.scope.get("root_path", "").rstrip("/")
        if root_path and (path == root_path or path.startswith(root_path + "/")):
            return path[len(root_path) :] or "/"
        return path

    def _is_excluded_path(self, normalized_path: str) -> bool:
        """
        Check if path is excluded from authentication (exact match only).

        Args:
            normalized_path: Normalized request path

        Returns:
            True if path is excluded
        """
        # Exact match only - no prefix matching to prevent path traversal
        return normalized_path in self.excluded_paths

    def _create_auth_context(self, request: Request) -> AuthContext:
        """
        Create authentication context from request.

        Args:
            request: FastAPI request

        Returns:
            Authentication context
        """
        # Sanitize headers to prevent header injection
        sanitized_headers = {
            k.lower(): str(v)[:1000]  # Limit header value length
            for k, v in request.headers.items()
        }

        metadata: dict = {
            "url": str(request.url)[:2000],  # Limit URL length
            "base_url": str(request.base_url)[:2000],
        }
        # The ASGI TLS extension, when the server provides one, names the verified peer
        # certificate. Only the subject and verification result are carried over.
        tls = (request.scope.get("extensions") or {}).get("tls")
        if isinstance(tls, dict) and tls.get("client_cert_name"):
            metadata["tls"] = {
                key: tls[key] for key in ("client_cert_name", "client_cert_error") if key in tls
            }

        return AuthContext(
            method=request.method,
            path=request.url.path,
            headers=sanitized_headers,
            query_params=dict(request.query_params),
            client_ip=self._get_client_ip(request),
            # The raw socket peer, never resolved through a forwarded header —
            # see AuthContext.direct_client_ip for why this must stay separate
            # from client_ip.
            direct_client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent", "")[:500],  # Limit UA length
            metadata=metadata,
        )

    def _get_client_ip(self, request: Request) -> Optional[str]:
        """
        Get client IP address.

        Delegates to the shared ``get_real_client_ip`` helper so that the
        trusted-proxy resolution logic is not duplicated across middleware.

        Args:
            request: FastAPI request

        Returns:
            Client IP address
        """
        return get_real_client_ip(request, self.trusted_proxies)

    def _strategy_name(self) -> str:
        """Return the auth strategy name for audit records, tolerant of failures."""
        try:
            return self.auth_port.get_strategy_name()
        except Exception:
            return "unknown"

    def _handle_auth_failure(
        self, auth_result: AuthResult, auth_context: Optional[AuthContext] = None
    ) -> Response:
        """
        Handle authentication failure with sanitized error messages.

        Args:
            auth_result: Failed authentication result
            auth_context: Request context used to enrich the structured audit
                record (client IP, path, method). May be ``None`` in unusual
                error paths, in which case those fields default to unknown.

        Returns:
            HTTP error response
        """
        # Log detailed error internally
        self.logger.warning(
            "Authentication failed: status=%s, error=%s",
            auth_result.status,
            auth_result.error_message,
        )

        client_ip = auth_context.client_ip if auth_context else None
        path = auth_context.path if auth_context else None
        method = auth_context.method if auth_context else None
        strategy = self._strategy_name()

        # Return generic error messages to prevent information disclosure.
        # Audit each outcome with a generic reason — never token content.
        if auth_result.status == AuthStatus.INSUFFICIENT_PERMISSIONS:
            self.audit_logger.log_permission_denied(
                user_id=auth_result.user_id,
                client_ip=client_ip,
                path=path,
                method=method,
                auth_strategy=strategy,
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Access denied"},
            )
        elif auth_result.status == AuthStatus.EXPIRED:
            self.audit_logger.log_auth_expired(
                user_id=auth_result.user_id,
                client_ip=client_ip,
                path=path,
                method=method,
                auth_strategy=strategy,
            )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Authentication expired"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        else:
            self.audit_logger.log_auth_failure(
                user_id=auth_result.user_id,
                client_ip=client_ip,
                path=path,
                method=method,
                reason=auth_result.status.value,
                auth_strategy=strategy,
            )
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Invalid credentials"},
                headers={"WWW-Authenticate": "Bearer"},
            )
