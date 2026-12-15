"""Server configuration schema for REST API server."""

import re
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from orb.config.utils.env_expansion import reject_unexpanded_placeholder


class RateLimitConfig(BaseModel):
    """Typed configuration for the in-process token-bucket rate limiter.

    The rate limiter uses a token-bucket algorithm:
    - ``requests_per_minute`` sets the steady-state refill rate and the
      maximum bucket capacity (tokens per minute added continuously).
    - ``burst`` caps the initial and maximum instantaneous token count so
      short bursts beyond the per-minute average are tolerated but bounded.
      When ``burst`` is smaller than ``requests_per_minute`` the bucket
      starts pre-filled to ``burst`` tokens rather than the full capacity.
    - ``max_buckets`` bounds memory by capping the number of tracked
      identities (LRU eviction once exceeded).
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(
        True, description="Enable the rate limiter (disable for benchmarks or trusted networks)"
    )
    requests_per_minute: int = Field(
        300,
        description="Steady-state refill rate and maximum capacity (requests per minute per identity)",
        ge=1,
    )
    burst: int = Field(
        60,
        description=(
            "Maximum instantaneous token count (burst allowance). "
            "Controls how many back-to-back requests are accepted before throttling begins. "
            "Must be >= 1. When smaller than requests_per_minute the bucket is initialised "
            "to this value rather than the full per-minute capacity."
        ),
        ge=1,
    )
    max_buckets: int = Field(
        10_000,
        description="Maximum number of tracked identities; oldest entry is evicted on overflow (LRU)",
        ge=1,
    )


_ALLOWED_JWT_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})


class BearerTokenAuthSubConfig(BaseModel):
    """Typed sub-configuration for the bearer_token auth strategy."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    secret_key: SecretStr = Field(
        ...,
        description=(
            "Secret key for JWT signing/verification (>=32 bytes). "
            "Stored as SecretStr so the value is never exposed in repr() or log output."
        ),
    )
    algorithm: str = Field("HS256", description="JWT algorithm (HS256, HS384, or HS512)")
    token_expiry: int = Field(3600, description="Token expiry in seconds")
    rotation_window_fraction: float = Field(
        default=0.0,
        ge=0.0,
        le=0.9,
        description=(
            "bearer_token_enhanced only: when less than this fraction of a token's lifetime "
            "remains, the response carries a replacement in X-ORB-Replacement-Token. 0 disables "
            "rotation. A client that ignores the header loses access shortly after the window "
            "opens."
        ),
    )
    max_session_seconds: Optional[int] = Field(
        default=None,
        ge=1,
        description=(
            "bearer_token_enhanced only: rotation stops this many seconds after the original "
            "login (default: 8 times token_expiry)."
        ),
    )
    failed_attempts_per_minute: int = Field(
        default=20,
        ge=0,
        description=(
            "bearer_token only: rejected tokens per client address and minute after which "
            "further rejections get a generic throttle message. A valid token is always "
            "accepted. 0 disables the limit."
        ),
    )

    @field_validator("secret_key", mode="after")
    @classmethod
    def _reject_unexpanded_secret_key(cls, value: SecretStr) -> SecretStr:
        """Fail when the key still holds a ``${VAR}`` placeholder for an unset variable."""
        reject_unexpanded_placeholder(
            value.get_secret_value(), "server.auth.bearer_token.secret_key"
        )
        return value

    @field_validator("algorithm")
    @classmethod
    def _validate_algorithm(cls, value: str) -> str:
        """Restrict to HMAC algorithms; explicitly reject 'none' and unknown values."""
        if value.lower() == "none":
            raise ValueError(
                "Algorithm 'none' is not permitted — it disables signature verification."
            )
        if value not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"Unsupported JWT algorithm {value!r}. "
                f"Allowed values: {sorted(_ALLOWED_JWT_ALGORITHMS)}"
            )
        return value


class IAMAuthSubConfig(BaseModel):
    """Typed sub-configuration for AWS IAM auth strategy.

    **Security note — assume_permissions:**
    Setting ``assume_permissions=True`` bypasses real AWS IAM evaluation and grants
    every action in ``required_actions`` to any authenticated principal.  This is a
    deliberate development/testing escape hatch and MUST NOT be enabled in production.
    The IAMAuthStrategy enforces this by requiring the environment variable
    ``ORB_IAM_ASSUME_PERMISSIONS_DEV_ONLY=true`` to be set alongside the config flag;
    without it the flag is ignored and permissions are denied by default.

    **Security note — admin_arns:**
    ``admin_arns`` is an explicit allowlist of fully-qualified AWS ARNs that are
    granted the ``admin`` role.  ARNs are compared using **exact equality** after
    normalising both sides to lowercase.  Do NOT rely on the default
    ``admin_role_patterns`` mechanism for production deployments — it grants admin to
    any principal whose resource-name segment matches a short pattern string (e.g.
    ``"Admin"``), which does not scope to a specific AWS account.  Use ``admin_arns``
    to bind admin access to specific, account-scoped principals instead.
    """

    model_config = ConfigDict(extra="forbid")

    region: str = Field("us-east-1", description="AWS region")
    profile: Optional[str] = Field(None, description="AWS profile")
    required_actions: list[str] = Field(default_factory=list, description="Required IAM actions")
    assume_permissions: bool = Field(
        False,
        description=(
            "DEV/TEST ONLY — grant all required_actions without AWS evaluation. "
            "Has no effect unless ORB_IAM_ASSUME_PERMISSIONS_DEV_ONLY=true is also set."
        ),
    )
    admin_arns: list[str] = Field(
        default_factory=list,
        description=(
            "Explicit allowlist of fully-qualified ARNs that receive the admin role. "
            "Matched by exact equality (case-normalised) against the caller ARN returned "
            "by sts:GetCallerIdentity.  When non-empty this list is the COMPLETE set of "
            "admin principals — the unconditional :root grant does NOT apply.  Include "
            "the root ARN explicitly (e.g. 'arn:aws:iam::123456789012:root') if root "
            "must have admin access.  When empty, the legacy name-pattern + :root "
            "fallback is used instead."
        ),
    )


def _require_https(value: Optional[str], field_name: str) -> Optional[str]:
    """Reject a URL that is not https; None passes through for optional fields."""
    if value is not None and not value.lower().startswith("https://"):
        raise ValueError(f"{field_name} must use https://")
    return value


class CognitoAuthSubConfig(BaseModel):
    """Typed sub-configuration for AWS Cognito auth strategy."""

    model_config = ConfigDict(extra="forbid")

    user_pool_id: str = Field("", description="Cognito User Pool ID")
    client_id: str = Field("", description="Cognito App Client ID")
    region: str = Field("us-east-1", description="AWS region")
    jwks_url: Optional[str] = Field(None, description="JWKS URL (auto-generated if omitted)")

    @field_validator("jwks_url")
    @classmethod
    def _require_https_jwks_url(cls, value: Optional[str]) -> Optional[str]:
        """Signing keys must only be fetched over TLS."""
        return _require_https(value, "jwks_url")


class ServiceAccountJWTSubConfig(BaseModel):
    """Typed sub-configuration for the service_account_jwt auth strategy."""

    model_config = ConfigDict(extra="forbid")

    jwks_url: str = Field(..., description="https URL of the issuer's JWKS document")
    issuer: str = Field(..., min_length=1, description="Required `iss` claim value")
    audience: str = Field(..., min_length=1, description="Required `aud` claim value")
    roles_claim: str = Field(
        default="roles", min_length=1, description="Claim that carries the roles"
    )

    @field_validator("jwks_url")
    @classmethod
    def _require_https_jwks_url(cls, value: str) -> str:
        """Signing keys must only be fetched over TLS."""
        return _require_https(value, "jwks_url")  # type: ignore[return-value]  # non-None in, non-None out


class OIDCSubConfig(BaseModel):
    """Typed sub-configuration for the oidc auth strategy."""

    model_config = ConfigDict(extra="forbid")

    issuer: str = Field(..., min_length=1, description="https issuer URL; also the `iss` claim")
    audience: str = Field(..., min_length=1, description="Required `aud` claim value")
    roles_claim: str = Field(default="roles", min_length=1, description="Claim with the roles")
    jwks_uri_override: Optional[str] = Field(
        default=None,
        description="https key-set URL to use instead of the one in the discovery document",
    )

    @field_validator("issuer")
    @classmethod
    def _require_https_issuer(cls, value: str) -> str:
        """Discovery and keys must only be fetched over TLS."""
        return _require_https(value, "issuer")  # type: ignore[return-value]  # non-None in, non-None out

    @field_validator("jwks_uri_override")
    @classmethod
    def _require_https_override(cls, value: Optional[str]) -> Optional[str]:
        """Signing keys must only be fetched over TLS."""
        return _require_https(value, "jwks_uri_override")


_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class ApiKeyEntry(BaseModel):
    """One accepted API key, stored as the SHA-256 digest of the key."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: str = Field(..., min_length=1, max_length=64, description="Identifier used in logs")
    sha256: str = Field(..., description="Hex SHA-256 digest of the key (64 characters)")
    roles: list[str] = Field(default_factory=lambda: ["viewer"], description="Roles of the key")

    @field_validator("sha256")
    @classmethod
    def _require_hex_digest(cls, value: str) -> str:
        """Store digests only; a pasted plaintext key is refused without echoing it."""
        if not _SHA256_HEX_RE.match(value):
            raise ValueError("sha256 must be the 64-character hex SHA-256 digest of the key")
        return value.lower()


class ApiKeySubConfig(BaseModel):
    """Typed sub-configuration for the api_key auth strategy.

    Generate keys with ``secrets.token_urlsafe(32)``; storing a plain digest
    relies on the keys being high-entropy.
    """

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    keys: list[ApiKeyEntry] = Field(
        default_factory=list,
        description="Accepted keys; may be empty only when auth.local_login is enabled",
    )

    @field_validator("keys")
    @classmethod
    def _reject_duplicate_ids(cls, value: list[ApiKeyEntry]) -> list[ApiKeyEntry]:
        ids = [entry.id for entry in value]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate api key id")
        return value


class ClientCertSubConfig(BaseModel):
    """Typed sub-configuration for the client_cert auth strategy.

    ``trusted_proxies`` lists the socket peers allowed to supply
    ``X-Forwarded-Client-Cert``.  It is independent of ``server.trusted_proxies``,
    which only decides whose ``X-Forwarded-For`` is believed for client addresses.
    """

    model_config = ConfigDict(extra="forbid")

    trusted_proxies: list[str] = Field(
        default_factory=list,
        description="Direct peers whose X-Forwarded-Client-Cert header is honoured",
    )
    identity_roles: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Roles by certificate identity (URI SAN, else subject common name)",
    )
    default_roles: list[str] = Field(
        default_factory=lambda: ["viewer"], description="Roles for identities not listed"
    )


class LocalLoginConfig(BaseModel):
    """Browser login with one local admin account (``auth.local_login``)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=False, description="Enable the local admin login")
    session_ttl_seconds: int = Field(
        default=3600, ge=60, le=86400, description="Lifetime of a login session"
    )
    cookie_name: str = Field(default="orb_session", min_length=1, description="Session cookie name")
    login_attempts_per_minute: int = Field(
        default=10, ge=1, description="Login attempts per client address and minute"
    )
    persist_credential: bool = Field(
        default=True,
        description="Store the admin password hash in the config directory (else keep it in memory)",
    )
    max_body_bytes: int = Field(
        default=2048, ge=64, description="Largest accepted login request body"
    )


class ProviderAuthSubConfig(BaseModel):
    """Typed sub-configuration for provider-specific auth strategies."""

    model_config = ConfigDict(extra="forbid")

    iam: Optional[IAMAuthSubConfig] = Field(None, description="IAM auth sub-configuration")
    cognito: Optional[CognitoAuthSubConfig] = Field(
        None, description="Cognito auth sub-configuration"
    )


_NO_AUTH_STRATEGIES: frozenset[str | None] = frozenset({"none", "", None})


class AuthConfig(BaseModel):
    """Authentication configuration."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    enabled: bool = Field(True, description="Enable authentication")
    strategy: str = Field(
        "none",
        description=(
            "Authentication strategy (none, bearer_token, bearer_token_enhanced, iam, cognito, "
            "service_account_jwt, oidc, api_key, client_cert)"
        ),
    )

    # Bearer token configuration
    bearer_token: Optional[BearerTokenAuthSubConfig] = Field(
        None, description="Bearer token strategy configuration"
    )

    service_account_jwt: Optional[ServiceAccountJWTSubConfig] = Field(
        default=None, description="Service-account JWT strategy configuration"
    )

    oidc: Optional[OIDCSubConfig] = Field(default=None, description="OIDC strategy configuration")

    api_key: Optional[ApiKeySubConfig] = Field(
        default=None, description="API key strategy configuration"
    )

    client_cert: Optional[ClientCertSubConfig] = Field(
        default=None, description="Client certificate strategy configuration"
    )

    local_login: LocalLoginConfig = Field(
        default_factory=LocalLoginConfig,  # type: ignore[arg-type]  # pydantic accepts a model class as default_factory
        description="Local admin browser login",
    )

    # OAuth configuration (kept as untyped dict for forward compatibility)
    oauth: Optional[dict[str, Any]] = Field(None, description="OAuth strategy configuration")

    # Provider-specific auth configurations
    provider_auth: Optional[ProviderAuthSubConfig] = Field(
        None, description="Provider-specific auth configuration"
    )

    @model_validator(mode="after")
    def _reject_enabled_with_no_strategy(self) -> "AuthConfig":
        """Fail hard when auth.enabled=True but no real strategy is configured.

        The "none" strategy (NoAuthStrategy) is a pass-through that grants every
        anonymous caller permissions=["*"].  Combining it with enabled=True is a
        silent fail-open: the server advertises "auth is on" while enforcing
        nothing.  Any construction that would produce this combination is a
        misconfiguration and is rejected at build time so the error surfaces
        immediately rather than at request time.

        To run with authentication disabled, use AuthConfig(enabled=False)
        explicitly.  To enable auth, also set strategy to a real strategy name
        (e.g. "bearer_token", "iam", "cognito").
        """
        if self.enabled and self.strategy in _NO_AUTH_STRATEGIES:
            raise ValueError(
                "auth.enabled=True requires a real authentication strategy. "
                f"Got strategy={self.strategy!r}, which is a pass-through that enforces nothing. "
                "Either set enabled=False (to disable auth explicitly) "
                "or set strategy to a real strategy name "
                "(e.g. 'bearer_token', 'bearer_token_enhanced', 'iam', 'cognito')."
            )
        return self

    @model_validator(mode="after")
    def _check_local_login(self) -> "AuthConfig":
        """Local login needs authentication on; it is the only reason api_key may have no keys."""
        if self.local_login.enabled and not self.enabled:
            raise ValueError(
                "auth.local_login.enabled=true requires auth.enabled=true; "
                "local login would otherwise have nothing to protect."
            )
        if self.api_key is not None and not self.api_key.keys and not self.local_login.enabled:
            raise ValueError(
                "auth.api_key needs at least one key unless auth.local_login.enabled is true."
            )
        return self


class CORSConfig(BaseModel):
    """CORS configuration.

    The default ``origins`` value is intentionally restrictive
    (``["http://localhost:8000"]``) — the single-origin embedded-mode default.
    Operators who bind the server to ``0.0.0.0`` (network exposure) MUST also
    update ``origins`` and ``trusted_hosts`` to the actual client origins they
    want to permit.

    **Security note — credentials + wildcard origin:**
    The combination of ``credentials=True`` and ``origins=["*"]`` is rejected at
    validation time.  Browsers refuse to honour ``Access-Control-Allow-Credentials:
    true`` when the server responds with ``Access-Control-Allow-Origin: *``
    (the spec requires an explicit origin in that case).  Accepting this combo
    silently would produce a configuration that either breaks browsers or, in
    environments where the restriction is relaxed, grants credential access to
    any origin.
    """

    enabled: bool = Field(True, description="Enable CORS")
    origins: list[str] = Field(
        ["http://localhost:8000"],
        description=(
            "Allowed CORS origins.  Default is single-origin embedded-mode. "
            "Operators binding to 0.0.0.0 MUST set this to the actual client origins "
            "they trust; leaving the default while network-exposing the server will "
            "block all cross-origin browser requests from non-loopback clients."
        ),
    )
    methods: list[str] = Field(
        ["GET", "POST", "PUT", "DELETE", "OPTIONS"], description="Allowed methods"
    )
    headers: list[str] = Field(["*"], description="Allowed headers")
    credentials: bool = Field(False, description="Allow credentials")

    @model_validator(mode="after")
    def _reject_credentials_with_wildcard_origin(self) -> "CORSConfig":
        """Reject insecure combinations of allow_credentials=True with wildcard origins/headers.

        Browsers reject ``Access-Control-Allow-Credentials: true`` when the
        server sends ``Access-Control-Allow-Origin: *``.  Beyond the bare ``*``
        case, this validator also catches:

        - Whitespace-padded wildcards (e.g. ``" * "`` or ``"  *"``)
        - Subdomain/path wildcards (any origin containing ``*``, e.g.
          ``"https://*.example.com"``) — browsers reject credentials with any
          wildcard origin pattern, not just a bare ``*``
        - ``headers=["*"]`` with ``credentials=True`` — the spec forbids
          ``Access-Control-Allow-Headers: *`` when credentials are in play

        When ``credentials=False`` (the default) none of these restrictions apply.
        """
        if not self.credentials:
            return self

        # Check each origin: strip whitespace and reject any that contain '*'.
        for origin in self.origins:
            if "*" in origin.strip():
                raise ValueError(
                    "cors.credentials=true is incompatible with cors.origins containing "
                    f"a wildcard pattern (got {origin!r}). "
                    "Browsers refuse to send credentials to wildcard origins, including "
                    "subdomain wildcards like 'https://*.example.com'. "
                    "Replace wildcard entries with the explicit origins you want to permit, "
                    "or set cors.credentials=false if credentials are not needed."
                )

        # headers=["*"] with credentials is also forbidden by the CORS spec.
        if "*" in self.headers:
            raise ValueError(
                "cors.credentials=true is incompatible with cors.headers containing '*'. "
                "The CORS spec forbids 'Access-Control-Allow-Headers: *' when credentials "
                "are in play.  List the specific request headers you want to allow, "
                "or set cors.credentials=false if credentials are not needed."
            )

        return self


class DocsConfig(BaseModel):
    """Configuration for the interactive API documentation endpoints.

    When ``require_auth`` is True (the default) and ``server.auth.enabled`` is
    also True, the ``/docs``, ``/redoc``, and ``/openapi.json`` endpoints are
    protected by the auth middleware just like any other API endpoint.

    Set ``require_auth=False`` (or keep ``server.auth.enabled=False``) to leave
    the docs endpoints public — useful for open-source deployments or clusters
    that are not externally reachable.
    """

    model_config = ConfigDict(extra="forbid")

    require_auth: bool = Field(
        True,
        description=(
            "Gate /docs, /redoc, and /openapi.json behind authentication when "
            "auth is enabled.  When False (or when auth is globally disabled) "
            "these endpoints remain publicly accessible.  Default True so that "
            "enabling auth does not accidentally expose the full route map."
        ),
    )


_DNS_LABEL = r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$"


class LeaderElectionConfig(BaseModel):
    """Kubernetes Lease leader election for the background request reconciler.

    Durations are whole seconds because the Lease API stores ``leaseDurationSeconds``
    as an integer. A replica keeps the Lease only while it renews within
    ``renew_deadline``, which must end before ``lease_duration`` so the old leader
    stops before any other replica can take over.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(False, description="Run the request reconciler only on the Lease holder")
    lease_name: str = Field(
        "orb-reconciler",
        pattern=_DNS_LABEL,
        description="Lease name; one name per ORB release in a namespace",
    )
    namespace: Optional[str] = Field(
        None,
        pattern=_DNS_LABEL,
        description="Lease namespace (default: the pod's own namespace)",
    )
    identity: Optional[str] = Field(
        None, min_length=1, description="Holder identity (default: the pod name)"
    )
    lease_duration: int = Field(
        15, ge=1, description="Seconds a record is honoured after its last change"
    )
    renew_deadline: int = Field(
        10, ge=1, description="Seconds a leader may fail to renew before stepping down"
    )
    retry_period: float = Field(2.0, gt=0, description="Seconds between election attempts")

    @model_validator(mode="after")
    def _check_ordering(self) -> "LeaderElectionConfig":
        if not self.retry_period < self.renew_deadline < self.lease_duration:
            raise ValueError(
                "leader_election requires retry_period < renew_deadline < lease_duration"
            )
        return self


class ServerConfig(BaseModel):
    """REST API server configuration."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    enabled: bool = Field(False, description="Enable REST API server")
    # Bind to loopback by default; operators who need network exposure must
    # explicitly set host="0.0.0.0" AND update cors.origins / trusted_hosts.
    host: str = Field(
        "127.0.0.1",
        description="Server host (default loopback; use 0.0.0.0 for network exposure with explicit origins/trusted_hosts)",
    )
    port: int = Field(8000, description="Server port")
    workers: int = Field(1, description="Number of worker processes")
    reload: bool = Field(False, description="Enable auto-reload for development")
    log_level: str = Field("info", description="Server log level")
    access_log: bool = Field(True, description="Enable access logging")

    # Documentation
    docs_enabled: bool = Field(True, description="Enable API documentation")
    docs_url: str = Field("/docs", description="Swagger UI URL")
    redoc_url: str = Field("/redoc", description="ReDoc URL")
    openapi_url: str = Field("/openapi.json", description="OpenAPI schema URL")
    docs: DocsConfig = Field(
        default_factory=DocsConfig,  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="Documentation endpoint security settings",
    )

    leader_election: LeaderElectionConfig = Field(
        default_factory=LeaderElectionConfig,  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="Kubernetes Lease leader election for the request reconciler",
    )

    # Authentication and CORS
    #
    # Default: auth disabled.  The "none" strategy is a pass-through that grants
    # every anonymous caller permissions=["*"]; combining it with enabled=True
    # is silently fail-open.  Operators who want auth MUST set both enabled=True
    # AND a real strategy name in their config file.  A bare ServerConfig()
    # therefore boots with auth off (honest posture) rather than appearing to
    # have auth on while enforcing nothing.
    auth: AuthConfig = Field(
        default_factory=lambda: AuthConfig(enabled=False),  # type: ignore[call-arg]  # every field has a default; the checker's generated __init__ asks for the aliased names
        description="Authentication configuration",
    )
    cors: CORSConfig = Field(default_factory=CORSConfig, description="CORS configuration")  # type: ignore[arg-type]  # pydantic accepts a model class as default_factory; the checker wants a plain callable

    # Security
    require_https: bool = Field(False, description="Require HTTPS for all requests")
    hsts_max_age: int = Field(
        31536000,
        ge=0,
        description=(
            "max-age (seconds) for the Strict-Transport-Security header emitted when "
            "require_https=True. Defaults to 31536000 (1 year). Set to 0 to disable "
            "the max-age directive while keeping HTTPS enforcement."
        ),
    )
    trusted_hosts: list[str] = Field(
        ["localhost", "127.0.0.1", "::1", "testserver", "test"],
        description=(
            "Trusted Host header values.  Default allows loopback (IPv4 and IPv6) "
            "plus the ``testserver`` / ``test`` hostnames used by Starlette's "
            "TestClient and httpx AsyncClient(base_url=...) fixtures.  Operators "
            "binding to 0.0.0.0 MUST add their public hostname(s) here; any "
            "request whose Host header is not in this list will be rejected with 400."
        ),
    )
    trusted_proxies: list[str] = Field(
        default_factory=list,
        description="IP addresses of trusted reverse proxies. When set, X-Forwarded-For is only "
        "read if the direct client IP matches an entry in this list.",
    )

    # Performance
    request_timeout: int = Field(30, description="Request timeout in seconds")
    max_request_size: Optional[int] = Field(
        None,
        deprecated="max_request_size has no effect and will be removed in ORB 3.0",
        description="Ignored. Accepted so existing configurations keep loading.",
    )

    # Audit logging
    audit_log_enabled: bool = Field(True, description="Emit audit logs for mutating requests")
    audit_log_file: Optional[str] = Field(
        None,
        description=(
            "Path to a dedicated audit log file.  When set, a rotating JSON-line "
            "handler is attached to the 'orb.audit' logger so audit records are "
            "written to a separate file in addition to (or instead of) the root "
            "handlers.  When None, audit records flow through the root logging "
            "configuration (stdout/stderr in container deployments)."
        ),
    )

    # Rate limiting
    rate_limiting: RateLimitConfig = Field(
        default_factory=RateLimitConfig,  # type: ignore[arg-type]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="Token-bucket rate limiter configuration",
    )

    # Read-only mode
    read_only: bool = Field(
        False, description="Reject all mutating requests (POST, PUT, PATCH, DELETE) with HTTP 403"
    )

    # ── Process lifecycle (orb server start/stop/status) ─────────────────────
    # Paths are optional — when None the daemon module resolves them from
    # platform_dirs (ORB work/logs locations, honouring ORB_WORK_DIR and
    # ORB_LOG_DIR env vars). Override here to pin specific paths per deploy.
    pid_file: Optional[str] = Field(
        None,
        description=(
            "Path to the PID file written by 'orb server start' (daemon mode). "
            "Defaults to <work_dir>/server/orb-server.pid via platform_dirs."
        ),
    )
    log_file: Optional[str] = Field(
        None,
        description=(
            "Path to the combined stdout/stderr log file in daemon mode. "
            "Defaults to <log_dir>/orb-server.log via platform_dirs."
        ),
    )
    working_dir: Optional[str] = Field(
        None,
        description=(
            "Working directory for the daemon process (after chdir). "
            "Defaults to the ORB work_dir from platform_dirs."
        ),
    )
    stop_timeout_seconds: int = Field(
        10,
        description="Seconds to wait for SIGTERM before escalating to SIGKILL on stop",
    )

    @model_validator(mode="before")
    @classmethod
    def _warn_ignored_max_request_size(cls, data: Any) -> Any:
        """Tell the operator that max_request_size is no longer read."""
        if isinstance(data, dict) and data.get("max_request_size") is not None:
            from orb.infrastructure.logging.logger import get_logger

            get_logger(__name__).warning(
                "server.max_request_size is ignored and will be removed in ORB 3.0; "
                "remove it from the configuration"
            )
        return data

    @model_validator(mode="after")
    def _check_cors_origins_when_auth_enabled(self) -> "ServerConfig":
        """Reject configs that enable auth without specifying explicit CORS origins.

        When authentication is turned on, leaving CORS origins empty (the secure
        default) is fine — the browser will reject cross-origin preflight requests
        and you must explicitly allow only the UI origins you trust.  However,
        operators sometimes copy examples that have ``origins=['*']`` and forget to
        tighten them.  This validator surfaces the mistake at startup rather than
        silently accepting it.

        If you really need wildcard origins with auth (e.g. an internal API where all
        callers are trusted), set ``cors.origins=['*']`` explicitly — that documents
        the intentional choice.
        """
        if self.auth.enabled and self.cors.enabled and not self.cors.origins:
            raise ValueError(
                "auth.enabled=true requires cors.origins to be set explicitly. "
                "An empty origins list means the browser will block all cross-origin "
                "requests to authenticated endpoints.  "
                "Set cors.origins to the list of allowed UI origins, or use ['*'] "
                "only if you intentionally allow all origins."
            )
        return self
