"""The router resolves the container for its own formatting and attaches nothing to args."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from orb.application.ports.scheduler_port import SchedulerPort
from orb.cli import router


@pytest.mark.unit
@pytest.mark.cli
@pytest.mark.asyncio
async def test_execute_command_formats_via_the_scheduler_without_touching_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scheduler = MagicMock()
    container = MagicMock()
    container.get.return_value = scheduler
    monkeypatch.setattr("orb.infrastructure.di.container.get_container", lambda: container)
    monkeypatch.setattr("orb.cli.registry.build_registry", lambda: None)

    async def handler(_args: object) -> dict[str, str]:
        return {"status": "ok"}

    monkeypatch.setattr("orb.cli.registry.lookup", lambda resource, action: handler)
    formatter = MagicMock()
    formatter.format_response.return_value = ("formatted", 0)
    monkeypatch.setattr("orb.cli.response_formatter.create_cli_formatter", lambda port: formatter)
    args = SimpleNamespace(resource="requests", action="list", input_data=None)

    result = await router.execute_command(args, MagicMock(), {})

    assert result == ("formatted", 0)
    container.get.assert_called_once_with(SchedulerPort)
    assert not hasattr(args, "_container")
