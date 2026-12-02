"""The API server starts the request reconciler with the app and stops it on shutdown."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from orb.api import server
from orb.application.services.request_reconciler import RequestReconciler
from orb.config.schemas.server_schema import AuthConfig, ServerConfig


def _fake_reconciler() -> MagicMock:
    reconciler = MagicMock(spec=RequestReconciler)
    reconciler.start.return_value = True
    reconciler.stop = AsyncMock()
    return reconciler


def _app(**server_overrides: object) -> object:
    server_config = ServerConfig(  # type: ignore[call-arg]
        enabled=True,
        auth=AuthConfig(enabled=False, strategy="replace"),  # type: ignore[call-arg]
        **server_overrides,
    )

    def _stub_routes(app: object) -> None:
        app.include_router(APIRouter())  # type: ignore[attr-defined]

    with (
        patch.object(server, "_resolve_event_publisher", return_value=None),
        patch("orb.api.server._register_routers", side_effect=_stub_routes),
    ):
        return server.create_fastapi_app(server_config)


@pytest.mark.unit
def test_reconciler_runs_for_the_life_of_the_app() -> None:
    reconciler = _fake_reconciler()
    with patch.object(server, "_resolve_request_reconciler", return_value=reconciler):
        app = _app()
        with TestClient(app):  # type: ignore[arg-type]
            reconciler.start.assert_called_once()
            reconciler.stop.assert_not_awaited()
        reconciler.stop.assert_awaited_once()


@pytest.mark.unit
def test_reconciler_is_not_started_with_multiple_workers() -> None:
    reconciler = _fake_reconciler()
    with patch.object(server, "_resolve_request_reconciler", return_value=reconciler):
        app = _app(workers=2)
        with TestClient(app):  # type: ignore[arg-type]
            pass
    reconciler.start.assert_not_called()
    reconciler.stop.assert_not_awaited()


@pytest.mark.unit
def test_app_starts_without_a_reconciler() -> None:
    with patch.object(server, "_resolve_request_reconciler", return_value=None):
        app = _app()
        with TestClient(app):  # type: ignore[arg-type]
            pass


@pytest.mark.unit
def test_resolver_ignores_anything_that_is_not_a_reconciler() -> None:
    container = MagicMock()
    container.get_optional.return_value = MagicMock()
    with patch("orb.infrastructure.di.container.get_container", return_value=container):
        assert server._resolve_request_reconciler() is None


# ---------------------------------------------------------------------------
# Leader election
# ---------------------------------------------------------------------------


def _election_app(**extra: object) -> object:
    return _app(leader_election={"enabled": True}, **extra)


def _fake_elector_run(events: list[str]):
    """Stand-in for LeaseElector.run: idles, records cancellation, then stops the reconciler."""

    async def run(self) -> None:  # noqa: ANN001
        import asyncio

        events.append("election-started")
        try:
            await asyncio.sleep(3600)
        finally:
            events.append("election-cancelled")
            await self._on_stopped(True)

    return run


@pytest.mark.unit
def test_enabled_election_does_not_start_the_reconciler_until_leader() -> None:
    reconciler = _fake_reconciler()
    events: list[str] = []
    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=True),
        patch(
            "orb.infrastructure.coordination.lease_election.service_account_namespace",
            return_value="ns",
        ),
        patch("orb.infrastructure.coordination.lease_election.LeaseApi"),
        patch(
            "orb.infrastructure.coordination.lease_election.LeaseElector.run",
            _fake_elector_run(events),
        ),
    ):
        with TestClient(_election_app()):  # type: ignore[arg-type]
            assert events == ["election-started"]
            reconciler.start.assert_not_called()
    assert events == ["election-started", "election-cancelled"]
    reconciler.stop.assert_awaited_with()  # by the elector on shutdown, then idempotently by the lifespan


@pytest.mark.unit
def test_election_callbacks_drive_the_reconciler() -> None:
    reconciler = _fake_reconciler()
    captured: dict[str, object] = {}

    class Elector:
        def __init__(self, api: object, **kwargs: object) -> None:
            captured.update(kwargs)

        async def run(self) -> None:
            import asyncio

            await asyncio.sleep(3600)

    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=True),
        patch(
            "orb.infrastructure.coordination.lease_election.service_account_namespace",
            return_value="ns",
        ),
        patch("orb.infrastructure.coordination.lease_election.LeaseApi"),
        patch("orb.infrastructure.coordination.lease_election.LeaseElector", Elector),
    ):
        with TestClient(_election_app()):  # type: ignore[arg-type]
            captured["on_started"]()  # type: ignore[operator]
            reconciler.start.assert_called_once()
            import asyncio

            asyncio.run(captured["on_stopped"](False))  # type: ignore[operator]
            reconciler.stop.assert_awaited_once_with(grace_seconds=0)
            asyncio.run(captured["on_stopped"](True))  # type: ignore[operator]
            reconciler.stop.assert_awaited_with()
    assert captured["namespace"] == "ns" and captured["lease_name"] == "orb-reconciler"


@pytest.mark.unit
def test_election_callbacks_also_drive_the_provider_leader_services() -> None:
    import asyncio
    from unittest.mock import AsyncMock

    reconciler = _fake_reconciler()
    strategy = MagicMock()
    strategy.stop_leader_services = AsyncMock()
    broken = MagicMock()
    broken.start_leader_services.side_effect = RuntimeError("boom")
    broken.stop_leader_services = AsyncMock(side_effect=RuntimeError("boom"))
    captured: dict[str, object] = {}

    class Elector:
        def __init__(self, api: object, **kwargs: object) -> None:
            captured.update(kwargs)

        async def run(self) -> None:
            await asyncio.sleep(3600)

    async def run_election() -> None:
        task = server._start_leader_election(MagicMock(), reconciler, [broken, strategy])
        assert task is not None
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    with (
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=True),
        patch(
            "orb.infrastructure.coordination.lease_election.service_account_namespace",
            return_value="ns",
        ),
        patch("orb.infrastructure.coordination.lease_election.LeaseApi"),
        patch("orb.infrastructure.coordination.lease_election.LeaseElector", Elector),
    ):
        asyncio.run(run_election())
        captured["on_started"]()  # type: ignore[operator]
        reconciler.start.assert_called_once()
        strategy.start_leader_services.assert_called_once_with()  # the broken one did not stop it
        asyncio.run(captured["on_stopped"](False))  # type: ignore[operator]
        strategy.stop_leader_services.assert_awaited_once_with()


@pytest.mark.unit
def test_election_without_a_reconciler_still_drives_provider_leader_services() -> None:
    import asyncio

    strategy = MagicMock()
    captured: dict[str, object] = {}

    class Elector:
        def __init__(self, api: object, **kwargs: object) -> None:
            captured.update(kwargs)

        async def run(self) -> None:
            await asyncio.sleep(3600)

    async def run_election() -> None:
        task = server._start_leader_election(MagicMock(), None, [strategy])
        assert task is not None
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    with (
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=True),
        patch(
            "orb.infrastructure.coordination.lease_election.service_account_namespace",
            return_value="ns",
        ),
        patch("orb.infrastructure.coordination.lease_election.LeaseApi"),
        patch("orb.infrastructure.coordination.lease_election.LeaseElector", Elector),
    ):
        asyncio.run(run_election())
        captured["on_started"]()  # type: ignore[operator]
    strategy.start_leader_services.assert_called_once_with()


@pytest.mark.unit
def test_election_is_ignored_with_multiple_workers() -> None:
    reconciler = _fake_reconciler()
    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch.object(server, "_start_leader_election") as start_election,
    ):
        with TestClient(_election_app(workers=2)):  # type: ignore[arg-type]
            pass
    start_election.assert_not_called()
    reconciler.start.assert_not_called()


@pytest.mark.unit
def test_outside_a_cluster_the_reconciler_stays_stopped_and_the_server_serves() -> None:
    reconciler = _fake_reconciler()
    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=False),
    ):
        with TestClient(_election_app()):  # type: ignore[arg-type]
            reconciler.start.assert_not_called()
    reconciler.stop.assert_awaited_once()


@pytest.mark.unit
def test_disabled_election_starts_the_reconciler_as_before() -> None:
    reconciler = _fake_reconciler()
    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch.object(server, "_start_leader_election") as start_election,
    ):
        with TestClient(_app()):  # type: ignore[arg-type]
            reconciler.start.assert_called_once()
    start_election.assert_not_called()


@pytest.mark.unit
def test_a_failing_stop_still_lets_the_publisher_drain() -> None:
    reconciler = _fake_reconciler()
    reconciler.stop = AsyncMock(side_effect=RuntimeError("stop failed"))
    publisher = MagicMock()
    publisher.drain = AsyncMock()
    server_config = ServerConfig(  # type: ignore[call-arg]
        enabled=True,
        auth=AuthConfig(enabled=False, strategy="replace"),  # type: ignore[call-arg]
    )
    with (
        patch.object(server, "_resolve_event_publisher", return_value=publisher),
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch("orb.api.server._register_routers"),
    ):
        app = server.create_fastapi_app(server_config)
        with TestClient(app):  # type: ignore[arg-type]
            pass
    publisher.drain.assert_awaited_once()


@pytest.mark.unit
def test_a_failing_election_task_still_lets_stop_and_drain_run() -> None:
    reconciler = _fake_reconciler()

    async def broken(self) -> None:  # noqa: ANN001
        import asyncio

        try:
            await asyncio.sleep(3600)
        finally:
            raise RuntimeError("release failed")

    with (
        patch.object(server, "_resolve_request_reconciler", return_value=reconciler),
        patch("orb.infrastructure.coordination.lease_election.in_cluster", return_value=True),
        patch(
            "orb.infrastructure.coordination.lease_election.service_account_namespace",
            return_value="ns",
        ),
        patch("orb.infrastructure.coordination.lease_election.LeaseApi"),
        patch("orb.infrastructure.coordination.lease_election.LeaseElector.run", broken),
    ):
        with TestClient(_election_app()):  # type: ignore[arg-type]
            pass
    reconciler.stop.assert_awaited_once()
