"""ORB REST client. Single async httpx client, typed wrappers per endpoint."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx

# Module-level token cache to avoid a file-read on every HTTP request.
# The cache is invalidated when the token file's mtime changes (e.g. after
# a daemon restart or token rotation via SIGHUP).
_cached_token: str | None = None
_cached_token_file: Path | None = None
_cached_token_mtime: float = 0.0

# Short-lived cache for the resolved auth.enabled flag. In split mode the
# API and the dashboard backend restart independently, so the value must be
# re-read periodically rather than resolved once per process. Failed
# resolutions are retried sooner than successful ones.
_AUTH_ENABLED_TTL_SECONDS = 30.0
_AUTH_ENABLED_FAILURE_TTL_SECONDS = 5.0


class _AuthEnabledCache:
    """Holds the last resolved ``auth.enabled`` value and when it goes stale."""

    def __init__(self) -> None:
        """Start with an empty cache."""
        self.value: bool | None = None
        self.expiry: float = 0.0

    def get(self, now: float) -> bool | None:
        """Return the cached value, or None when unset or expired."""
        if self.value is not None and now < self.expiry:
            return self.value
        return None

    def set(self, value: bool, expiry: float) -> None:
        """Cache the value until the expiry time."""
        self.value = value
        self.expiry = expiry

    def clear(self) -> None:
        """Drop the cached value."""
        self.value = None
        self.expiry = 0.0


_auth_enabled_cache = _AuthEnabledCache()

ORB_BASE_URL = os.getenv("ORB_BASE_URL", "http://localhost:8000")
# In embedded mode ORB is mounted at /orb inside the Reflex process, so the
# effective API root is /orb/api/v1 and health/info live at /orb/health etc.
# Override both env vars when talking to a standalone ORB served at root.
ORB_API_PREFIX = os.getenv("ORB_API_PREFIX", "/orb/api/v1")
ORB_ROOT_PREFIX = os.getenv("ORB_ROOT_PREFIX", "/orb")
TIMEOUT = httpx.Timeout(30.0, connect=5.0)

# Always request the canonical (snake_case) shape from ORB regardless of
# the server's active scheduler strategy. ORB exposes a per-request
# override via the X-ORB-Scheduler header (see
# orb.api.dependencies.get_request_formatter).
_DEFAULT_HEADERS = {"X-ORB-Scheduler": "default"}


def _loopback_token() -> str | None:
    """Return the loopback-admin token, using a module-level mtime cache.

    The UI backend runs in the same process (embedded mode) or on the same
    host (split mode) as ORB, so it can read the token file that
    ``server_daemon._write_token_file`` places next to the PID file.
    Sending the token as ``Authorization: Bearer <token>`` promotes UI
    calls from anonymous ``viewer`` to loopback ``admin`` — matching what
    ``orb server reload`` already does.

    The token file is only re-read when its mtime changes (``os.stat`` —
    one cheap syscall per request instead of a full file read).

    Returns None when the file is missing (auth disabled or foreground
    ``orb serve`` without daemon).  Callers fall back to unauthenticated
    requests, which still work for read-only endpoints.
    """
    global _cached_token, _cached_token_file, _cached_token_mtime

    # Cheap discovery — mirrors dev-tools flow: prefer the explicit env,
    # fall back to ``work/server/orb-server.token`` under platform-dirs.
    override = os.getenv("ORB_LOOPBACK_TOKEN_FILE")
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override))
    try:
        from orb.config.platform_dirs import get_work_location

        candidates.append(get_work_location() / "server" / "orb-server.token")
    except Exception:
        return _cached_token

    for token_file in candidates:
        try:
            if not token_file.is_file():
                continue
            current_mtime = os.stat(token_file).st_mtime
            if token_file == _cached_token_file and current_mtime == _cached_token_mtime:
                # File unchanged — return cached value.
                return _cached_token
            # File is new or has changed; re-read.
            token = token_file.read_text(encoding="ascii").strip()
            _cached_token = token if token else None
            _cached_token_file = token_file
            _cached_token_mtime = current_mtime
            return _cached_token
        except OSError:
            continue
    return None


def _auth_enabled() -> bool:
    """Return the configured ``server.auth.enabled`` value.

    Resolved through the container's ``ConfigurationManager``, the same object
    the server reads, so ``--config`` and ``ORB_CONFIG_FILE`` apply here too.

    With no ``server.auth`` section the value is ``ServerConfig``'s own
    default (auth off), exactly what the server enforces in that case.
    A resolution failure is logged and treated as "auth enabled", which
    withholds the loopback-admin token. The failure is not cached for long:
    it is retried after a few seconds.
    """
    now = time.monotonic()
    cached = _auth_enabled_cache.get(now)
    if cached is not None:
        return cached
    try:
        from orb.config.managers.configuration_manager import ConfigurationManager
        from orb.config.schemas.server_schema import ServerConfig
        from orb.infrastructure.di.container import get_container

        manager = get_container().get(ConfigurationManager)
        enabled = bool(manager.get_typed(ServerConfig).auth.enabled)
        ttl = _AUTH_ENABLED_TTL_SECONDS
    except Exception as exc:
        from orb.infrastructure.logging.logger import get_logger

        get_logger(__name__).warning(
            "Could not resolve server.auth.enabled; treating authentication as "
            "enabled and withholding the loopback token: %s",
            exc,
        )
        enabled = True
        ttl = _AUTH_ENABLED_FAILURE_TTL_SECONDS
    _auth_enabled_cache.set(enabled, now + ttl)
    return enabled


def local_login_enabled() -> bool:
    """Return True when ``server.auth.local_login`` is enabled (the dashboard needs a login)."""
    try:
        from orb.config.managers.configuration_manager import ConfigurationManager
        from orb.config.schemas.server_schema import ServerConfig
        from orb.infrastructure.di.container import get_container

        auth = get_container().get(ConfigurationManager).get_typed(ServerConfig).auth
        return bool(auth.enabled and auth.local_login.enabled)
    except Exception:
        return False


class UnauthorizedError(Exception):
    """The API refused the session (HTTP 401): it is missing, expired or ended."""


def warn_if_dashboard_unauthenticated(server_config: Any, logger: Any) -> None:
    """Log a warning when the dashboard runs under authentication without a login.

    The dashboard's backend client no longer escalates browser sessions to
    admin once ``auth.enabled`` is True. It forwards the logged-in user's
    session when ``auth.local_login`` is enabled and nothing otherwise, so
    without a login flow requests go through the configured auth strategy like
    any other caller and the dashboard is effectively read-only.
    """
    auth = getattr(server_config, "auth", None)
    if getattr(getattr(auth, "local_login", None), "enabled", False) is True:
        return
    if getattr(auth, "enabled", False):
        logger.warning(
            "Authentication is enabled, but the dashboard's backend client "
            "no longer escalates to admin on behalf of browser sessions. "
            "Dashboard requests go through the same auth as any other API "
            "caller and are rejected until a browser login flow is "
            "configured. The dashboard is effectively read-only under this "
            "configuration."
        )


def _headers(session_token: str | None = None) -> dict[str, str]:
    headers = dict(_DEFAULT_HEADERS)
    if _auth_enabled():
        # The caller's own session identifies them; a bearer request needs no CSRF token.
        if session_token:
            headers["Authorization"] = f"Bearer {session_token}"
    else:
        # The loopback-admin token promotes every call this client makes to
        # admin. That is only safe when the operator has not configured a
        # real auth strategy — otherwise every browser session reaching the
        # dashboard would silently inherit admin, regardless of who the
        # browser user actually is. When auth is enabled, calls go through
        # unauthenticated and are rejected by the normal auth strategy.
        token = _loopback_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers


def _client(session_token: str | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=ORB_BASE_URL,
        timeout=TIMEOUT,
        headers=_headers(session_token),
    )


def _check(response: httpx.Response) -> None:
    """Raise ``UnauthorizedError`` on 401 and ``HTTPStatusError`` on other failures."""
    if response.status_code == 401:
        raise UnauthorizedError("session rejected")
    response.raise_for_status()


async def _get(
    path: str, params: dict[str, Any] | None = None, session_token: str | None = None
) -> dict[str, Any]:
    async with _client(session_token) as c:
        r = await c.get(f"{ORB_API_PREFIX}{path}", params=params)
        _check(r)
        return r.json()


async def _post(
    path: str, json: dict[str, Any] | None = None, session_token: str | None = None
) -> dict[str, Any]:
    async with _client(session_token) as c:
        r = await c.post(f"{ORB_API_PREFIX}{path}", json=json)
        _check(r)
        return r.json()


async def _delete(path: str, session_token: str | None = None) -> dict[str, Any]:
    async with _client(session_token) as c:
        r = await c.delete(f"{ORB_API_PREFIX}{path}")
        _check(r)
        return r.json() if r.content else {}


async def _put(path: str, json: dict[str, Any], session_token: str | None = None) -> dict[str, Any]:
    async with _client(session_token) as c:
        r = await c.put(f"{ORB_API_PREFIX}{path}", json=json)
        _check(r)
        return r.json()


# Health/info — top-level endpoints, but prefixed by ORB_ROOT_PREFIX in
# embedded mode where ORB is mounted at /orb.
async def get_health(session_token: str | None = None) -> dict[str, Any]:
    async with _client(session_token=session_token) as c:
        r = await c.get(f"{ORB_ROOT_PREFIX}/health")
        _check(r)
        return r.json()


async def get_info(session_token: str | None = None) -> dict[str, Any]:
    async with _client(session_token=session_token) as c:
        r = await c.get(f"{ORB_ROOT_PREFIX}/info")
        _check(r)
        return r.json()


async def get_me(session_token: str | None = None) -> dict[str, Any]:
    async with _client(session_token=session_token) as c:
        r = await c.get(f"{ORB_ROOT_PREFIX}/api/v1/me")
        if r.status_code == 404:
            # /me endpoint not present yet — degrade gracefully with least privilege
            return {
                "username": "anonymous",
                "role": "viewer",
                "permissions": [],
            }
        _check(r)
        return r.json()


async def login(password: str) -> dict[str, Any]:
    """Log in as the local admin and return ``token``, ``csrf_token`` and ``expires_at``.

    The response cookie is ignored: the dashboard backend keeps the token itself
    and the browser never receives it. Raises ``UnauthorizedError`` for a wrong
    password.
    """
    async with _client() as c:
        r = await c.post(f"{ORB_API_PREFIX}/auth/login", json={"password": password})
        _check(r)
        return r.json()


async def logout(session_token: str | None) -> None:
    """End the session on the server. Failures are ignored: the caller discards it anyway."""
    if not session_token:
        return
    try:
        async with _client(session_token) as c:
            await c.post(f"{ORB_API_PREFIX}/auth/logout")
    except httpx.HTTPError as exc:
        from orb.infrastructure.logging.logger import get_logger

        get_logger(__name__).debug("Logout request failed: %s", type(exc).__name__)


# Machines
async def list_machines(
    status: str | None = None,
    provider_name: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session_token: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    elif offset:
        params["offset"] = offset
    if status:
        params["status"] = status
    if provider_name:
        params["provider_name"] = provider_name
    if q:
        params["q"] = q
    if sort:
        params["sort"] = sort
    return await _get("/machines/", params=params, session_token=session_token)


async def get_machine(machine_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _get(f"/machines/{machine_id}", session_token=session_token)


async def sync_machine(machine_id: str, session_token: str | None = None) -> dict[str, Any]:
    """Refresh a single machine from the provider.

    Hits GET /machines/{id}/status which performs a read-through sync —
    one DescribeInstances per call. Returns the updated MachineDTO plus
    ``synced: bool`` and optional ``sync_error`` in the response body.
    """
    return await _get(f"/machines/{machine_id}/status", session_token=session_token)


async def request_machines(
    body: dict[str, Any], session_token: str | None = None
) -> dict[str, Any]:
    return await _post("/machines/request", json=body, session_token=session_token)


async def return_machines(body: dict[str, Any], session_token: str | None = None) -> dict[str, Any]:
    return await _post("/machines/return", json=body, session_token=session_token)


# Requests
async def list_requests(
    status: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session_token: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    elif offset:
        params["offset"] = offset
    if status:
        params["status"] = status
    if q:
        params["q"] = q
    if sort:
        params["sort"] = sort
    return await _get("/requests/", params=params, session_token=session_token)


async def get_request(request_id: str, session_token: str | None = None) -> dict[str, Any]:
    # ORB exposes per-request detail under .../{id}/status (not .../{id}).
    return await _get(f"/requests/{request_id}/status", session_token=session_token)


async def get_request_timeline(request_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _get(f"/requests/{request_id}/timeline", session_token=session_token)


async def get_request_correlation(
    request_id: str, session_token: str | None = None
) -> dict[str, Any]:
    return await _get(f"/requests/{request_id}/correlation", session_token=session_token)


async def get_machine_history(machine_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _get(f"/machines/{machine_id}/history", session_token=session_token)


async def batch_get_request_status(
    request_ids: list[str], verbose: bool = True, session_token: str | None = None
) -> dict[str, Any]:
    """Read-through-sync a batch of requests in one POST.

    Server iterates ``request_ids`` and runs the same per-request sync
    path as ``GET /{id}/status`` against each. Per-id failures surface
    as ``{"request_id": ..., "error": ...}`` entries in the response
    list rather than failing the whole call.
    """
    return await _post(
        "/requests/status",
        json={"request_ids": request_ids, "verbose": verbose},
        session_token=session_token,
    )


async def list_return_requests(
    status: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session_token: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    elif offset:
        params["offset"] = offset
    if status:
        params["status"] = status
    if q:
        params["q"] = q
    if sort:
        params["sort"] = sort
    return await _get("/requests/return", params=params, session_token=session_token)


async def cancel_request(request_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _delete(f"/requests/{request_id}", session_token=session_token)


# Templates
async def list_templates(
    provider_api: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session_token: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    elif offset:
        params["offset"] = offset
    if provider_api:
        params["provider_api"] = provider_api
    if q:
        params["q"] = q
    if sort:
        params["sort"] = sort
    return await _get("/templates/", params=params, session_token=session_token)


async def get_template(template_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _get(f"/templates/{template_id}", session_token=session_token)


async def create_template(body: dict[str, Any], session_token: str | None = None) -> dict[str, Any]:
    return await _post("/templates/", json=body, session_token=session_token)


async def update_template(
    template_id: str, body: dict[str, Any], session_token: str | None = None
) -> dict[str, Any]:
    return await _put(f"/templates/{template_id}", json=body, session_token=session_token)


async def delete_template(template_id: str, session_token: str | None = None) -> dict[str, Any]:
    return await _delete(f"/templates/{template_id}", session_token=session_token)


async def validate_template(
    body: dict[str, Any], session_token: str | None = None
) -> dict[str, Any]:
    return await _post("/templates/validate", json=body, session_token=session_token)


async def refresh_templates(session_token: str | None = None) -> dict[str, Any]:
    return await _post("/templates/refresh", session_token=session_token)


async def generate_templates(
    body: dict[str, Any] | None = None, session_token: str | None = None
) -> dict[str, Any]:
    """Generate example templates for all (or a specific) provider.

    ``body`` defaults to ``{"all_providers": True}`` when omitted, which
    generates templates for every active provider without force-overwrite.
    """
    return await _post(
        "/templates/generate", json=body or {"all_providers": True}, session_token=session_token
    )


async def wipe_database(session_token: str | None = None) -> dict[str, Any]:
    """Truncate all ORB DB tables.

    Requires server config ``allow_destructive_admin=true`` and a
    non-production environment.  Sends the mandatory confirmation token so
    the server accepts the request.

    Raises:
        httpx.HTTPStatusError: 403 if the feature is disabled or env is
            production; 400 if the confirmation token is wrong (should
            not happen with this implementation).
    """
    return await _post(
        "/admin/database/wipe", json={"confirm": "WIPE"}, session_token=session_token
    )


async def init_orb(body: dict[str, Any], session_token: str | None = None) -> dict[str, Any]:
    """Initialize ORB: create config file, data directories, refresh templates.

    Requires server config ``allow_destructive_admin=true`` and a
    non-production environment.

    Raises:
        httpx.HTTPStatusError: 403 if the feature is disabled or env is
            production; 400 if the confirmation token is wrong.
    """
    # Merge the caller body first, then pin the confirmation token so a
    # caller-supplied "confirm" key can never override the mandatory INIT
    # token the server requires.
    payload = {**body, "confirm": "INIT"}
    return await _post("/admin/init", json=payload, session_token=session_token)


async def get_dashboard_summary(session_token: str | None = None) -> dict[str, Any]:
    """Return pre-rolled-up dashboard counts from the aggregate endpoint.

    Response shape::

        {
            "machines":  {"total": int, "by_status": {status: int}},
            "requests":  {"total": int, "in_flight": int, "by_status": {status: int}},
            "templates": {"total": int, "by_provider_api": {api: int}},
            "recent_activity": [{"request_id", "status", "request_type",
                                  "template_id", "created_at",
                                  "successful_count", "requested_count"}, ...],
        }

    Raises:
        httpx.HTTPStatusError: 404 if the /system/dashboard endpoint is not
            registered (e.g. the server is running an older version).
    """
    return await _get("/system/dashboard", session_token=session_token)


async def get_config(source: str | None = None, session_token: str | None = None) -> dict[str, Any]:
    """Return the full effective configuration tree.

    Pass ``source="file"`` to receive the raw on-disk dict before Pydantic
    hydration (used by the Config page to distinguish file-set keys from
    compiled-in defaults).
    """
    params: dict[str, Any] = {}
    if source:
        params["source"] = source
    return await _get("/config/", params=params if params else None, session_token=session_token)


async def get_config_value(key: str, session_token: str | None = None) -> Any:
    """Return a single configuration value by dot-notation key."""
    data = await _get(f"/config/{key}", session_token=session_token)
    return data.get("value")


async def set_config_value(
    key: str, value: Any, session_token: str | None = None
) -> dict[str, Any]:
    """Set a configuration value in memory.

    Returns the response dict including ``value``, ``persisted``, and ``note``.
    """
    return await _put(f"/config/{key}", json={"value": value}, session_token=session_token)


async def reload_config(session_token: str | None = None) -> dict[str, Any]:
    """Reload configuration from disk.

    Returns ``{"reloaded": true, "message": "..."}``.
    """
    return await _post("/admin/reload-config", session_token=session_token)


async def save_config(path: str | None = None, session_token: str | None = None) -> dict[str, Any]:
    """Persist in-memory config to disk.

    Returns ``{"persisted": true, "path": "<file_path>"}``.
    """
    body: dict[str, Any] = {}
    if path:
        body["path"] = path
    return await _post("/config/save", json=body, session_token=session_token)


async def get_config_sources(session_token: str | None = None) -> dict[str, Any]:
    """Return configuration source information."""
    return await _get("/config/sources", session_token=session_token)


async def get_provider_schemas(session_token: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Return all registered provider UI column schemas keyed by provider name.

    Calls ``GET /api/v1/providers/schemas`` which returns a versioned envelope::

        {"schema_version": 1, "schemas": {"aws": [UIColumnDescriptor, ...]}}

    Returns the inner ``schemas`` dict so callers receive the flat
    ``{provider_name: [columns]}`` mapping they expect.
    An empty dict is returned when the endpoint is absent or returns no data.
    """
    try:
        result = await _get("/providers/schemas", session_token=session_token)
        if isinstance(result, dict):
            # New versioned envelope — extract inner schemas dict.
            if "schemas" in result:
                inner = result["schemas"]
                return inner if isinstance(inner, dict) else {}
            # Legacy / unexpected shape — return as-is for backward compat.
            return result
        return {}
    except Exception:
        return {}


async def subscribe_events(
    event_types=None,
    since_seq: int | None = None,
    session_token: str | None = None,
    session_expires_at: float | None = None,
):
    """Yield (event_type, data) from the backend SSE stream.

    ``event_types`` is an optional iterable that filters server-side via
    ?type=a,b,c.

    ``since_seq`` seeds the reconnect cursor: the initial connection resumes
    from it (``?since_seq=``) so a page re-mount after a brief outage replays
    missed events. On every reconnect ``stream_sse`` rebuilds the URL via the
    ``url_builder`` below with the last SSE ``id:`` it saw, so events missed
    during a connection blip are replayed instead of silently dropped — the
    fix for status transitions being lost on reconnect.

    The session is checked when the stream connects. ``session_expires_at`` (epoch
    seconds) closes the stream when the session ends, so the caller reconnects
    with a fresh token; a rejected token raises ``UnauthorizedError``.
    """
    from .sse_client import stream_sse

    def _build_url(last_event_id: int | None) -> str:
        query: list[str] = []
        if event_types:
            query.append("type=" + ",".join(sorted(event_types)))
        # Prefer the freshest cursor: the id observed on the last open stream,
        # falling back to the caller-seeded since_seq for the very first connect.
        resume_from = last_event_id if last_event_id is not None else since_seq
        if resume_from is not None:
            query.append(f"since_seq={resume_from}")
        suffix = ("?" + "&".join(query)) if query else ""
        return f"{ORB_BASE_URL}{ORB_ROOT_PREFIX}/api/v1/events{suffix}"

    stream = stream_sse(
        _build_url(None),
        headers=_headers(session_token),
        url_builder=_build_url,
        fatal_statuses=(401,),
    )
    try:
        async for evt, data in stream:
            if session_expires_at is not None and time.time() >= session_expires_at:
                return
            yield evt, data
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            raise UnauthorizedError("session rejected") from exc
        raise
