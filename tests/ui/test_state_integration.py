"""Phase 2 — state-integration + chaining tests.

Covers behaviours that need cross-state or yield-chain semantics:

1. yield / await chaining verified: filter setters reset pagination and trigger
   load — tested via mocked api calls on real (testable) state instances.
2. Substate inheritance sanity: provider_schemas visibility via Design C.
3. LocalStorage round-trip semantics for AppState sidebar + onboarding.
4. poll_health refactor: _poll_health_tick extracted and tested directly.
5. DashboardState fallback path: aggregate zero + list non-zero.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

# ---------------------------------------------------------------------------
# Harness helpers (mirrors test_state_load_more.py pattern)
# ---------------------------------------------------------------------------


def _make_testable_subclass(StateClass):
    """Return a subclass with no-op async context manager for ``async with self:``."""

    class _TestableState(StateClass):
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            return False

    _TestableState.__name__ = f"Testable{StateClass.__name__}"
    _TestableState.__qualname__ = _TestableState.__name__
    return _TestableState


# ---------------------------------------------------------------------------
# 1. yield / await chaining — filter setters reset pagination and call load
# ---------------------------------------------------------------------------


class TestMachinesStateFilterChaining:
    """MachinesState.set_status_filter and set_provider_filter reset cursors + call load."""

    def _make_state(self):
        from orb.ui.pages.machines import MachinesState

        TestableState = _make_testable_subclass(MachinesState)
        s = TestableState.__new__(TestableState)
        s.status_filter = "all"
        s.provider_filter = "All"
        s.next_cursor = "some-cursor"
        s.api_total_count = 42
        s.loading = False
        s.error = ""
        s.machines = []
        s.page_size = 200
        s.last_sync_time = ""
        s._normalize_visible_columns = lambda: None
        s.visible_columns = ""
        return s

    @pytest.mark.asyncio
    async def test_set_status_filter_resets_cursor_and_total(self):
        """After set_status_filter: next_cursor == '' and api_total_count == 0."""
        s = self._make_state()

        with patch("orb.ui.pages.machines.api") as mock_api:
            mock_api.list_machines = AsyncMock(
                return_value={"machines": [], "next_cursor": "", "total_count": 0}
            )
            await s.set_status_filter("running")

        assert s.next_cursor == ""
        assert s.api_total_count == 0
        assert s.status_filter == "running"

    @pytest.mark.asyncio
    async def test_set_status_filter_calls_load(self):
        """set_status_filter must call the API (i.e. trigger a load)."""
        s = self._make_state()

        with patch("orb.ui.pages.machines.api") as mock_api:
            mock_api.list_machines = AsyncMock(
                return_value={"machines": [{"machine_id": "i-123"}], "total_count": 1}
            )
            await s.set_status_filter("running")

        mock_api.list_machines.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_set_provider_filter_resets_cursor_and_total(self):
        """After set_provider_filter: next_cursor == '' and api_total_count == 0."""
        s = self._make_state()

        with patch("orb.ui.pages.machines.api") as mock_api:
            mock_api.list_machines = AsyncMock(
                return_value={"machines": [], "next_cursor": "", "total_count": 0}
            )
            await s.set_provider_filter("aws")

        assert s.next_cursor == ""
        assert s.api_total_count == 0
        assert s.provider_filter == "aws"

    @pytest.mark.asyncio
    async def test_set_provider_filter_calls_load(self):
        """set_provider_filter must trigger a list_machines call."""
        s = self._make_state()

        with patch("orb.ui.pages.machines.api") as mock_api:
            mock_api.list_machines = AsyncMock(return_value={"machines": [], "total_count": 0})
            await s.set_provider_filter("aws")

        mock_api.list_machines.assert_awaited_once()


class TestRequestsStateFilterChaining:
    """RequestsState.set_tab and set_provider_filter trigger load."""

    def _make_state(self):
        from orb.ui.pages.requests import RequestsState

        TestableState = _make_testable_subclass(RequestsState)
        s = TestableState.__new__(TestableState)
        s.tab = "all"
        s.provider_filter = "All"
        s.next_cursor = "cursor-r"
        s.api_total_count = 10
        s.loading = False
        s.error = ""
        s.requests = []
        s.page_size = 200
        s.last_refresh = ""
        s._normalize_visible_columns = lambda: None
        s.visible_columns = ""
        return s

    @pytest.mark.asyncio
    async def test_set_tab_yields_load(self):
        """set_tab is an async generator that yields RequestsState.load.

        We collect all yielded items and assert the last is RequestsState.load.
        """
        from orb.ui.pages.requests import RequestsState

        s = self._make_state()
        # set_tab yields RequestsState.load — collect the generator items
        gen = s.set_tab("complete")
        items = []
        async for item in gen:
            items.append(item)

        assert len(items) >= 1, "set_tab should yield at least one item"
        assert items[-1] is RequestsState.load

    @pytest.mark.asyncio
    async def test_set_tab_updates_tab_value(self):
        """set_tab must update self.tab before yielding."""
        s = self._make_state()

        gen = s.set_tab("failed")
        # Consume the generator (allows the body before yield to execute)
        async for _ in gen:
            pass

        assert s.tab == "failed"

    @pytest.mark.asyncio
    async def test_set_provider_filter_resets_cursors(self):
        """set_provider_filter resets next_cursor and api_total_count before load."""
        s = self._make_state()

        with patch("orb.ui.pages.requests.api") as mock_api:
            mock_api.list_requests = AsyncMock(return_value={"requests": [], "total_count": 0})
            await s.set_provider_filter("aws")

        assert s.next_cursor == ""
        assert s.api_total_count == 0
        assert s.provider_filter == "aws"


class TestRequestsStateSseLiveUpdates:
    """RequestsState live-updates request rows from the backend SSE stream.

    Covers ``_status_from_event`` payload extraction, ``_apply_request_status_event``
    row patching, and ``stream_status_events`` draining events from a mocked
    ``api.subscribe_events`` async generator.
    """

    def _make_state(self, requests=None):
        from orb.ui.pages.requests import RequestsState

        TestableState = _make_testable_subclass(RequestsState)
        s = TestableState.__new__(TestableState)
        s.requests = requests if requests is not None else []
        s._sse_started = False
        return s

    # --- _status_from_event -------------------------------------------------

    def test_status_from_event_status_changed(self):
        s = self._make_state()
        rid, status = s._status_from_event(
            "RequestStatusChangedEvent",
            {"request_id": "req-1", "new_status": "IN_PROGRESS"},
        )
        assert rid == "req-1"
        assert status == "in_progress"

    def test_status_from_event_completed_uses_completion_status(self):
        s = self._make_state()
        rid, status = s._status_from_event(
            "RequestCompletedEvent",
            {"request_id": "req-2", "completion_status": "complete"},
        )
        assert rid == "req-2"
        assert status == "complete"

    def test_status_from_event_failed_is_failed(self):
        s = self._make_state()
        rid, status = s._status_from_event(
            "RequestFailedEvent",
            {"request_id": "req-3", "error_message": "boom"},
        )
        assert rid == "req-3"
        assert status == "failed"

    def test_status_from_event_falls_back_to_aggregate_id(self):
        s = self._make_state()
        rid, _status = s._status_from_event(
            "RequestStatusChangedEvent",
            {"aggregate_id": "req-4", "new_status": "complete"},
        )
        assert rid == "req-4"

    def test_status_from_event_no_id_returns_empty(self):
        s = self._make_state()
        assert s._status_from_event("RequestStatusChangedEvent", {"new_status": "x"}) == ("", "")

    # --- _apply_request_status_event ---------------------------------------

    def test_apply_patches_matching_row_only(self):
        s = self._make_state(
            [
                {"request_id": "req-1", "status": "pending"},
                {"request_id": "req-2", "status": "pending"},
            ]
        )
        changed = s._apply_request_status_event(
            "RequestStatusChangedEvent",
            {"request_id": "req-1", "new_status": "in_progress"},
        )
        assert changed is True
        assert s.requests[0]["status"] == "in_progress"
        assert s.requests[1]["status"] == "pending"

    def test_apply_noop_when_status_unchanged(self):
        s = self._make_state([{"request_id": "req-1", "status": "in_progress"}])
        changed = s._apply_request_status_event(
            "RequestStatusChangedEvent",
            {"request_id": "req-1", "new_status": "in_progress"},
        )
        assert changed is False

    def test_apply_ignores_unknown_request(self):
        s = self._make_state([{"request_id": "req-1", "status": "pending"}])
        changed = s._apply_request_status_event(
            "RequestStatusChangedEvent",
            {"request_id": "req-999", "new_status": "complete"},
        )
        assert changed is False
        assert s.requests[0]["status"] == "pending"

    def test_apply_updates_counts_and_progress_not_just_status(self):
        """A status-transition event must refresh count/progress fields too.

        The row's progress bar and counts columns derive from
        ``successful_count`` / ``requested_count`` (see ``request_rows``).
        Patching only ``status`` would leave those stale, so the event's
        count fields must flow through to the row.
        """
        s = self._make_state(
            [
                {
                    "request_id": "req-1",
                    "status": "pending",
                    "requested_count": 4,
                    "successful_count": 0,
                }
            ]
        )
        changed = s._apply_request_status_event(
            "RequestStatusChangedEvent",
            {
                "request_id": "req-1",
                "new_status": "in_progress",
                "successful_count": 3,
                "requested_count": 4,
            },
        )
        assert changed is True
        row = s.requests[0]
        assert row["status"] == "in_progress"
        # Counts advanced with the status transition — not left at 0.
        assert row["successful_count"] == 3
        assert row["requested_count"] == 4

    def test_apply_completed_event_derives_fulfilled_count_from_machine_ids(self):
        """A completed event without an explicit count derives it from machine_ids."""
        s = self._make_state(
            [
                {
                    "request_id": "req-1",
                    "status": "in_progress",
                    "requested_count": 2,
                    "successful_count": 0,
                }
            ]
        )
        changed = s._apply_request_status_event(
            "RequestCompletedEvent",
            {
                "request_id": "req-1",
                "completion_status": "complete",
                "machine_ids": ["m-1", "m-2"],
            },
        )
        assert changed is True
        row = s.requests[0]
        assert row["status"] == "complete"
        # Progress reaches its final value: 2 machines fulfilled.
        assert row["successful_count"] == 2
        assert row["machine_ids"] == ["m-1", "m-2"]

    def test_apply_counts_only_change_patches_row_even_if_status_same(self):
        """When only counts change (status unchanged), the row is still patched."""
        s = self._make_state(
            [
                {
                    "request_id": "req-1",
                    "status": "in_progress",
                    "requested_count": 4,
                    "successful_count": 1,
                }
            ]
        )
        changed = s._apply_request_status_event(
            "RequestStatusChangedEvent",
            {
                "request_id": "req-1",
                "new_status": "in_progress",
                "successful_count": 2,
            },
        )
        assert changed is True
        assert s.requests[0]["successful_count"] == 2

    # --- stream_status_events (drains the SSE generator) -------------------

    @pytest.mark.asyncio
    async def test_stream_status_events_applies_three_events_in_order(self):
        """Emit 3 status events; assert all 3 patch the list in order."""
        s = self._make_state(
            [
                {"request_id": "req-1", "status": "pending"},
                {"request_id": "req-2", "status": "pending"},
            ]
        )

        async def _fake_subscribe(event_types=None, session_token=None, session_expires_at=None):
            yield "RequestStatusChangedEvent", {"request_id": "req-1", "new_status": "in_progress"}
            yield "RequestStatusChangedEvent", {"request_id": "req-2", "new_status": "in_progress"}
            yield "RequestCompletedEvent", {"request_id": "req-1", "completion_status": "complete"}

        with patch("orb.ui.pages.requests.api") as mock_api:
            mock_api.subscribe_events = _fake_subscribe
            await s.stream_status_events()

        by_id = {r["request_id"]: r["status"] for r in s.requests}
        assert by_id["req-1"] == "complete"
        assert by_id["req-2"] == "in_progress"
        assert s._sse_started is False

    @pytest.mark.asyncio
    async def test_stream_status_events_replay_truncated_triggers_full_reload(self):
        """A replay_truncated sentinel makes the stream re-fetch the whole list.

        On reconnect after a gap too large to replay incrementally, the server
        sends replay_truncated. The row-update path must full-reload rather than
        rely on stale incremental state — so a row stuck in_progress after a
        missed terminal event self-heals to its true (terminal) status.
        """
        s = self._make_state(
            [
                # Locally stuck in_progress (terminal event was missed).
                {"request_id": "req-1", "status": "in_progress"},
            ]
        )
        s.tab = "all"
        s.page_size = 200
        s.next_cursor = ""
        s.api_total_count = 0
        s.last_refresh = ""

        async def _fake_subscribe(event_types=None, session_token=None, session_expires_at=None):
            yield "replay_truncated", {"type": "replay_truncated", "since": 1, "seq_id": 0}

        async def _fake_list_requests(status=None, limit=200, session_token=None):
            # Server truth: req-1 actually completed while we were disconnected.
            return {
                "requests": [
                    {"request_id": "req-1", "status": "complete", "created_at": "2026-01-01"}
                ],
                "next_cursor": "",
                "total_count": 1,
            }

        with patch("orb.ui.pages.requests.api") as mock_api:
            mock_api.subscribe_events = _fake_subscribe
            mock_api.list_requests = _fake_list_requests
            await s.stream_status_events()

        # The stuck row was reconciled to its true terminal status via reload.
        by_id = {r["request_id"]: r["status"] for r in s.requests}
        assert by_id["req-1"] == "complete"
        assert s._sse_started is False

    @pytest.mark.asyncio
    async def test_reconnect_replay_updates_stuck_row_to_terminal(self):
        """End-to-end: blip → missed terminal transition → reconnect replay →
        row moves from in_progress to its terminal status (not left stuck).

        The reconnect replay surfaces the previously-missed terminal event
        through the same generator the live stream uses, so draining it patches
        the row exactly as a live event would — the row self-heals without a
        manual refresh.
        """
        s = self._make_state([{"request_id": "req-1", "status": "in_progress"}])

        async def _fake_subscribe(event_types=None, session_token=None, session_expires_at=None):
            # After reconnect, the server replays the terminal event the client
            # missed during the outage (it carried an id: so since_seq resumed).
            yield (
                "RequestCompletedEvent",
                {
                    "request_id": "req-1",
                    "completion_status": "complete",
                    "machine_ids": ["m-1"],
                },
            )

        with patch("orb.ui.pages.requests.api") as mock_api:
            mock_api.subscribe_events = _fake_subscribe
            await s.stream_status_events()

        assert s.requests[0]["status"] == "complete"
        # Progress reached its final value from the replayed event.
        assert s.requests[0]["successful_count"] == 1

    @pytest.mark.asyncio
    async def test_stream_status_events_single_flight_guard(self):
        """A second concurrent subscriber returns immediately (guarded)."""
        s = self._make_state([{"request_id": "req-1", "status": "pending"}])
        s._sse_started = True

        called = False

        async def _fake_subscribe(event_types=None, session_token=None, session_expires_at=None):
            nonlocal called
            called = True
            if False:  # pragma: no cover - generator with no yields
                yield

        with patch("orb.ui.pages.requests.api") as mock_api:
            mock_api.subscribe_events = _fake_subscribe
            await s.stream_status_events()

        assert called is False, "guarded subscriber must not open a second stream"


class TestTemplatesStateFilterChaining:
    """TemplatesState.set_provider_filter triggers load; set_filter is client-side."""

    def _make_state(self):
        from orb.ui.pages.templates import TemplatesState

        TestableState = _make_testable_subclass(TemplatesState)
        s = TestableState.__new__(TestableState)
        s.active_filter = "All"
        s.provider_filter = "All"
        s.loading = False
        s.error = ""
        s.templates = []
        s.page_size = 200
        s.last_refresh = ""
        s.next_cursor = ""
        s.api_total_count = 0
        s._normalize_visible_columns = lambda: None
        s.visible_columns = ""
        return s

    def test_set_filter_updates_active_filter(self):
        """set_filter is synchronous and only updates active_filter (client-side)."""
        s = self._make_state()
        s.set_filter("aws")
        assert s.active_filter == "aws"

    def test_set_filter_all_clears_filter(self):
        """set_filter('All') resets to no-filter state."""
        s = self._make_state()
        s.set_filter("aws")
        s.set_filter("All")
        assert s.active_filter == "All"

    @pytest.mark.asyncio
    async def test_set_provider_filter_calls_load(self):
        """set_provider_filter must trigger the API list call."""
        s = self._make_state()

        with patch("orb.ui.pages.templates.api") as mock_api:
            mock_api.list_templates = AsyncMock(return_value={"templates": [], "total_count": 0})
            await s.set_provider_filter("aws")

        mock_api.list_templates.assert_awaited_once()
        assert s.provider_filter == "aws"


# ---------------------------------------------------------------------------
# 2. Substate inheritance sanity — provider_schemas visibility
# ---------------------------------------------------------------------------


class TestSubstateProviderSchemasVisibility:
    """Verify Design C: MachinesState/RequestsState/TemplatesState all inherit
    provider_schemas from AppState via substate.  Setting the field on an
    instance and calling dynamic_columns must return a non-empty list.
    """

    _AWS_SCHEMA = {
        "aws": [
            {
                "key": "aws_test",
                "path": "provider_data.test",
                "label": "Test",
                "kind": "text",
                "resource_type": "machines",
            }
        ]
    }

    def _machines_state(self):
        from orb.ui.pages.machines import MachinesState

        s = MachinesState.__new__(MachinesState)
        s.provider_schemas = self._AWS_SCHEMA
        s.provider_filter = "aws"
        return s

    def _requests_state(self):
        from orb.ui.pages.requests import RequestsState

        s = RequestsState.__new__(RequestsState)
        s.provider_schemas = self._AWS_SCHEMA
        s.provider_filter = "aws"
        return s

    def _templates_state(self):
        from orb.ui.pages.templates import TemplatesState

        s = TemplatesState.__new__(TemplatesState)
        s.provider_schemas = self._AWS_SCHEMA
        s.provider_filter = "aws"
        return s

    def test_machines_dynamic_columns_non_empty(self):
        """MachinesState.dynamic_columns returns columns from injected schemas."""
        from orb.ui.pages.machines import MachinesState

        s = self._machines_state()
        cols = MachinesState.dynamic_columns(s)  # type: ignore[call-arg]
        assert isinstance(cols, list)
        assert len(cols) >= 1, "Expected at least one dynamic column from AWS schema"

    def test_requests_dynamic_columns_non_empty(self):
        """RequestsState.dynamic_columns returns columns from injected schemas."""
        from orb.ui.pages.requests import RequestsState

        # requests schemas use resource_type="requests"
        schemas = {
            "aws": [
                {
                    "key": "req_test",
                    "path": "provider_data.req_test",
                    "label": "Req Test",
                    "kind": "text",
                    "resource_type": "requests",
                }
            ]
        }
        s = RequestsState.__new__(RequestsState)
        s.provider_schemas = schemas
        s.provider_filter = "aws"
        cols = RequestsState.dynamic_columns(s)  # type: ignore[call-arg]
        assert isinstance(cols, list)
        assert len(cols) >= 1, "Expected at least one dynamic column from AWS schema"

    def test_templates_dynamic_columns_non_empty(self):
        """TemplatesState.dynamic_columns returns columns from injected schemas."""
        from orb.ui.pages.templates import TemplatesState

        # templates schemas use resource_type="templates"
        schemas = {
            "aws": [
                {
                    "key": "tmpl_test",
                    "path": "provider_data.tmpl_test",
                    "label": "Tmpl Test",
                    "kind": "text",
                    "resource_type": "templates",
                }
            ]
        }
        s = TemplatesState.__new__(TemplatesState)
        s.provider_schemas = schemas
        s.provider_filter = "aws"
        cols = TemplatesState.dynamic_columns(s)  # type: ignore[call-arg]
        assert isinstance(cols, list)
        assert len(cols) >= 1, "Expected at least one dynamic column from AWS schema"

    def test_canary_machines_provider_schemas_field_exists(self):
        """Canary: if MachinesState reverts to rx.State (losing AppState inheritance),
        setting provider_schemas on an instance would still work but dynamic_columns
        would use an empty dict.  Here we verify the field is visible after set.
        """
        s = self._machines_state()
        assert s.provider_schemas == self._AWS_SCHEMA


# ---------------------------------------------------------------------------
# 3. LocalStorage round-trip semantics
# ---------------------------------------------------------------------------


class TestAppStateLocalStorage:
    """AppState LocalStorage-backed fields behave correctly in pure-Python context."""

    def _make_state(self):
        from orb.ui.state import AppState

        s = AppState.__new__(AppState)
        # Apply LocalStorage defaults (conftest stub sets str defaults)
        s.sidebar_collapsed = "false"
        s._onboarding_dismissed_raw = "false"
        return s

    def test_toggle_sidebar_sets_true_when_false(self):
        """toggle_sidebar should flip 'false' → 'true'."""
        from orb.ui.state import AppState

        s = self._make_state()
        # is_collapsed reads sidebar_collapsed; precompute for the var chain
        object.__setattr__(s, "is_collapsed", AppState.is_collapsed(s))  # type: ignore[call-arg]
        AppState.toggle_sidebar(s)  # type: ignore[call-arg]
        assert s.sidebar_collapsed == "true"

    def test_toggle_sidebar_sets_false_when_true(self):
        """toggle_sidebar should flip 'true' → 'false'."""
        from orb.ui.state import AppState

        s = self._make_state()
        s.sidebar_collapsed = "true"
        object.__setattr__(s, "is_collapsed", AppState.is_collapsed(s))  # type: ignore[call-arg]
        AppState.toggle_sidebar(s)  # type: ignore[call-arg]
        assert s.sidebar_collapsed == "false"

    def test_is_collapsed_true_when_sidebar_collapsed_true(self):
        """is_collapsed computed var returns True when sidebar_collapsed == 'true'."""
        from orb.ui.state import AppState

        s = self._make_state()
        s.sidebar_collapsed = "true"
        assert AppState.is_collapsed(s) is True  # type: ignore[call-arg]

    def test_is_collapsed_false_when_sidebar_collapsed_false(self):
        """is_collapsed returns False when sidebar_collapsed == 'false'."""
        from orb.ui.state import AppState

        s = self._make_state()
        assert AppState.is_collapsed(s) is False  # type: ignore[call-arg]

    def test_double_toggle_sidebar_returns_to_original(self):
        """Two toggles must return to the original collapsed state."""
        from orb.ui.state import AppState

        s = self._make_state()
        for _ in range(2):
            object.__setattr__(s, "is_collapsed", AppState.is_collapsed(s))  # type: ignore[call-arg]
            AppState.toggle_sidebar(s)  # type: ignore[call-arg]
        assert s.sidebar_collapsed == "false"

    def test_dismiss_onboarding_sets_raw_to_true(self):
        """dismiss_onboarding persists 'true' in _onboarding_dismissed_raw."""
        from orb.ui.state import AppState

        s = self._make_state()
        AppState.dismiss_onboarding(s)  # type: ignore[call-arg]
        assert s._onboarding_dismissed_raw == "true"

    def test_onboarding_dismissed_true_after_dismiss(self):
        """onboarding_dismissed computed var returns True after dismiss."""
        from orb.ui.state import AppState

        s = self._make_state()
        AppState.dismiss_onboarding(s)  # type: ignore[call-arg]
        assert AppState.onboarding_dismissed(s) is True  # type: ignore[call-arg]

    def test_onboarding_dismissed_false_initially(self):
        """onboarding_dismissed returns False before dismiss."""
        from orb.ui.state import AppState

        s = self._make_state()
        assert AppState.onboarding_dismissed(s) is False  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# 4. poll_health refactor — _poll_health_tick extracted for unit testing
# ---------------------------------------------------------------------------


class TestPollHealthTick:
    """AppState._poll_health_tick executes one poll iteration without sleeping."""

    def _make_state_with_async_cm(self):
        from orb.ui.state import AppState

        TestableState = _make_testable_subclass(AppState)
        s = TestableState.__new__(TestableState)
        s.health = {}
        s.info = {}
        s.health_error = ""
        s._poll_started = False
        return s

    @pytest.mark.asyncio
    async def test_poll_health_tick_sets_health_on_success(self):
        """_poll_health_tick must set self.health from the API response."""
        s = self._make_state_with_async_cm()

        with patch("orb.ui.state.api") as mock_api:
            mock_api.get_health = AsyncMock(return_value={"status": "ok", "checks": {}})
            mock_api.get_info = AsyncMock(return_value={"version": "1.2.3"})
            await s._poll_health_tick()

        assert s.health == {"status": "ok", "checks": {}}
        assert s.info == {"version": "1.2.3"}
        assert s.health_error == ""

    @pytest.mark.asyncio
    async def test_poll_health_tick_sets_error_on_http_failure(self):
        """_poll_health_tick must set health_error when get_health raises httpx.HTTPError."""
        import httpx

        s = self._make_state_with_async_cm()

        with patch("orb.ui.state.api") as mock_api:
            mock_api.get_health = AsyncMock(side_effect=httpx.HTTPError("connection refused"))
            mock_api.get_info = AsyncMock(return_value={})
            await s._poll_health_tick()

        assert s.health_error == "connection refused"

    @pytest.mark.asyncio
    async def test_poll_health_tick_sets_error_on_generic_exception(self):
        """_poll_health_tick must set health_error on any exception."""
        s = self._make_state_with_async_cm()

        with patch("orb.ui.state.api") as mock_api:
            mock_api.get_health = AsyncMock(side_effect=RuntimeError("unexpected"))
            mock_api.get_info = AsyncMock(return_value={})
            await s._poll_health_tick()

        assert "unexpected" in s.health_error

    @pytest.mark.asyncio
    async def test_poll_health_tick_clears_error_on_recovery(self):
        """A successful tick after an error must clear health_error."""
        s = self._make_state_with_async_cm()
        s.health_error = "previous error"

        with patch("orb.ui.state.api") as mock_api:
            mock_api.get_health = AsyncMock(return_value={"status": "ok"})
            mock_api.get_info = AsyncMock(return_value={})
            await s._poll_health_tick()

        assert s.health_error == ""


# ---------------------------------------------------------------------------
# 5. DashboardState fallback path unit test
# ---------------------------------------------------------------------------


class TestDashboardStateFallback:
    """DashboardState.load fallback: aggregate templates.total == 0 → list endpoint."""

    def _make_state(self):
        from orb.ui.pages.dashboard import DashboardState

        TestableState = _make_testable_subclass(DashboardState)
        s = TestableState.__new__(TestableState)
        s._machines = {}
        s._requests = {}
        s._templates = {}
        s.recent_requests = []
        s.loading = False
        s.error = ""
        s.last_refresh = ""
        s._poll_started = False
        return s

    @pytest.mark.asyncio
    async def test_aggregate_wins_when_nonzero(self):
        """(a) When aggregate returns templates.total > 0, that value is used."""
        s = self._make_state()

        with patch("orb.ui.pages.dashboard.api") as mock_api:
            mock_api.get_dashboard_summary = AsyncMock(
                return_value={
                    "machines": {"total": 5, "by_status": {}},
                    "requests": {"total": 3, "in_flight": 1, "by_status": {}},
                    "templates": {"total": 7, "by_provider_api": {}},
                    "recent_activity": [],
                }
            )
            # list_templates should NOT be called when aggregate is non-zero
            mock_api.list_templates = AsyncMock(return_value={"templates": [], "total_count": 0})
            await s.load()

        from orb.ui.pages.dashboard import DashboardState

        assert DashboardState.total_templates(s) == 7  # type: ignore[call-arg]
        mock_api.list_templates.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_aggregate_zero_list_nonzero_list_wins(self):
        """(b) Aggregate returns templates.total == 0, list endpoint returns 4 → use 4."""
        s = self._make_state()

        with patch("orb.ui.pages.dashboard.api") as mock_api:
            mock_api.get_dashboard_summary = AsyncMock(
                return_value={
                    "machines": {"total": 0, "by_status": {}},
                    "requests": {"total": 0, "in_flight": 0, "by_status": {}},
                    "templates": {"total": 0, "by_provider_api": {}},
                    "recent_activity": [],
                }
            )
            mock_api.list_templates = AsyncMock(return_value={"templates": [], "total_count": 4})
            await s.load()

        from orb.ui.pages.dashboard import DashboardState

        assert DashboardState.total_templates(s) == 4  # type: ignore[call-arg]

    @pytest.mark.asyncio
    async def test_both_zero_tile_shows_zero(self):
        """(c) Both aggregate and list return 0 → total_templates == 0."""
        s = self._make_state()

        with patch("orb.ui.pages.dashboard.api") as mock_api:
            mock_api.get_dashboard_summary = AsyncMock(
                return_value={
                    "machines": {"total": 0, "by_status": {}},
                    "requests": {"total": 0, "in_flight": 0, "by_status": {}},
                    "templates": {"total": 0, "by_provider_api": {}},
                    "recent_activity": [],
                }
            )
            mock_api.list_templates = AsyncMock(return_value={"templates": [], "total_count": 0})
            await s.load()

        from orb.ui.pages.dashboard import DashboardState

        assert DashboardState.total_templates(s) == 0  # type: ignore[call-arg]
