"""Session endpoints: logout."""

from typing import Any, Optional

try:
    from fastapi import APIRouter, Request, Response, status
except ImportError:
    raise ImportError("FastAPI routing requires: pip install orb-py[api]") from None

from orb.infrastructure.logging.logger import get_logger

router = APIRouter(prefix="/auth", tags=["Auth"])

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
    token = _bearer_token(request)
    auth_port: Any = getattr(request.app.state, "auth_port", None)
    if token and auth_port is not None:
        try:
            await auth_port.revoke_token(token)
        except NotImplementedError:
            pass
        except Exception as exc:
            _logger.error("Logout could not revoke the token: %s", type(exc).__name__)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
