"""Session endpoints: login and logout."""

import json
from typing import Any, Optional

try:
    from fastapi import APIRouter, Request, Response, status
    from fastapi.responses import JSONResponse
except ImportError:
    raise ImportError("FastAPI routing requires: pip install orb-py[api]") from None

from orb.api.middleware._utils import get_real_client_ip
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.auth.admin_credential import (
    LoginBusy,
    hash_password,
    load_credential,
    verify_password_async,
)
from orb.infrastructure.auth.strategy.session_strategy import SESSION_USER
from orb.infrastructure.logging.logger import AuthAuditLogger, get_logger

router = APIRouter(prefix="/auth", tags=["Auth"])
login_router = APIRouter(prefix="/auth", tags=["Auth"])

_MAX_PASSWORD_LENGTH = 1024
_audit = AuthAuditLogger()
_dummy_hash: Optional[str] = None


def _unknown_user_hash() -> str:
    """A hash to verify against when no credential exists, so timing does not differ."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-password")
    return _dummy_hash


def _invalid() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid credentials"},
        headers={"Cache-Control": "no-store"},
    )


async def _read_password(request: Request, limit: int) -> Optional[str]:
    """Read the password from a JSON body, or None when the body is not acceptable.

    Raises:
        OverflowError: The body is larger than *limit* bytes.
    """
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > limit):
        raise OverflowError
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise OverflowError
    try:
        data = json.loads(bytes(body))
    except ValueError:
        return None
    password = data.get("password") if isinstance(data, dict) else None
    if not isinstance(password, str) or not password or len(password) > _MAX_PASSWORD_LENGTH:
        return None
    return password


def _clear_cookie(response: Response, name: str, secure: bool) -> None:
    response.delete_cookie(name, path="/", httponly=True, samesite="strict", secure=secure)


@login_router.post(
    "/login",
    operation_id="login",
    summary="Log in as the local admin",
    include_in_schema=True,
)
async def login(request: Request) -> Response:
    """Exchange the admin password for a session.

    The session is set as an HttpOnly cookie and the same token is returned in the
    response body for server-side callers. A browser must not read or store the body
    token. Every failure answers with the same generic message.
    """
    state = request.app.state
    config = state.local_login
    session = state.session_auth
    client_ip = get_real_client_ip(request, frozenset(state.trusted_proxies or []))
    path, method = request.url.path, request.method

    def failed(reason: str) -> JSONResponse:
        """Audit the failed login with *reason* and answer the generic 401."""
        _audit.log_auth_failure(
            client_ip=client_ip,
            path=path,
            method=method,
            reason=reason,
            user_id=SESSION_USER,
            auth_strategy="local_login",
        )
        return _invalid()

    try:
        password = await _read_password(request, config.max_body_bytes)
    except OverflowError:
        _audit.log_auth_failure(
            client_ip=client_ip,
            path=path,
            method=method,
            reason="BODY_TOO_LARGE",
            user_id=SESSION_USER,
            auth_strategy="local_login",
        )
        return JSONResponse(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            content={"detail": "Request body too large"},
            headers={"Cache-Control": "no-store"},
        )
    if password is None:
        return failed("INVALID")

    try:
        credential = load_credential()
    except ConfigurationError:
        return failed("CREDENTIAL_UNAVAILABLE")
    try:
        matched = await verify_password_async(
            password, credential.password_hash if credential else _unknown_user_hash()
        )
    except LoginBusy:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Login is busy, try again"},
            headers={"Retry-After": "2", "Cache-Control": "no-store"},
        )
    if credential is None or not matched:
        return failed("INVALID")

    # A session presented with the login is ended, never reused (session fixation).
    await session.end_presented(dict(request.headers))
    issued = session.issue()
    _audit.log_auth_success(
        user_id=SESSION_USER,
        client_ip=client_ip,
        path=path,
        method=method,
        auth_strategy="local_login",
    )
    response = JSONResponse(
        content={
            "token": issued["token"],
            "csrf_token": issued["csrf_token"],
            "expires_at": issued["expires_at"],
        },
        headers={"Cache-Control": "no-store"},
    )
    response.set_cookie(
        session.cookie_name,
        issued["token"],
        max_age=session.ttl_seconds,
        path="/",
        httponly=True,
        samesite="strict",
        secure=bool(getattr(state, "cookie_secure", False)),
    )
    return response


_logger = get_logger(__name__)


def _bearer_token(request: Request) -> Optional[str]:
    header = request.headers.get("authorization", "")
    return header[7:].strip() or None if header.startswith("Bearer ") else None


@router.post(
    "/logout",
    operation_id="logout",
    summary="End the current session",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def logout(request: Request) -> Response:
    """Revoke the bearer token used for this request.

    Strategies that cannot revoke credentials (API keys, client certificates) accept
    the call and revoke nothing. The call needs a valid credential like any other.
    """
    session = getattr(request.app.state, "session_auth", None)
    if session is not None and await session.end_presented(dict(request.headers)):
        response = Response(status_code=status.HTTP_204_NO_CONTENT)
        _clear_cookie(
            response,
            session.cookie_name,
            bool(getattr(request.app.state, "cookie_secure", False)),
        )
        return response
    token = _bearer_token(request)
    auth_port: Any = getattr(request.app.state, "auth_port", None)
    if token and auth_port is not None:
        try:
            await auth_port.revoke_token(token)
        except NotImplementedError:
            _logger.debug("The auth strategy does not support token revocation")
        except Exception as exc:
            _logger.error("Logout could not complete revocation: %s", type(exc).__name__)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
