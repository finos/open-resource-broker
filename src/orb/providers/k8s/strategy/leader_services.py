"""Leader-gated services of the Kubernetes provider strategy.

With leader election the startup reconciler and the orphan GC run only while
this replica holds the Lease. The strategy skips them in ``start_daemon_services``
when gated, and the server starts and stops them through these methods.
"""

from __future__ import annotations

from typing import Any


class K8sLeaderServices:
    """Mixin giving the strategy its leader-only start and stop hooks."""

    _DAEMON_SERVICES: Any
    _reconciliation_lifecycle: Any
    _leader_gated: bool = False

    @property
    def _leader_services_running(self) -> bool:
        return bool(self._reconciliation_lifecycle.leader_services_running)

    @property
    def _startup_reconciled(self) -> bool:
        return bool(self._reconciliation_lifecycle.startup_reconciled)

    def configure_leader_gating(self, enabled: bool) -> None:
        """Run the startup reconciler and orphan GC only on the elected leader."""
        self._leader_gated = enabled

    def start_leader_services(self) -> None:
        """Start the startup reconciler and orphan GC; idempotent and non-blocking."""
        self._reconciliation_lifecycle.start_leader_services(
            reconcile="reconciler" in self._DAEMON_SERVICES,
            orphan_gc="orphan_gc" in self._DAEMON_SERVICES,
        )

    async def stop_leader_services(self) -> None:
        """Stop what :meth:`start_leader_services` started; idempotent."""
        await self._reconciliation_lifecycle.stop_leader_services()
