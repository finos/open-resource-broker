"""Unit tests for HEALTH_BASED provider selection (#1010).

Covers:
- Unhealthy / unknown candidate exclusion before priority ranking
- All-unhealthy failure (NoHealthyProvidersError / ValueError) across multi- and
  single-candidate paths (select_active_provider, provider_type, provider_api,
  and default fallback)
- Zero leakage of provider exception text, account IDs, ARNs, or paths in errors
- TTL caching (no per-request probing), cache sharing with ProviderRegistryService,
  explicit invalidation on update_provider_health, concurrent thread deduplication,
  and single-deadline / single-thread bounds for hung provider APIs
"""

from __future__ import annotations

import concurrent.futures
import threading
import time
from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.application.services.provider_health_prober import ProviderHealthProber
from orb.application.services.provider_registry_service import ProviderRegistryService
from orb.infrastructure.services.provider_selection_service import (
    NoHealthyProvidersError,
    ProviderSelectionService,
)
from orb.providers.base.strategy.provider_strategy import ProviderHealthStatus


def _make_provider(
    name: str,
    *,
    ptype: str = "aws",
    enabled: bool = True,
    priority: int = 1,
    weight: int = 100,
    capabilities: list[str] | None = None,
    handlers: dict[str, Any] | None = None,
) -> MagicMock:
    p = MagicMock()
    p.name = name
    p.type = ptype
    p.enabled = enabled
    p.priority = priority
    p.weight = weight
    p.capabilities = capabilities or []
    p.get_effective_handlers.return_value = handlers or {}
    return p


def _make_provider_config(
    providers: list[Any],
    *,
    selection_policy: str = "HEALTH_BASED",
    default_provider_type: str | None = None,
    default_provider_instance: str | None = None,
) -> MagicMock:
    cfg = MagicMock()
    cfg.providers = providers
    cfg.selection_policy = selection_policy
    cfg.get_active_providers.return_value = [p for p in providers if p.enabled]
    cfg.default_provider_type = default_provider_type
    cfg.default_provider_instance = default_provider_instance
    cfg.provider_defaults = {p.type: None for p in providers}
    return cfg


def _make_template(
    *,
    provider_name: str | None = None,
    provider_type: str | None = None,
    provider_api: str | None = None,
) -> MagicMock:
    tmpl = MagicMock()
    tmpl.template_id = "tmpl-health"
    tmpl.provider_name = provider_name
    tmpl.provider_type = provider_type
    tmpl.provider_api = provider_api
    return tmpl


def _strategy(health: Any = None, side_effect: Any = None) -> MagicMock:
    s = MagicMock()
    if side_effect is not None:
        s.check_health.side_effect = side_effect
    else:
        s.check_health.return_value = health
    return s


def _build_selection_service(
    providers: list[Any],
    strategies: dict[str, Any],
    *,
    selection_policy: str = "HEALTH_BASED",
    default_provider_type: str | None = None,
    default_provider_instance: str | None = None,
) -> tuple[ProviderSelectionService, ProviderHealthProber, MagicMock]:
    registry = MagicMock()
    registry.get_or_create_strategy.side_effect = lambda name, config=None: strategies.get(name)
    registry.get_strategy.side_effect = strategies.get
    registry.get_fallback_strategy.return_value = None

    config_port = MagicMock()
    config_port.get_provider_config.return_value = _make_provider_config(
        providers,
        selection_policy=selection_policy,
        default_provider_type=default_provider_type,
        default_provider_instance=default_provider_instance,
    )

    prober = ProviderHealthProber(registry=registry, logger=MagicMock())
    service = ProviderSelectionService(
        registry=registry,
        config_port=config_port,
        health_prober=prober,
    )
    return service, prober, registry


@pytest.mark.unit
class TestHealthBasedExclusionAndRanking:
    def test_excludes_unhealthy_primary_and_ranks_healthy_by_priority(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-central", priority=3)
        p3 = _make_provider("aws-west", priority=2)
        svc, _, _ = _build_selection_service(
            [p1, p2, p3],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("STS unreachable")),
                "aws-central": _strategy(ProviderHealthStatus.healthy()),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
            },
        )

        result = svc.select_provider_for_template(_make_template(provider_type="aws"))

        assert result.provider_name == "aws-west"
        assert result.alternatives == ["aws-central"]

    def test_excludes_missing_or_raising_strategies_before_ranking(self) -> None:
        p1 = _make_provider("aws-missing", priority=1)
        p2 = _make_provider("aws-broken", priority=2)
        p3 = _make_provider("aws-ok", priority=3)
        svc, _, registry = _build_selection_service(
            [p1, p2, p3],
            {
                "aws-missing": None,
                "aws-broken": _strategy(side_effect=RuntimeError("endpoint timeout")),
                "aws-ok": _strategy(ProviderHealthStatus.healthy()),
            },
        )
        original_get = registry.get_or_create_strategy.side_effect

        def _get_or_raise(name: str, config: Any = None) -> Any:
            if name == "aws-missing":
                raise RuntimeError("strategy init exploded")
            return original_get(name, config)

        registry.get_or_create_strategy.side_effect = _get_or_raise

        result = svc.select_active_provider()

        assert result.provider_name == "aws-ok"
        assert result.alternatives == []

    def test_api_capability_selection_excludes_unhealthy_compatible_instance(self) -> None:
        p1 = _make_provider("aws-east", priority=1, capabilities=["EC2Fleet"])
        p2 = _make_provider("aws-west", priority=2, capabilities=["EC2Fleet"])
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
            },
        )

        result = svc.select_provider_for_template(_make_template(provider_api="EC2Fleet"))

        assert result.provider_name == "aws-west"
        assert result.alternatives == []

    def test_default_fallback_skips_unhealthy_configured_default_instance(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
            },
            default_provider_instance="aws-east",
        )

        result = svc.select_provider_for_template(_make_template())

        assert result.provider_name == "aws-west"

    def test_explicit_pins_do_not_trigger_health_probes(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        strat = _strategy(ProviderHealthStatus.unhealthy("down"))
        svc, _, _ = _build_selection_service([p1], {"aws-east": strat})

        cli_pinned = svc.select_provider_for_template(_make_template(), provider_name="aws-east")
        tmpl_pinned = svc.select_provider_for_template(_make_template(provider_name="aws-east"))
        active_pinned = svc.select_active_provider(provider_name="aws-east")

        assert cli_pinned.provider_name == "aws-east"
        assert tmpl_pinned.provider_name == "aws-east"
        assert active_pinned.provider_name == "aws-east"
        strat.check_health.assert_not_called()


@pytest.mark.unit
class TestHealthBasedAllUnhealthyFailure:
    def test_all_unhealthy_multi_instance_raises_clear_value_error(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": None,
            },
        )

        with pytest.raises(NoHealthyProvidersError) as exc_info:
            svc.select_provider_for_template(_make_template(provider_type="aws"))

        err = exc_info.value
        assert isinstance(err, ValueError)
        assert err.candidates == ["aws-east", "aws-west"]
        assert "aws-east (unhealthy)" in str(err)
        assert "aws-west (unknown)" in str(err)

    def test_single_active_provider_unhealthy_raises_instead_of_bypassing_policy(self) -> None:
        p1 = _make_provider("aws-sole", priority=1)
        svc, _, _ = _build_selection_service(
            [p1],
            {"aws-sole": _strategy(ProviderHealthStatus.unhealthy("down"))},
        )

        with pytest.raises(NoHealthyProvidersError, match="aws-sole"):
            svc.select_active_provider()

        with pytest.raises(NoHealthyProvidersError, match="aws-sole"):
            svc.select_active_provider(provider_type="aws")

    def test_all_unhealthy_api_and_default_paths_raise(self) -> None:
        p1 = _make_provider("aws-sole", priority=1, capabilities=["EC2Fleet"])
        svc, _, _ = _build_selection_service(
            [p1],
            {"aws-sole": _strategy(ProviderHealthStatus.unhealthy("down"))},
            default_provider_instance="aws-sole",
        )

        with pytest.raises(NoHealthyProvidersError, match="aws-sole"):
            svc.select_provider_for_template(_make_template(provider_api="EC2Fleet"))

        with pytest.raises(NoHealthyProvidersError, match="aws-sole"):
            svc.select_provider_for_template(_make_template())

    def test_error_message_never_leaks_provider_secrets_or_raw_exception_text(self) -> None:
        secret_account = "123456789012"
        secret_arn = "arn:aws:iam::123456789012:role/OrbProdRole"
        secret_path = "/home/ops/.aws/credentials"
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(
                    ProviderHealthStatus.unhealthy(f"AccessDenied for {secret_arn}")
                ),
                "aws-west": _strategy(
                    side_effect=RuntimeError(f"Missing {secret_path} in {secret_account}")
                ),
            },
        )

        with pytest.raises(NoHealthyProvidersError) as exc_info:
            svc.select_active_provider()

        msg = str(exc_info.value)
        assert secret_account not in msg
        assert secret_arn not in msg
        assert secret_path not in msg
        assert "AccessDenied" not in msg


@pytest.mark.unit
class TestHealthBasedCachingAndBounds:
    def test_repeated_selections_reuse_ttl_cache_without_probing_every_request(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        s1 = _strategy(ProviderHealthStatus.unhealthy("down"))
        s2 = _strategy(ProviderHealthStatus.healthy())
        svc, prober, _ = _build_selection_service(
            [p1, p2],
            {"aws-east": s1, "aws-west": s2},
        )

        for _ in range(15):
            selected = svc.select_active_provider()
            assert selected.provider_name == "aws-west"

        assert s1.check_health.call_count == 1
        assert s2.check_health.call_count == 1

        # After invalidation (or TTL expiry), recovery on aws-east is picked up
        s1.check_health.return_value = ProviderHealthStatus.healthy()
        prober.invalidate()
        recovered = svc.select_active_provider()
        assert recovered.provider_name == "aws-east"
        assert s1.check_health.call_count == 2

    @pytest.mark.asyncio
    async def test_shares_cache_with_provider_registry_service_and_invalidates_on_update(
        self,
    ) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        s1 = _strategy(ProviderHealthStatus.healthy())
        s2 = _strategy(ProviderHealthStatus.healthy())
        svc, prober, registry = _build_selection_service(
            [p1, p2],
            {"aws-east": s1, "aws-west": s2},
        )
        registry_service = ProviderRegistryService(
            registry=registry,
            validation_service=MagicMock(),
            logger=MagicMock(),
            health_prober=prober,
        )

        # Warm the cache via ``orb providers health`` path
        await registry_service.probe_strategy_health("aws-east")
        await registry_service.probe_strategy_health("aws-west")
        assert s1.check_health.call_count == 1
        assert s2.check_health.call_count == 1

        # Selection reuses the warm cache with zero extra network calls
        selected = svc.select_active_provider()
        assert selected.provider_name == "aws-east"
        assert s1.check_health.call_count == 1
        assert s2.check_health.call_count == 1

        # Explicit health update invalidates aws-east so degradation is noticed immediately
        s1.check_health.return_value = ProviderHealthStatus.unhealthy("degraded")
        registry_service.update_provider_health("aws-east", {"is_healthy": False})
        failover = svc.select_active_provider()
        assert failover.provider_name == "aws-west"
        assert s1.check_health.call_count == 2
        assert s2.check_health.call_count == 1

    def test_concurrent_sync_selections_share_one_inflight_probe(self) -> None:
        p1 = _make_provider("aws-east", priority=1)

        def slow_healthy() -> ProviderHealthStatus:
            time.sleep(0.05)
            return ProviderHealthStatus.healthy()

        s1 = _strategy(side_effect=slow_healthy)
        svc, _, _ = _build_selection_service([p1], {"aws-east": s1})

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(svc.select_active_provider) for _ in range(8)]
            results = [f.result(timeout=2.0) for f in futures]

        assert {r.provider_name for r in results} == {"aws-east"}
        assert s1.check_health.call_count == 1

    def test_multiple_hung_candidates_share_one_timeout_budget_and_one_thread_each(self) -> None:
        release = threading.Event()
        p1 = _make_provider("hung-a", priority=1)
        p2 = _make_provider("hung-b", priority=2)
        p3 = _make_provider("fast-c", priority=3)
        s1 = _strategy(side_effect=lambda: release.wait(5) or ProviderHealthStatus.healthy())
        s2 = _strategy(side_effect=lambda: release.wait(5) or ProviderHealthStatus.healthy())
        s3 = _strategy(ProviderHealthStatus.healthy())
        _, prober, _ = _build_selection_service(
            [p1, p2, p3],
            {"hung-a": s1, "hung-b": s2, "fast-c": s3},
        )

        try:
            started = time.monotonic()
            snapshots = prober.probe_many_sync(
                ["hung-a", "hung-b", "fast-c"],
                timeout=0.06,
                ttl=30.0,
            )
            elapsed = time.monotonic() - started

            assert snapshots["hung-a"].status == "unhealthy"
            assert snapshots["hung-b"].status == "unhealthy"
            assert snapshots["fast-c"].status == "healthy"
            # Two hung providers must NOT add up to 2x5s; both share the 0.06s deadline
            assert elapsed < 0.5

            # Repeated probes while still hung do not spawn additional threads
            for _ in range(10):
                again = prober.probe_many_sync(["hung-a", "hung-b"], timeout=0.06, ttl=0)
                assert again["hung-a"].status == "unhealthy"
                assert again["hung-b"].status == "unhealthy"
            assert s1.check_health.call_count == 1
            assert s2.check_health.call_count == 1
        finally:
            release.set()

    def test_bootstrap_shares_one_health_prober_between_registry_service_and_selection(
        self,
    ) -> None:
        from orb.bootstrap.provider_services import _register_application_services
        from orb.domain.base.ports import ProviderConfigPort
        from orb.domain.base.ports.logging_port import LoggingPort
        from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
        from orb.domain.services.template_validation_domain_service import (
            TemplateValidationDomainService,
        )
        from orb.infrastructure.di.buses import CommandBus
        from orb.infrastructure.di.container import DIContainer
        from orb.providers.registry import get_provider_registry

        global_registry = get_provider_registry()
        saved_config_port = global_registry._config_port
        saved_selection_service = global_registry._selection_service
        try:
            container = DIContainer()
            container.register_singleton(ProviderConfigPort, lambda _: MagicMock())
            container.register_singleton(LoggingPort, lambda _: MagicMock())
            container.register_singleton(TemplateValidationDomainService, lambda _: MagicMock())
            container.register_singleton(CommandBus, lambda _: MagicMock())

            _register_application_services(container)

            prober = container.get(ProviderHealthProber)
            registry_svc = container.get(ProviderRegistryService)
            registry = container.get(ProviderRegistryPort)

            assert registry_svc._health_prober is prober
            assert registry._selection_service._health_prober is prober
        finally:
            global_registry._config_port = saved_config_port
            global_registry._selection_service = saved_selection_service
