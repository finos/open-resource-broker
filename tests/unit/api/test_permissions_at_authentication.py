"""Roles are expanded to permissions once, at authentication time."""

from __future__ import annotations

import time
from unittest.mock import patch

import jwt
import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from orb.api.dependencies import CurrentUser, get_current_user, require_role
from orb.api.middleware import auth_middleware
from orb.api.middleware.auth_middleware import AuthMiddleware
from orb.api.routers.me import router as me_router
from orb.infrastructure.auth.roles import ROLE_PERMISSIONS, expand_permissions
from orb.infrastructure.auth.strategy.bearer_token_strategy import BearerTokenStrategy

pytestmark = pytest.mark.unit

SECRET = "s" * 40


def _token(roles, permissions=None) -> str:
    now = int(time.time())
    payload = {"sub": "alice", "roles": roles, "iat": now, "exp": now + 600}
    if permissions is not None:
        payload["permissions"] = permissions
    return jwt.encode(payload, SECRET, algorithm="HS256")


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(
        AuthMiddleware, auth_port=BearerTokenStrategy(secret_key=SECRET), require_auth=True
    )
    app.include_router(me_router)

    @app.get("/state")
    def state(request: Request):
        return {
            "state": request.state.permissions,
            "result": request.state.auth_result.permissions,
        }

    @app.delete("/templates/{name}")
    def delete_template(name: str, _user: CurrentUser = Depends(require_role("admin"))):
        return {"deleted": name}

    return app


def _get(client: TestClient, path: str, token: str, method: str = "get"):
    return getattr(client, method)(path, headers={"Authorization": f"Bearer {token}"})


class TestExpandPermissions:
    def test_union_is_ordered_without_duplicates(self):
        result = expand_permissions(["operator"], ["read", "custom"])

        assert result == [*ROLE_PERMISSIONS["operator"], "custom"]

    def test_no_roles_gets_viewer_permissions(self):
        assert expand_permissions([], []) == ROLE_PERMISSIONS["viewer"]

    def test_anonymous_sentinel_is_not_a_role(self):
        assert expand_permissions(["anonymous"], []) == ROLE_PERMISSIONS["viewer"]

    def test_unknown_role_resolution_is_quiet(self, caplog):
        expand_permissions(["something-else"], [])

        assert "unknown role claim" not in caplog.text.lower()


class TestThroughTheMiddleware:
    def test_request_state_and_result_carry_the_union(self):
        client = TestClient(_app())

        body = _get(client, "/state", _token(["operator"], ["templates.read"])).json()

        expected = [*ROLE_PERMISSIONS["operator"], "templates.read"]
        assert body == {"state": expected, "result": expected}

    def test_expansion_runs_once_per_request(self):
        client = TestClient(_app())

        with patch.object(
            auth_middleware, "expand_permissions", wraps=expand_permissions
        ) as expand:
            _get(client, "/state", _token(["operator"]))

        assert expand.call_count == 1

    def test_me_reports_the_union_and_marks_permissions_advisory(self):
        client = TestClient(_app())

        body = _get(client, "/me/", _token(["viewer"], ["extra"])).json()

        assert body["permissions"] == ["read", "extra"]
        assert body["permissions_advisory"] is True

    def test_token_permission_does_not_grant_access(self):
        client = TestClient(_app())

        viewer = _get(
            client, "/templates/t1", _token(["viewer"], ["delete_template"]), method="delete"
        )
        admin = _get(client, "/templates/t1", _token(["admin"]), method="delete")

        assert viewer.status_code == 403
        assert admin.status_code == 200


def test_current_user_without_state_permissions_uses_the_role_list():
    assert CurrentUser(username="a", role="operator").permissions == ROLE_PERMISSIONS["operator"]


def test_get_current_user_reads_permissions_from_request_state():
    class _State:
        user_id = "alice"
        user_roles = ["viewer"]
        permissions = ["read", "extra"]

    class _Request:
        state = _State()

    assert get_current_user(_Request()).permissions == ["read", "extra"]  # type: ignore[arg-type]
