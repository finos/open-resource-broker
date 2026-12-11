"""Dashboard login: the session token stays on the backend and is sent with every call."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import reflex as rx

from orb.ui import api_http
from orb.ui.state import AuthState


@pytest.fixture(autouse=True)
def _redirect(monkeypatch):
    monkeypatch.setattr(rx, "redirect", lambda path: ("redirect", path), raising=False)


def _state() -> AuthState:
    s = AuthState.__new__(AuthState)
    s.logged_in = False
    s.login_error = ""
    s.login_busy = False
    s._session_token = ""
    s._session_expires_at = 0.0
    s._csrf_token = ""
    return s


async def _login(s: AuthState, password: str = "pw"):
    return await s.login({"password": password})


class TestAuthState:
    def test_token_is_a_backend_only_variable(self):
        # Reflex serialises only variables without a leading underscore to the browser.
        names = [n for n in AuthState.__annotations__ if "token" in n or "expires" in n]
        assert names
        assert all(n.startswith("_") for n in names)

    @pytest.mark.asyncio
    async def test_login_keeps_the_token_in_backend_vars_only(self):
        s = _state()
        reply = {"token": "tok", "csrf_token": "csrf", "expires_at": time.time() + 600}
        with patch("orb.ui.state.api") as api:
            api.login = AsyncMock(return_value=reply)
            event = await _login(s)

        assert s._session_token == "tok"
        assert s.logged_in is True
        assert s.login_error == ""
        assert event == ("redirect", "/")

    @pytest.mark.asyncio
    async def test_wrong_password_shows_a_generic_error_and_stores_nothing(self):
        s = _state()
        with patch("orb.ui.state.api") as api:
            api.UnauthorizedError = api_http.UnauthorizedError
            api.login = AsyncMock(side_effect=api_http.UnauthorizedError())
            await _login(s, "wrong")

        assert s.login_error == "Invalid credentials"
        assert s._session_token == ""
        assert s.logged_in is False
        assert "wrong" not in s.login_error

    def test_unauthorized_clears_the_session_and_redirects(self):
        s = _state()
        s._session_token = "tok"
        s.logged_in = True

        with patch("orb.ui.state.api") as api:
            api.local_login_enabled.return_value = True
            event = s.handle_unauthorized()

        assert s._session_token == ""
        assert s.logged_in is False
        assert event is not None

    def test_login_is_required_only_when_local_login_is_on(self):
        s = _state()
        with patch("orb.ui.state.api") as api:
            api.local_login_enabled.return_value = False
            assert s.require_login() is None
            api.local_login_enabled.return_value = True
            assert s.require_login() is not None  # no session: redirect
            s._session_token = "tok"
            s._session_expires_at = time.time() - 1
            assert s.require_login() is not None  # expired: redirect
            s._session_token = "tok"
            s._session_expires_at = time.time() + 60
            assert s.require_login() is None
            assert s.logged_in is True


class TestHeaders:
    def test_session_token_is_sent_as_bearer_when_auth_is_on(self):
        with patch.object(api_http, "_auth_enabled", return_value=True):
            assert api_http._headers("tok")["Authorization"] == "Bearer tok"
            assert "Authorization" not in api_http._headers(None)

    def test_loopback_behaviour_is_unchanged_when_auth_is_off(self):
        with (
            patch.object(api_http, "_auth_enabled", return_value=False),
            patch.object(api_http, "_loopback_token", return_value="loop"),
        ):
            assert api_http._headers("tok")["Authorization"] == "Bearer loop"

    @pytest.mark.asyncio
    async def test_an_api_call_carries_the_token_and_401_raises(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["auth"] = request.headers.get("authorization")
            return httpx.Response(401 if seen["auth"] == "Bearer old" else 200, json={})

        def client(session_token=None):
            return httpx.AsyncClient(
                base_url="http://t",
                transport=httpx.MockTransport(handler),
                headers=api_http._headers(session_token),
            )

        with (
            patch.object(api_http, "_auth_enabled", return_value=True),
            patch.object(api_http, "_client", client),
        ):
            await api_http.get_dashboard_summary(session_token="live")
            assert seen["auth"] == "Bearer live"
            with pytest.raises(api_http.UnauthorizedError):
                await api_http.get_dashboard_summary(session_token="old")

    def test_no_warning_when_a_login_is_configured(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        auth = SimpleNamespace(enabled=True, local_login=SimpleNamespace(enabled=True))
        logger = MagicMock()

        api_http.warn_if_dashboard_unauthenticated(SimpleNamespace(auth=auth), logger)

        logger.warning.assert_not_called()


class TestStream:
    @pytest.mark.asyncio
    async def test_stream_closes_when_the_session_expires(self):
        async def fake_stream(url, headers=None, url_builder=None, fatal_statuses=()):
            assert headers is not None and headers["Authorization"] == "Bearer tok"
            yield "a", {}
            yield "b", {}

        with (
            patch.object(api_http, "_auth_enabled", return_value=True),
            patch("orb.ui.sse_client.stream_sse", fake_stream),
        ):
            events = [
                e
                async for e in api_http.subscribe_events(
                    session_token="tok", session_expires_at=time.time() - 1
                )
            ]

        assert events == []


def _machines_state():
    from orb.ui.pages.machines import MachinesState

    s = MachinesState.__new__(MachinesState)
    s.logged_in = True
    s._session_token = "tok"
    s._session_expires_at = time.time() + 60
    s._csrf_token = "csrf"
    s.status_filter = "all"
    s.provider_filter = "All"
    s.page_size = 50
    s.next_cursor = ""
    s.api_total_count = 0
    s.loading = False
    s.error = ""
    s.machines = []
    s.last_sync_time = ""
    s._normalize_visible_columns = lambda: None
    return s


class TestRejectedSessionOnPages:
    @pytest.mark.asyncio
    async def test_a_page_handler_ends_the_session_on_401(self):
        s = _machines_state()
        with (
            patch("orb.ui.pages.machines.api") as page_api,
            patch("orb.ui.state.api") as state_api,
        ):
            page_api.list_machines = AsyncMock(side_effect=api_http.UnauthorizedError())
            state_api.local_login_enabled.return_value = True
            result = await s.load()

        assert result == ("redirect", "/login")
        assert s._session_token == ""
        assert s.logged_in is False
        assert s.error == ""

    @pytest.mark.asyncio
    async def test_without_local_login_a_401_stays_an_inline_error(self):
        s = _machines_state()
        with (
            patch("orb.ui.pages.machines.api") as page_api,
            patch("orb.ui.state.api") as state_api,
        ):
            page_api.list_machines = AsyncMock(side_effect=api_http.UnauthorizedError("no"))
            state_api.local_login_enabled.return_value = False
            result = await s.load()

        assert result is None
        assert s._session_token == "tok"
        assert s.error.startswith("Failed to load machines")
