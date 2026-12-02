"""The startup reconciler and orphan GC run only on the elected leader."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy


def _strategy() -> K8sProviderStrategy:
    strategy = K8sProviderStrategy(config=K8sProviderConfig(), logger=MagicMock())
    strategy._initialized = True
    return strategy


def _gc() -> MagicMock:
    gc = MagicMock()
    gc.is_running.return_value = True
    gc.stop = AsyncMock()
    return gc


@pytest.mark.asyncio
async def test_without_election_daemon_start_runs_both_services() -> None:
    strategy = _strategy()
    with (
        patch.object(
            strategy._reconciliation_lifecycle, "run_startup_reconciler", new=AsyncMock()
        ) as reconcile,
        patch.object(strategy._reconciliation_lifecycle, "maybe_start_orphan_gc") as gc,
        patch.object(strategy, "_maybe_start_watch_manager"),
        patch.object(strategy, "_maybe_start_node_watcher"),
        patch.object(strategy, "_maybe_start_events_watcher"),
    ):
        await strategy.start_daemon_services()

    reconcile.assert_awaited_once()
    gc.assert_called_once()


@pytest.mark.asyncio
async def test_with_election_daemon_start_leaves_both_services_to_the_leader() -> None:
    strategy = _strategy()
    strategy.configure_leader_gating(True)
    with (
        patch.object(
            strategy._reconciliation_lifecycle, "run_startup_reconciler", new=AsyncMock()
        ) as reconcile,
        patch.object(strategy._reconciliation_lifecycle, "maybe_start_orphan_gc") as gc,
        patch.object(strategy, "_maybe_start_watch_manager") as watch,
        patch.object(strategy, "_maybe_start_node_watcher"),
        patch.object(strategy, "_maybe_start_events_watcher"),
    ):
        await strategy.start_daemon_services()

    reconcile.assert_not_awaited()
    gc.assert_not_called()
    watch.assert_called_once()


@pytest.mark.asyncio
async def test_flapping_leadership_starts_gc_each_gain_and_reconciles_once() -> None:
    strategy = _strategy()
    strategy.configure_leader_gating(True)
    gc = _gc()
    strategy._orphan_gc = gc
    with (
        patch.object(
            strategy._reconciliation_lifecycle, "run_startup_reconciler", new=AsyncMock()
        ) as reconcile,
        patch.object(strategy._reconciliation_lifecycle, "maybe_start_orphan_gc") as start_gc,
    ):
        for _ in range(3):
            strategy.start_leader_services()
            strategy.start_leader_services()  # a second start while running is a no-op
            await asyncio.sleep(0)
            await strategy.stop_leader_services()
            await strategy.stop_leader_services()  # a second stop while stopped is a no-op

    assert start_gc.call_count == 3
    assert gc.stop.await_count == 3
    assert reconcile.await_count == 1


@pytest.mark.asyncio
async def test_stop_cancels_a_reconciler_that_is_still_running() -> None:
    strategy = _strategy()
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow() -> None:
        started.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    with (
        patch.object(strategy._reconciliation_lifecycle, "run_startup_reconciler", new=slow),
        patch.object(strategy._reconciliation_lifecycle, "maybe_start_orphan_gc"),
    ):
        strategy.start_leader_services()
        await started.wait()
        await strategy.stop_leader_services()

    assert cancelled.is_set()


@pytest.mark.asyncio
async def test_leadership_lost_mid_reconcile_reruns_it_to_completion_on_the_next_gain() -> None:
    strategy = _strategy()
    started = asyncio.Event()
    completed: list[int] = []
    runs = 0

    async def reconcile() -> None:
        nonlocal runs
        runs += 1
        started.set()
        await asyncio.sleep(0.05 if runs == 2 else 60)
        completed.append(runs)

    with (
        patch.object(strategy._reconciliation_lifecycle, "run_startup_reconciler", new=reconcile),
        patch.object(strategy._reconciliation_lifecycle, "maybe_start_orphan_gc"),
    ):
        strategy.start_leader_services()
        await started.wait()
        await strategy.stop_leader_services()  # lost before the first run finished
        assert completed == []

        strategy.start_leader_services()
        await asyncio.sleep(0.2)
        await strategy.stop_leader_services()
        strategy.start_leader_services()  # a third gain after a completed run does not repeat it
        await asyncio.sleep(0)
        await strategy.stop_leader_services()

    assert runs == 2
    assert completed == [2]


@pytest.mark.asyncio
async def test_stop_does_not_block_the_event_loop_while_the_gc_winds_down() -> None:
    strategy = _strategy()
    gc = _gc()

    async def slow_stop() -> None:
        await asyncio.sleep(0.3)

    gc.stop = slow_stop
    strategy._orphan_gc = gc
    strategy._reconciliation_lifecycle._leader_services_running = True
    ticks = 0

    async def heartbeat() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    beat = asyncio.create_task(heartbeat())
    await strategy.stop_leader_services()
    beat.cancel()

    assert ticks >= 10


def test_base_strategy_hooks_default_to_no_ops() -> None:
    from orb.providers.base.strategy.provider_strategy import ProviderStrategy

    stub = MagicMock()
    assert ProviderStrategy.configure_leader_gating(stub, True) is None
    assert ProviderStrategy.start_leader_services(stub) is None
    assert asyncio.run(ProviderStrategy.stop_leader_services(stub)) is None
