"""Unit tests for HEALTH_BASED provider selection (#1010).

Covers:
- Unhealthy / unknown candidate exclusion before priority ranking (sync & async)
- Non-breaking fail-open to the lowest-priority candidate with a warning when all
  candidates probe unhealthy, unknown, or timed-out (including single-provider setups)
- Non-blocking asyncio execution on StartMachinesOrchestrator, StopMachinesOrchestrator,
  and TemplateConfigurationManager / HostFactory getAvailableTemplates (templateId,
  maxNumber, and attributes preserved even when probes fail or stall)
- Stop and return paths skipping health gating (routing to the machine's own provider
  or the non-health-gated priority pick with zero health probes)
- Typed ProviderHealthSnapshot flags (timed_out, probe_still_running), error-text
  sanitization, 30 s TTL caching, invalidation, concurrent deduplication, and
  single-thread / single-deadline bounds for hung provider APIs
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from orb.application.dto.queries import GetMachineQuery, GetTemplateQuery
from orb.application.provider.commands import ExecuteProviderOperationCommand
from orb.application.services.deprovisioning_orchestrator import DeprovisioningOrchestrator
from orb.application.services.machine_grouping_service import MachineGroupingService
from orb.application.services.orchestration.dtos import StartMachinesInput, StopMachinesInput
from orb.application.services.orchestration.start_machines import StartMachinesOrchestrator
from orb.application.services.orchestration.stop_machines import StopMachinesOrchestrator
from orb.application.services.provider_health_prober import (
    ProviderHealthProber,
    ProviderHealthSnapshot,
)
from orb.application.services.provider_registry_service import ProviderRegistryService
from orb.infrastructure.adapters.provider_selection_adapter import ProviderSelectionAdapter
from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.services.provider_selection_service import ProviderSelectionService
from orb.infrastructure.template.configuration_manager import TemplateConfigurationManager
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
    prober_logger: Any = "default",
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

    effective_logger = MagicMock() if prober_logger == "default" else prober_logger
    prober = ProviderHealthProber(registry=registry, logger=effective_logger)
    service = ProviderSelectionService(
        registry=registry,
        config_port=config_port,
        health_prober=prober,
    )
    registry.select_active_provider.side_effect = service.select_active_provider
    registry.select_provider_for_template.side_effect = service.select_provider_for_template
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
        call_logger = MagicMock()

        result = svc.select_provider_for_template(
            _make_template(provider_type="aws"), logger=call_logger
        )

        assert result.provider_name == "aws-west"
        assert result.alternatives == ["aws-central"]

    def test_excludes_missing_or_raising_strategies_before_ranking(self) -> None:
        p1 = _make_provider("aws-raising", priority=1)
        p2 = _make_provider("aws-missing", priority=2)
        p3 = _make_provider("aws-broken", priority=3)
        p4 = _make_provider("aws-ok", priority=4)
        svc, _, registry = _build_selection_service(
            [p1, p2, p3, p4],
            {
                "aws-raising": None,
                "aws-missing": None,
                "aws-broken": _strategy(side_effect=RuntimeError("endpoint timeout")),
                "aws-ok": _strategy(ProviderHealthStatus.healthy()),
            },
        )
        original_get = registry.get_or_create_strategy.side_effect

        def _get_or_raise(name: str, config: Any = None) -> Any:
            if name == "aws-raising":
                raise RuntimeError("strategy init exploded")
            return original_get(name, config)

        registry.get_or_create_strategy.side_effect = _get_or_raise

        result = svc.select_active_provider(logger=MagicMock())
        typed_result = svc.select_active_provider(provider_type="aws", logger=MagicMock())

        assert result.provider_name == "aws-ok"
        assert result.alternatives == []
        assert typed_result.provider_name == "aws-ok"

    def test_api_capability_and_default_selection_under_health_based_and_other_policies(
        self,
    ) -> None:
        p1 = _make_provider("aws-east", priority=1, capabilities=["EC2Fleet"])
        p2 = _make_provider("aws-west", priority=2, capabilities=["EC2Fleet"])
        p3 = _make_provider("k8s-main", ptype="k8s", priority=1, capabilities=["Pod"])
        svc, _, _ = _build_selection_service(
            [p1, p2, p3],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
                "k8s-main": _strategy(ProviderHealthStatus.healthy()),
            },
            default_provider_instance="k8s-main",
            default_provider_type="aws",
        )

        api_res = svc.select_provider_for_template(
            _make_template(provider_api="EC2Fleet"), logger=MagicMock()
        )
        assert api_res.provider_name == "aws-west"
        assert api_res.alternatives == []

        # Configured default k8s-main is healthy (and outside typed aws candidates), so it wins
        default_healthy = svc.select_provider_for_template(_make_template(), logger=MagicMock())
        assert default_healthy.provider_name == "k8s-main"

        # When configured default is unhealthy, falls back to healthy default_provider_type candidate
        svc_unhealthy_def, _, _ = _build_selection_service(
            [p1, p2, p3],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
                "k8s-main": _strategy(ProviderHealthStatus.unhealthy("down")),
            },
            default_provider_instance="k8s-main",
            default_provider_type="aws",
        )
        default_failover = svc_unhealthy_def.select_provider_for_template(_make_template())
        assert default_failover.provider_name == "aws-west"

        # Non-HEALTH_BASED API selection takes _select_best_compatible_instance branch
        svc_priority, _, _ = _build_selection_service(
            [p1, p2],
            {"aws-east": _strategy(ProviderHealthStatus.unhealthy("down"))},
            selection_policy="FIRST_AVAILABLE",
        )
        non_hb_api = svc_priority.select_provider_for_template(
            _make_template(provider_api="EC2Fleet")
        )
        assert non_hb_api.provider_name == "aws-east"
        assert svc_priority._apply_load_balancing_strategy([p2, p1], "FIRST_AVAILABLE") is p2
        assert svc_priority._apply_load_balancing_strategy([p2, p1], "ROUND_ROBIN") is p1

    def test_explicit_pins_and_check_health_false_do_not_trigger_probes(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        s1 = _strategy(ProviderHealthStatus.unhealthy("down"))
        s2 = _strategy(ProviderHealthStatus.healthy())
        svc, prober, registry = _build_selection_service([p1, p2], {"aws-east": s1, "aws-west": s2})
        reg_svc = ProviderRegistryService(
            registry=registry,
            validation_service=MagicMock(),
            logger=MagicMock(),
            health_prober=prober,
        )
        adapter = ProviderSelectionAdapter(reg_svc)

        assert (
            svc.select_provider_for_template(
                _make_template(), provider_name="aws-east", logger=MagicMock()
            ).provider_name
            == "aws-east"
        )
        assert (
            svc.select_provider_for_template(
                _make_template(provider_name="aws-east"), logger=MagicMock()
            ).provider_name
            == "aws-east"
        )
        assert (
            svc.select_active_provider(provider_name="aws-east", logger=MagicMock()).provider_name
            == "aws-east"
        )
        assert adapter.select_active_provider(check_health=False).provider_name == "aws-east"
        assert (
            adapter.select_active_provider(provider_type="aws", check_health=False).provider_name
            == "aws-east"
        )
        s1.check_health.assert_not_called()
        s2.check_health.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_selection_entry_points_cover_all_branches_without_blocking(self) -> None:
        p1 = _make_provider("aws-east", priority=1, capabilities=["EC2Fleet"])
        p2 = _make_provider("aws-west", priority=2, capabilities=["EC2Fleet"])
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-west": _strategy(ProviderHealthStatus.healthy()),
            },
        )

        active = await svc.select_active_provider_async(logger=MagicMock())
        typed = await svc.select_active_provider_async(provider_type="aws")
        pinned = await svc.select_active_provider_async(provider_name="aws-east")
        skipped = await svc.select_active_provider_async(check_health=False)
        by_cli = await svc.select_provider_for_template_async(
            _make_template(), provider_name="aws-east", logger=MagicMock()
        )
        by_explicit = await svc.select_provider_for_template_async(
            _make_template(provider_name="aws-east")
        )
        by_type = await svc.select_provider_for_template_async(_make_template(provider_type="aws"))
        by_api = await svc.select_provider_for_template_async(
            _make_template(provider_api="EC2Fleet")
        )
        by_default = await svc.select_provider_for_template_async(_make_template())

        assert active.provider_name == "aws-west"
        assert typed.provider_name == "aws-west"
        assert pinned.provider_name == "aws-east"
        assert skipped.provider_name == "aws-east"
        assert by_cli.provider_name == "aws-east"
        assert by_explicit.provider_name == "aws-east"
        assert by_type.provider_name == "aws-west"
        assert by_api.provider_name == "aws-west"
        assert by_default.provider_name == "aws-west"

        with pytest.raises(ValueError, match="No enabled instances"):
            await svc.select_provider_for_template_async(_make_template(provider_type="gcp"))
        with pytest.raises(ValueError, match="No providers support API"):
            await svc.select_provider_for_template_async(_make_template(provider_api="UnknownAPI"))

        svc_non_hb, _, _ = _build_selection_service(
            [p1, p2],
            {"aws-east": _strategy(ProviderHealthStatus.unhealthy("down"))},
            selection_policy="FIRST_AVAILABLE",
        )
        assert (
            await svc_non_hb.select_active_provider_async(provider_type="aws")
        ).provider_name == "aws-east"
        assert (
            await svc_non_hb.select_provider_for_template_async(_make_template(provider_type="aws"))
        ).provider_name == "aws-east"
        assert (
            await svc_non_hb.select_provider_for_template_async(
                _make_template(provider_api="EC2Fleet")
            )
        ).provider_name == "aws-east"
        assert (
            await svc_non_hb.select_provider_for_template_async(_make_template())
        ).provider_name == "aws-east"


@pytest.mark.unit
class TestHealthBasedFailOpenAndSanitization:
    def test_all_unhealthy_multi_instance_fails_open_to_priority_pick_with_warning(self) -> None:
        p1 = _make_provider("aws-backup", priority=2)
        p2 = _make_provider("aws-primary", priority=1)
        svc, _, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-backup": _strategy(ProviderHealthStatus.unhealthy("down")),
                "aws-primary": None,
            },
        )
        svc._logger = MagicMock()

        result = svc.select_provider_for_template(_make_template(provider_type="aws"))

        assert result.provider_name == "aws-primary"
        assert result.alternatives == []
        warning_messages = [
            call.args[0] % call.args[1:] for call in svc._logger.warning.call_args_list
        ]
        assert any("falling back to priority pick 'aws-primary'" in msg for msg in warning_messages)

    def test_single_provider_unhealthy_fails_open_across_all_selection_paths(self) -> None:
        p1 = _make_provider("aws-sole", priority=1, capabilities=["EC2Fleet"])
        svc, _, _ = _build_selection_service(
            [p1],
            {"aws-sole": _strategy(ProviderHealthStatus.unhealthy("down"))},
            default_provider_instance="aws-sole",
        )
        svc._logger = MagicMock()

        assert svc.select_active_provider().provider_name == "aws-sole"
        assert svc.select_active_provider(provider_type="aws").provider_name == "aws-sole"
        assert (
            svc.select_provider_for_template(_make_template(provider_api="EC2Fleet")).provider_name
            == "aws-sole"
        )
        assert svc.select_provider_for_template(_make_template()).provider_name == "aws-sole"
        assert svc._health_based_selection([p1]) is p1

    def test_snapshots_and_selection_warnings_never_expose_provider_secrets(self) -> None:
        secret_account = "123456789012"
        secret_arn = "arn:aws:iam::123456789012:role/OrbProdRole"
        secret_path = "/home/ops/.aws/credentials"
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        svc, prober, _ = _build_selection_service(
            [p1, p2],
            {
                "aws-east": _strategy(
                    ProviderHealthStatus.unhealthy(f"AccessDenied for {secret_arn}")
                ),
                "aws-west": _strategy(
                    side_effect=RuntimeError(f"Missing {secret_path} in {secret_account}")
                ),
            },
            prober_logger=None,
        )
        svc._logger = MagicMock()

        result = svc.select_active_provider()
        assert result.provider_name == "aws-east"

        for snap in prober.probe_many_sync(["aws-east", "aws-west"]).values():
            assert secret_account not in snap.message
            assert secret_arn not in snap.message
            assert secret_path not in snap.message
            assert "AccessDenied" not in snap.message

        for call in svc._logger.warning.call_args_list:
            rendered = call.args[0] % call.args[1:]
            assert secret_account not in rendered
            assert secret_arn not in rendered
            assert secret_path not in rendered

    def test_validation_guards_on_empty_candidates_and_disabled_providers(self) -> None:
        p_disabled = _make_provider("aws-off", enabled=False)
        svc, _, _ = _build_selection_service([p_disabled], {})

        with pytest.raises(ValueError, match="No enabled providers"):
            svc.select_provider_for_template(_make_template())
        with pytest.raises(ValueError, match="No provider instances"):
            svc._rank_candidates([])
        with pytest.raises(ValueError, match="No provider instances"):
            svc._filter_healthy_instances([])


@pytest.mark.unit
class TestAsyncCallersStopReturnAndHostFactoryTemplates:
    @pytest.mark.asyncio
    async def test_hostfactory_template_path_under_health_based_is_non_blocking_and_returns_hf_fields(
        self, tmp_path: Path
    ) -> None:
        template_file = tmp_path / "awsprov_templates.json"
        template_file.write_text(
            json.dumps(
                {
                    "templates": [
                        {
                            "templateId": "hf-aws-1",
                            "maxNumber": 4,
                            "vmType": "t3.medium",
                            "imageId": "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64",
                            "subnetId": "subnet-12345",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        p1 = _make_provider("aws-sole", priority=1)

        def slow_unhealthy_probe() -> ProviderHealthStatus:
            time.sleep(0.12)
            return ProviderHealthStatus.unhealthy("probe timed out")

        strat = _strategy(side_effect=slow_unhealthy_probe)
        strat.execute_operation = AsyncMock(
            return_value=SimpleNamespace(
                success=True,
                data={
                    "resolved_images": {
                        "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64": "ami-0123456789abcdef0"
                    }
                },
                error_message=None,
            )
        )
        svc, prober, registry = _build_selection_service([p1], {"aws-sole": strat})
        reg_service = ProviderRegistryService(
            registry=registry,
            validation_service=MagicMock(),
            logger=MagicMock(),
            health_prober=prober,
        )

        config_manager = MagicMock()
        config_manager.get_provider_config.return_value = svc._get_provider_config()

        hf_strategy = HostFactorySchedulerStrategy()
        hf_strategy._config_manager = config_manager
        hf_strategy._config_value_port = config_manager
        hf_strategy._provider_config_port = config_manager
        hf_strategy._config_paths_port = config_manager
        hf_strategy._provider_registry_service = reg_service
        hf_strategy.get_template_paths = MagicMock(return_value=[str(template_file)])

        template_manager = TemplateConfigurationManager(
            config_manager=config_manager,
            scheduler_strategy=hf_strategy,
            logger=MagicMock(),
            provider_registry_service=reg_service,
            registry=registry,
        )

        ticks = 0
        done = False

        async def _heartbeat() -> None:
            nonlocal ticks
            while not done:
                await asyncio.sleep(0.01)
                ticks += 1

        ticker = asyncio.create_task(_heartbeat())
        try:
            loaded_dtos = await template_manager.load_templates(force_refresh=True)
        finally:
            done = True
            await ticker

        # Event loop continued running while the 120ms blocking probe executed off-loop
        assert ticks >= 3

        hf_payload = hf_strategy.format_templates_response(loaded_dtos)
        assert len(hf_payload["templates"]) == 1
        item = hf_payload["templates"][0]
        assert item["templateId"] == "hf-aws-1"
        assert item["maxNumber"] == 4
        assert "attributes" in item
        assert set(item["attributes"]).issuperset({"type", "ncpus", "nram"})
        assert template_manager._is_image_resolution_enabled() is True

    @pytest.mark.asyncio
    async def test_start_machines_runs_health_selection_off_the_event_loop(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)

        def slow_unhealthy() -> ProviderHealthStatus:
            time.sleep(0.1)
            return ProviderHealthStatus.unhealthy("down")

        s1 = _strategy(side_effect=slow_unhealthy)
        s2 = _strategy(ProviderHealthStatus.healthy())
        _, prober, registry = _build_selection_service([p1, p2], {"aws-east": s1, "aws-west": s2})
        reg_service = ProviderRegistryService(
            registry=registry,
            validation_service=MagicMock(),
            logger=MagicMock(),
            health_prober=prober,
        )

        dispatched: list[ExecuteProviderOperationCommand] = []

        async def _exec_cmd(cmd: Any) -> None:
            if isinstance(cmd, ExecuteProviderOperationCommand):
                dispatched.append(cmd)
                cmd.result = {"success": True, "data": {"results": {"i-1": True}}}

        cmd_bus = MagicMock()
        cmd_bus.execute = AsyncMock(side_effect=_exec_cmd)
        query_bus = MagicMock()
        query_bus.execute = AsyncMock(return_value=None)

        orchestrator = StartMachinesOrchestrator(
            command_bus=cmd_bus,
            query_bus=query_bus,
            logger=MagicMock(),
            provider_registry_service=reg_service,
        )

        ticks = 0
        done = False

        async def _heartbeat() -> None:
            nonlocal ticks
            while not done:
                await asyncio.sleep(0.01)
                ticks += 1

        ticker = asyncio.create_task(_heartbeat())
        try:
            output = await orchestrator.execute(StartMachinesInput(machine_ids=["i-1"]))
        finally:
            done = True
            await ticker

        assert output.success is True
        assert dispatched[0].strategy_override == "aws-west"
        assert ticks >= 2

    @pytest.mark.asyncio
    async def test_stop_and_return_skip_health_probes_and_prefer_machine_owner(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        s1 = _strategy(ProviderHealthStatus.unhealthy("API degraded"))
        s2 = _strategy(ProviderHealthStatus.healthy())
        _, prober, registry = _build_selection_service([p1, p2], {"aws-east": s1, "aws-west": s2})
        reg_service = ProviderRegistryService(
            registry=registry,
            validation_service=MagicMock(),
            logger=MagicMock(),
            health_prober=prober,
        )
        selection_adapter = ProviderSelectionAdapter(reg_service)

        dispatched: list[ExecuteProviderOperationCommand] = []

        async def _exec_cmd(cmd: Any) -> None:
            if isinstance(cmd, ExecuteProviderOperationCommand):
                dispatched.append(cmd)
                cmd.result = {
                    "success": True,
                    "data": {"results": {iid: True for iid in cmd.operation.instance_ids}},
                }

        cmd_bus = MagicMock()
        cmd_bus.execute = AsyncMock(side_effect=_exec_cmd)

        # m-west carries its own provider_name="aws-west"; m-anon has none -> priority pick aws-east
        dtos = {
            "m-west": SimpleNamespace(
                machine_id="m-west",
                provider_name="aws-west",
                provider_data={},
                provider_api="EC2Fleet",
                resource_id="fleet-w",
                request_id="req-w",
            ),
            "m-anon": SimpleNamespace(
                machine_id="m-anon",
                provider_name="",
                provider_data={},
                provider_api="EC2Fleet",
                resource_id="fleet-e",
                request_id="req-e",
            ),
        }
        query_bus = MagicMock()
        query_bus.execute = AsyncMock(
            side_effect=lambda q: dtos.get(q.machine_id) if isinstance(q, GetMachineQuery) else None
        )

        stop_orch = StopMachinesOrchestrator(
            command_bus=cmd_bus,
            query_bus=query_bus,
            logger=MagicMock(),
            provider_registry_service=reg_service,
        )
        out = await stop_orch.execute(StopMachinesInput(machine_ids=["m-west", "m-anon"]))

        assert out.success is True
        assert sorted(out.stopped_machines) == ["m-anon", "m-west"]
        routes = {cmd.strategy_override: cmd.operation.instance_ids for cmd in dispatched}
        assert routes == {"aws-west": ["m-west"], "aws-east": ["m-anon"]}
        # Zero health probes executed on stop!
        s1.check_health.assert_not_called()
        s2.check_health.assert_not_called()

        # Return path: MachineGroupingService fallback for legacy machine without provider_name
        # also skips health gating, and DeprovisioningOrchestrator pins GetTemplateQuery.provider_name
        legacy_machine = SimpleNamespace(
            machine_id=SimpleNamespace(value="i-legacy"),
            provider_type="aws",
            provider_name="",
            provider_api="EC2Fleet",
            resource_id="fleet-legacy",
            request_id="",
            template_id="tmpl-1",
        )
        uow = MagicMock()
        uow.__enter__.return_value = uow
        uow.machines.get_by_id.return_value = legacy_machine
        uow.machines.find_by_id.return_value = legacy_machine
        uow_factory = MagicMock()
        uow_factory.create_unit_of_work.return_value = uow

        grouping = MachineGroupingService(
            uow_factory=uow_factory,
            logger=MagicMock(),
            provider_selection_port=selection_adapter,
        )
        assert grouping.group_by_provider(["i-legacy"]) == {
            ("aws", "aws-east", "EC2Fleet"): ["i-legacy"]
        }
        res_groups, skipped = grouping.group_by_resource(["i-legacy"])
        assert skipped == []
        assert ("aws-east", "EC2Fleet", "fleet-legacy") in res_groups
        s1.check_health.assert_not_called()
        s2.check_health.assert_not_called()

        seen_template_queries: list[GetTemplateQuery] = []

        async def _deprov_query(q: Any) -> Any:
            if isinstance(q, GetTemplateQuery):
                seen_template_queries.append(q)
                return SimpleNamespace(template_id=q.template_id)
            return None

        deprov_qbus = MagicMock()
        deprov_qbus.execute = AsyncMock(side_effect=_deprov_query)
        selection_port_mock = MagicMock()
        selection_port_mock.execute_operation = AsyncMock(
            return_value=SimpleNamespace(success=True, error_message=None, metadata={})
        )
        scheduler_mock = MagicMock()
        scheduler_mock.format_template_for_provider.return_value = {"template_id": "tmpl-1"}
        deprov = DeprovisioningOrchestrator(
            uow_factory=uow_factory,
            logger=MagicMock(),
            query_bus=deprov_qbus,
            provider_selection_port=selection_port_mock,
            scheduler=scheduler_mock,
            config_manager=MagicMock(),
        )
        await deprov.execute_deprovisioning(
            {("aws-east", "EC2Fleet", "fleet-legacy"): [legacy_machine]},
            SimpleNamespace(request_id="ret-1"),
        )
        assert len(seen_template_queries) == 1
        assert seen_template_queries[0].provider_name == "aws-east"

        # Explicit provider_name / provider_type, empty list, failed op, and unresolvable fallback
        empty_out = await stop_orch.execute(StopMachinesInput(machine_ids=[]))
        assert empty_out.success is True
        assert empty_out.stopped_machines == []

        pinned_out = await stop_orch.execute(
            StopMachinesInput(machine_ids=["m-anon"], provider_name="aws-west")
        )
        assert pinned_out.success is True
        typed_out = await stop_orch.execute(
            StopMachinesInput(machine_ids=["m-anon"], provider_type="aws")
        )
        assert typed_out.success is True

        fail_bus = MagicMock()
        fail_bus.execute = AsyncMock(
            side_effect=lambda cmd: (
                setattr(cmd, "result", {"success": False})
                if isinstance(cmd, ExecuteProviderOperationCommand)
                else None
            )
        )
        fail_stop = StopMachinesOrchestrator(
            command_bus=fail_bus,
            query_bus=query_bus,
            logger=MagicMock(),
            provider_registry_service=reg_service,
        )
        failed_out = await fail_stop.execute(StopMachinesInput(machine_ids=["m-west"]))
        assert failed_out.success is False
        assert failed_out.failed_machines == ["m-west"]

        broken_reg = MagicMock()
        broken_reg.select_active_provider.side_effect = RuntimeError("no active providers")
        broken_stop = StopMachinesOrchestrator(
            command_bus=cmd_bus,
            query_bus=query_bus,
            logger=MagicMock(),
            provider_registry_service=broken_reg,
        )
        err_out = await broken_stop.execute(StopMachinesInput(machine_ids=["m-anon"]))
        assert err_out.success is False
        assert err_out.failed_machines == ["m-anon"]


@pytest.mark.unit
class TestHealthProberFlagsCachingAndBounds:
    def test_repeated_selections_reuse_ttl_cache_and_invalidate_selective_or_all(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)
        s1 = _strategy(ProviderHealthStatus.unhealthy("down"))
        s2 = _strategy(ProviderHealthStatus.healthy())
        svc, prober, _ = _build_selection_service(
            [p1, p2],
            {"aws-east": s1, "aws-west": s2},
        )

        for _ in range(10):
            assert svc.select_active_provider().provider_name == "aws-west"
        assert s1.check_health.call_count == 1
        assert s2.check_health.call_count == 1

        s1.check_health.return_value = ProviderHealthStatus.healthy()
        prober.invalidate("aws-east")
        assert svc.select_active_provider().provider_name == "aws-east"
        assert s1.check_health.call_count == 2
        assert s2.check_health.call_count == 1

        prober.invalidate()
        assert svc.select_active_provider().provider_name == "aws-east"
        assert s1.check_health.call_count == 3

    @pytest.mark.asyncio
    async def test_shares_cache_with_registry_service_and_covers_async_probe_branches(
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

        assert await prober.probe_many_async([]) == {}
        batch = await prober.probe_many_async(["aws-east", "aws-west"])
        assert batch["aws-east"].status == "healthy"
        # Cached hit in probe_async
        cached_hit = await registry_service.probe_strategy_health("aws-east")
        assert cached_hit.status == "healthy"
        assert s1.check_health.call_count == 1

        selected = svc.select_active_provider()
        assert selected.provider_name == "aws-east"
        assert s1.check_health.call_count == 1

        # Exception path in probe_async
        s1.check_health.side_effect = RuntimeError("boom")
        registry_service.update_provider_health("aws-east", {"is_healthy": False})
        errored = await prober.probe_async("aws-east")
        assert errored.status == "unhealthy"
        assert errored.timed_out is False

        # Missing strategy path in probe_async
        missing = await prober.probe_async("no-such-provider")
        assert missing.status == "unknown"

        # Cancellation path in probe_async
        gate = threading.Event()
        s2.check_health.side_effect = lambda: (gate.wait(2), ProviderHealthStatus.healthy())[1]
        prober.invalidate("aws-west")
        task = asyncio.create_task(prober.probe_async("aws-west", timeout=2.0, ttl=0))
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        gate.set()
        for _ in range(20):
            if all(f.future.done() for f in prober._active_probes.values()):
                break
            time.sleep(0.01)
        s2.check_health.side_effect = None
        s2.check_health.return_value = ProviderHealthStatus.healthy()
        post_cancel = await prober.probe_async("aws-west", timeout=0.5, ttl=0)
        assert post_cancel.status == "healthy"

    def test_concurrent_sync_selections_share_one_inflight_probe(self) -> None:
        p1 = _make_provider("aws-east", priority=1)
        p2 = _make_provider("aws-west", priority=2)

        def slow_healthy() -> ProviderHealthStatus:
            time.sleep(0.05)
            return ProviderHealthStatus.healthy()

        s1 = _strategy(side_effect=slow_healthy)
        s2 = _strategy(ProviderHealthStatus.healthy())
        svc, _, _ = _build_selection_service([p1, p2], {"aws-east": s1, "aws-west": s2})

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(svc.select_active_provider) for _ in range(8)]
            results = [f.result(timeout=2.0) for f in futures]

        assert {r.provider_name for r in results} == {"aws-east"}
        assert s1.check_health.call_count == 1

    @pytest.mark.asyncio
    async def test_hung_probe_sets_typed_snapshot_flags_and_recovers_after_thread_exits(
        self,
    ) -> None:
        release = threading.Event()
        p1 = _make_provider("hung-a", priority=1)
        p2 = _make_provider("hung-b", priority=2)
        p3 = _make_provider("fast-c", priority=3)
        p4 = _make_provider("hung-async", priority=4)
        s1 = _strategy(side_effect=lambda: (release.wait(5), ProviderHealthStatus.healthy())[1])
        s2 = _strategy(side_effect=lambda: (release.wait(5), ProviderHealthStatus.healthy())[1])
        s3 = _strategy(ProviderHealthStatus.healthy())
        s4 = _strategy(side_effect=lambda: (release.wait(5), ProviderHealthStatus.healthy())[1])
        _, prober, _ = _build_selection_service(
            [p1, p2, p3, p4],
            {"hung-a": s1, "hung-b": s2, "fast-c": s3, "hung-async": s4},
        )

        try:
            direct_sync = prober.probe_sync("fast-c", timeout=0.5, ttl=0)
            assert direct_sync.status == "healthy"

            started = time.monotonic()
            snapshots = prober.probe_many_sync(
                ["hung-a", "hung-b", "fast-c"],
                timeout=0.05,
                ttl=30.0,
            )
            elapsed = time.monotonic() - started

            assert isinstance(snapshots["hung-a"], ProviderHealthSnapshot)
            assert snapshots["hung-a"].status == "unhealthy"
            assert snapshots["hung-a"].timed_out is True
            assert snapshots["hung-a"].probe_still_running is False
            assert snapshots["hung-b"].timed_out is True
            assert snapshots["fast-c"].status == "healthy"
            assert snapshots["fast-c"].timed_out is False
            assert elapsed < 0.5

            # Subsequent probe while worker thread is still hung sets probe_still_running=True
            again = prober.probe_many_sync(["hung-a"], timeout=0.05, ttl=0)
            assert again["hung-a"].timed_out is True
            assert again["hung-a"].probe_still_running is True
            assert s1.check_health.call_count == 1

            # Fresh async timeout path (no prior timed-out future) hits asyncio.TimeoutError
            fresh_async_timeout = await prober.probe_async("hung-async", timeout=0.05, ttl=0)
            assert fresh_async_timeout.status == "unhealthy"
            assert fresh_async_timeout.timed_out is True
            assert fresh_async_timeout.probe_still_running is False

            # Short-circuited async path on already-timed-out provider sets probe_still_running=True
            async_snap = await prober.probe_async("hung-b", timeout=0.05, ttl=0)
            assert async_snap.timed_out is True
            assert async_snap.probe_still_running is True
        finally:
            release.set()

        # Once the hung worker thread finishes, a fresh probe (ttl=0) runs cleanly
        for _ in range(20):
            if all(f.future.done() for f in prober._active_probes.values()):
                break
            time.sleep(0.01)
        recovered = await prober.probe_async("hung-a", timeout=0.5, ttl=0)
        assert recovered.status == "healthy"
        assert recovered.timed_out is False
        assert recovered.probe_still_running is False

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

            # Resolve ProviderHealthProber first (before ProviderRegistryPort) to cover lazy init branch
            prober = container.get(ProviderHealthProber)
            registry_svc = container.get(ProviderRegistryService)
            registry = container.get(ProviderRegistryPort)

            assert registry_svc._health_prober is prober
            assert registry._selection_service._health_prober is prober
        finally:
            global_registry._config_port = saved_config_port
            global_registry._selection_service = saved_selection_service
