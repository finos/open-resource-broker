"""Provider Strategy Pattern - Core strategy interface and value objects.

This module implements the Strategy pattern for provider operations, allowing
runtime selection and switching of provider strategies while maintaining
clean separation of concerns and SOLID principles compliance.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


from orb.config.schemas.provider_base import BaseProviderConfig
from orb.domain.base.operations import OperationType as ProviderOperationType
from orb.providers.base.strategy.capabilities import (
    ProviderCliMetadata,
    ProviderCredentials,
    ProviderExecution,
    ProviderLifecycle,
    ProviderNaming,
)
from orb.providers.base.strategy.types import (
    ProviderCapabilities,
    ProviderHealthStatus,
    ProviderOperation,
    ProviderResult,
)

# ProviderOperation and ProviderOperationType are the domain Operation and
# OperationType re-exported under their historical provider-layer names. Each
# is defined once in orb.domain.base.operations, so the typed request and
# template fields reach every provider.

__all__ = [
    "ProviderCapabilities",
    "ProviderHealthStatus",
    "ProviderOperation",
    "ProviderOperationType",
    "ProviderResult",
    "ProviderStrategy",
]


class ProviderStrategy(
    ProviderLifecycle,
    ProviderExecution,
    ProviderNaming,
    ProviderCredentials,
    ProviderCliMetadata,
):
    """
    Abstract base class for provider strategies.

    This interface defines the contract that all provider strategies must implement.
    It follows the Strategy pattern to allow runtime selection and switching of
    provider implementations while maintaining clean separation of concerns.

    The strategy pattern enables:
    - Runtime provider switching
    - Provider composition and chaining
    - Fallback and resilience strategies
    - Load balancing across providers
    - Easy testing and mocking
    """

    def __init__(self, config: BaseProviderConfig) -> None:
        """
        Initialize the provider strategy with configuration.

        Args:
            config: Provider-specific configuration

        Raises:
            ValueError: If configuration is invalid
        """
        self._config = config
        self._initialized = False

    async def start_daemon_services(self) -> None:
        """Start background services that require an asyncio event loop.

        Default implementation is a no-op.  Providers that maintain background
        tasks (watch streams, periodic reconcilers, garbage collectors) override
        this to start them.

        Lifecycle contract:

        * ``initialize`` must be cheap and synchronous: validate config, set up
          lazy state, return ``True``.  No I/O, no event-loop work, no
          background tasks.
        * ``start_daemon_services`` runs after ``initialize`` succeeds and only
          in long-lived daemon contexts (the REST API server).  CLI commands
          never call it because they don't keep a loop running long enough for
          background tasks to be useful and shouldn't pay the cost.

        Implementations must be idempotent: calling more than once is safe.
        """
        return

    def configure_leader_gating(self, enabled: bool) -> None:
        """Tell the provider whether leader election decides who runs singleton work.

        When ``enabled``, services that must run on one replica at a time are not
        started by :meth:`start_daemon_services`; the server starts them through
        :meth:`start_leader_services` while this replica holds leadership.
        Default implementation is a no-op.
        """
        return

    def start_leader_services(self) -> None:
        """Start the services that must run on exactly one replica.

        Called synchronously from the event loop when this replica gains
        leadership; it must not block. Default implementation is a no-op.
        Implementations must be idempotent.
        """
        return

    async def stop_leader_services(self) -> None:
        """Stop the services started by :meth:`start_leader_services`.

        Called when this replica loses leadership or shuts down. Default
        implementation is a no-op. Implementations must be idempotent.
        """
        return
