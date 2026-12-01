"""Fakes for the collaborators ``build_server`` receives: orchestrator thunks and a selector."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any
from unittest.mock import Mock

from orb.cli.handler_wiring import orchestrators_for
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
from orb.interface.format_selection import FormatSelector
from orb.interface.response_formatting_service import ResponseFormattingService


class FakeServices:
    """Type-keyed service map; ``get`` is a Mock so tests can assert it was or was not used."""

    def __init__(self, services: Mapping[type, Any]) -> None:
        self._services = dict(services)
        self.get = Mock(side_effect=self._services.get)


def server_parts(
    services: FakeServices,
) -> tuple[dict[str, Callable[[], Any]], Callable[[], FormatSelector]]:
    """The ``(orchestrators, format_selector_provider)`` pair ``build_server`` takes."""
    selector = FormatSelector(
        lambda: services.get(ResponseFormattingService),
        lambda: services.get(ConfigurationPort),
        lambda name: services.get(SchedulerStrategyFactory).create_strategy(name, services),
        lambda: None,
    )
    return orchestrators_for(services), lambda: selector
