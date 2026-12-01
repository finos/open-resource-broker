"""Per-call response format selection shared by REST, SDK and MCP.

The configured scheduler decides the response format by default. A caller may
name another registered format for a single call; the strategy is then built
through :class:`SchedulerStrategyFactory`, exactly like the configured one, and
cached by the factory.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from orb.application.ports.scheduler_port import SchedulerPort
from orb.domain.base.exceptions import ApplicationError
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.domain.request.exceptions import RequestValidationError
from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
from orb.infrastructure.scheduler.registry import get_scheduler_registry
from orb.interface.response_formatting_service import ResponseFormattingService


class FormatSelector:
    """Picks the response formatter for one call.

    Collaborators arrive as providers and are resolved inside :meth:`select`, never at
    construction: the scheduler can still be overridden or the configuration reloaded
    after the selector is built, and a formatter captured early would keep the old strategy.
    """

    def __init__(
        self,
        formatter_provider: Callable[[], ResponseFormattingService],
        config_provider: Callable[[], ConfigurationPort],
        build_strategy: Callable[[str], SchedulerPort],
        invalidate: Callable[[], None],
    ) -> None:
        self._formatter_provider = formatter_provider
        self._config_provider = config_provider
        self._build_strategy = build_strategy
        self._invalidate = invalidate

    def invalidate(self) -> None:
        """Drop cached format strategies after the scheduler or provider configuration changed."""
        self._invalidate()

    def select(self, name: str | None) -> ResponseFormattingService:
        """Return the formatter for the format ``name``, or the configured one if unset.

        Raises ``RequestValidationError`` for a name that is not a registered format
        and ``ApplicationError`` when a registered format cannot be built.
        """
        configured = self._formatter_provider()
        if not name:
            return configured

        registry = get_scheduler_registry()
        if not registry.is_registered(name):
            known = ", ".join(sorted(registry.get_registered_types()))
            raise RequestValidationError(f"Unknown scheduler format '{name}'. Registered: {known}")
        if name == self._config_provider().get_scheduler_strategy():
            # The configured format is always served by the container's own service,
            # so a named request for it cannot diverge from the default.
            return configured

        try:
            strategy = self._build_strategy(name)
        except Exception as exc:
            raise ApplicationError(f"Scheduler format '{name}' could not be initialised") from exc
        return ResponseFormattingService(strategy)


def select_formatter(container: Any, name: str | None) -> ResponseFormattingService:
    """Return the formatter for the format ``name`` over ``container``."""
    return FormatSelector(
        lambda: container.get(ResponseFormattingService),
        lambda: container.get(ConfigurationPort),
        lambda n: container.get(SchedulerStrategyFactory).create_strategy(n, container),
        # select-only wrapper, never invalidates; deleted with select_formatter
        lambda: None,
    ).select(name)
