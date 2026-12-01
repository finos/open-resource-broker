"""Unit tests for system_command_handlers.

Handlers fall into two groups:
- CQRS-compliant: dispatch through QueryBus — tested by asserting the correct query type
  is passed to a mocked bus.
- Non-bus: interact with the container or other infrastructure directly — tested by
  mocking those dependencies.
"""

import argparse
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.utilities.cli_handlers import handler_method


def _ns(**kwargs) -> argparse.Namespace:
    ns = argparse.Namespace()
    for k, v in kwargs.items():
        setattr(ns, k, v)
    return ns


def _mock_container_with_query_bus(query_return=None):
    """Return (container, query_bus) with query_bus.execute returning query_return."""
    from orb.application.ports.query_bus_port import QueryBusPort

    container = MagicMock()
    query_bus = AsyncMock()
    query_bus.execute = AsyncMock(return_value=query_return)
    container.get.side_effect = lambda t: query_bus if t is QueryBusPort else MagicMock()
    return container, query_bus


# ---------------------------------------------------------------------------
# Reload handler
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestStubHandlers:
    @pytest.mark.asyncio
    async def test_handle_reload_provider_config_returns_interface_response(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.application.services.provider_registry_service import ProviderRegistryService
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_reload_provider_config = handler_method(
            SystemCommandHandlers, "reload_provider_config"
        )

        mock_formatter = MagicMock(spec=ResponseFormattingService)
        mock_formatter.format_error.return_value = InterfaceResponse(
            data={"success": False, "error": "Reload not supported by current provider registry"},
            exit_code=1,
        )
        mock_registry = MagicMock(spec=ProviderRegistryService)
        mock_container = MagicMock()
        mock_container.get.side_effect = lambda t: (
            mock_formatter if t is ResponseFormattingService else mock_registry
        )

        result = await handle_reload_provider_config(_ns(_container=mock_container))

        assert isinstance(result, InterfaceResponse)


# ---------------------------------------------------------------------------
# CQRS handlers — assert correct query type dispatched
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHandleProviderHealth:
    @pytest.mark.asyncio
    async def test_dispatches_get_system_status_query(self):
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_provider_health = handler_method(SystemCommandHandlers, "provider_health")

        orchestrator = AsyncMock()
        orchestrator.execute = AsyncMock(
            return_value=MagicMock(health={"status": "ok"}, message="ok")
        )
        formatter = ResponseFormattingService(MagicMock())
        container = MagicMock()
        container.get.side_effect = lambda t: (
            formatter if t is ResponseFormattingService else orchestrator
        )

        result = await handle_provider_health(_ns(_container=container))

        orchestrator.execute.assert_awaited_once()
        assert "health" in result.data


@pytest.mark.unit
class TestHandleProviderConfig:
    @pytest.mark.asyncio
    async def test_dispatches_get_provider_config_query(self):
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_provider_config = handler_method(SystemCommandHandlers, "provider_config")

        orchestrator = AsyncMock()
        orchestrator.execute = AsyncMock(
            return_value=MagicMock(config={"provider": "aws"}, message="ok")
        )
        formatter = ResponseFormattingService(MagicMock())
        container = MagicMock()
        container.get.side_effect = lambda t: (
            formatter if t is ResponseFormattingService else orchestrator
        )

        result = await handle_provider_config(_ns(_container=container))

        orchestrator.execute.assert_awaited_once()
        assert "config" in result.data


@pytest.mark.unit
class TestHandleProviderMetrics:
    @pytest.mark.asyncio
    async def test_dispatches_get_provider_metrics_query_with_provider_name(self):
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_provider_metrics = handler_method(SystemCommandHandlers, "provider_metrics")

        orchestrator = AsyncMock()
        orchestrator.execute = AsyncMock(
            return_value=MagicMock(metrics={"latency_ms": 42}, message="ok")
        )
        formatter = ResponseFormattingService(MagicMock())
        container = MagicMock()
        container.get.side_effect = lambda t: (
            formatter if t is ResponseFormattingService else orchestrator
        )

        result = await handle_provider_metrics(_ns(provider_name="aws", _container=container))

        orchestrator.execute.assert_awaited_once()
        call_input = orchestrator.execute.call_args[0][0]
        assert call_input.provider_name == "aws"
        assert "metrics" in result.data

    @pytest.mark.asyncio
    async def test_dispatches_with_no_provider_name(self):
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_provider_metrics = handler_method(SystemCommandHandlers, "provider_metrics")

        orchestrator = AsyncMock()
        orchestrator.execute = AsyncMock(return_value=MagicMock(metrics={}, message="ok"))
        container = MagicMock()
        container.get.return_value = orchestrator

        await handle_provider_metrics(_ns(_container=container))

        call_input = orchestrator.execute.call_args[0][0]
        assert call_input.provider_name is None


@pytest.mark.unit
class TestHandleSystemStatus:
    @pytest.mark.asyncio
    async def test_dispatches_get_system_status_query_with_flags(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.application.queries.system import GetSystemStatusQuery
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_system_status = handler_method(SystemCommandHandlers, "system_status")

        container, query_bus = _mock_container_with_query_bus(query_return={"healthy": True})
        mock_formatter = MagicMock(spec=ResponseFormattingService)
        mock_formatter.format_system_status.return_value = InterfaceResponse(
            data={"system_status": {"healthy": True}}, exit_code=0
        )
        container.get.side_effect = lambda t: (
            query_bus if t.__name__ == "QueryBusPort" else mock_formatter
        )

        result = await handle_system_status(_ns(verbose=True, _container=container))

        query_bus.execute.assert_awaited_once()
        q = query_bus.execute.call_args[0][0]
        assert isinstance(q, GetSystemStatusQuery)
        assert q.include_provider_health is True
        assert q.verbose is True
        assert isinstance(result, InterfaceResponse)
        assert "system_status" in result.data

    @pytest.mark.asyncio
    async def test_detailed_defaults_to_false_when_not_set(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.application.queries.system import GetSystemStatusQuery
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_system_status = handler_method(SystemCommandHandlers, "system_status")

        container, query_bus = _mock_container_with_query_bus(query_return={})
        mock_formatter = MagicMock(spec=ResponseFormattingService)
        mock_formatter.format_system_status.return_value = InterfaceResponse(data={}, exit_code=0)
        container.get.side_effect = lambda t: (
            query_bus if t.__name__ == "QueryBusPort" else mock_formatter
        )

        await handle_system_status(_ns(_container=container))

        q = query_bus.execute.call_args[0][0]
        assert isinstance(q, GetSystemStatusQuery)
        assert q.verbose is False


# ---------------------------------------------------------------------------
# handle_list_providers — uses ConfigurationPort via container
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHandleListProviders:
    @pytest.mark.asyncio
    async def test_returns_providers_from_config_port(self):
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_list_providers = handler_method(SystemCommandHandlers, "list_providers")

        mock_result = MagicMock()
        mock_result.providers = [{"name": "aws-default", "type": "aws", "region": "us-east-1"}]
        mock_result.count = 1
        mock_result.selection_policy = "round-robin"
        mock_result.message = ""

        from orb.interface.response_formatting_service import ResponseFormattingService

        mock_orchestrator = AsyncMock()
        mock_orchestrator.execute.return_value = mock_result

        formatter = ResponseFormattingService(MagicMock())
        container = MagicMock()
        container.get.side_effect = lambda t: (
            formatter if t is ResponseFormattingService else mock_orchestrator
        )

        result = await handle_list_providers(_ns(_container=container))

        assert result.data["count"] == 1
        assert result.data["providers"][0]["name"] == "aws-default"
        assert result.data["providers"][0]["type"] == "aws"

    @pytest.mark.asyncio
    async def test_no_provider_config_returns_empty_list(self):
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_list_providers = handler_method(SystemCommandHandlers, "list_providers")

        mock_result = MagicMock()
        mock_result.providers = []
        mock_result.count = 0
        mock_result.selection_policy = ""
        mock_result.message = ""

        from orb.interface.response_formatting_service import ResponseFormattingService

        mock_orchestrator = AsyncMock()
        mock_orchestrator.execute.return_value = mock_result

        formatter = ResponseFormattingService(MagicMock())
        container = MagicMock()
        container.get.side_effect = lambda t: (
            formatter if t is ResponseFormattingService else mock_orchestrator
        )

        result = await handle_list_providers(_ns(_container=container))

        assert result.data["count"] == 0
        assert result.data["providers"] == []

    @pytest.mark.asyncio
    async def test_exception_raises(self):
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_list_providers = handler_method(SystemCommandHandlers, "list_providers")

        container = MagicMock()
        container.get.side_effect = RuntimeError("container exploded")

        with pytest.raises(Exception, match="container exploded"):
            await handle_list_providers(_ns(_container=container))


# ---------------------------------------------------------------------------
# handle_system_health — delegates to handle_health_check via executor
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHandleSystemHealth:
    @pytest.mark.asyncio
    async def test_returns_success_when_health_check_returns_0(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.interface.system_command_handlers import SystemCommandHandlers
        from tests.utilities.cli_handlers import make_handler

        health = MagicMock()
        health.handle_health_check.return_value = {
            "success": True,
            "status": "healthy",
            "checks": [],
        }
        args = _ns()

        result = await make_handler(SystemCommandHandlers, health_handler=health).system_health(
            args
        )

        health.handle_health_check.assert_called_once_with(args)
        assert isinstance(result, InterfaceResponse)
        assert result.data["success"] is True
        assert result.exit_code == 0

    @pytest.mark.asyncio
    async def test_returns_error_when_health_check_returns_nonzero(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.interface.system_command_handlers import SystemCommandHandlers
        from tests.utilities.cli_handlers import make_handler

        health = MagicMock()
        health.handle_health_check.return_value = {
            "success": False,
            "status": "unhealthy",
            "checks": [],
        }

        result = await make_handler(SystemCommandHandlers, health_handler=health).system_health(
            _ns()
        )

        assert isinstance(result, InterfaceResponse)
        assert result.data["success"] is False
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# handle_system_metrics — reads prometheus_client REGISTRY via generate_latest
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHandleSystemMetrics:
    @pytest.mark.asyncio
    async def test_returns_metrics_from_registry(self):
        """Returns a dict of metric_name→value scraped from REGISTRY."""
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_system_metrics = handler_method(SystemCommandHandlers, "system_metrics")

        # Feed a minimal Prometheus text response from REGISTRY.
        fake_text = (
            "# HELP requests_total Total requests\n"
            "# TYPE requests_total counter\n"
            "requests_total 5.0\n"
        ).encode("utf-8")

        with patch("prometheus_client.generate_latest", return_value=fake_text):
            result = await handle_system_metrics(_ns())

        assert result.data["metrics"].get("requests_total") == 5.0

    @pytest.mark.asyncio
    async def test_returns_empty_metrics_when_prometheus_client_absent(self):
        """When prometheus_client raises ImportError, returns empty metrics dict."""
        import sys

        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_system_metrics = handler_method(SystemCommandHandlers, "system_metrics")

        # Remove prometheus_client from sys.modules so the inline import fails.
        saved = {k: v for k, v in sys.modules.items() if k.startswith("prometheus_client")}
        for k in list(saved):
            sys.modules.pop(k, None)

        import builtins

        original_import = builtins.__import__

        def _block_prometheus(name, *args, **kwargs):
            if name.startswith("prometheus_client"):
                raise ImportError("prometheus_client not installed")
            return original_import(name, *args, **kwargs)

        try:
            with patch("builtins.__import__", side_effect=_block_prometheus):
                result = await handle_system_metrics(_ns())
        finally:
            sys.modules.update(saved)

        assert result.data["metrics"] == {}
        assert result.exit_code == 0

    @pytest.mark.asyncio
    async def test_returns_error_dict_when_generate_latest_raises(self):
        """On unexpected error, returns empty metrics and sets error key."""
        from orb.interface.system_command_handlers import SystemCommandHandlers

        handle_system_metrics = handler_method(SystemCommandHandlers, "system_metrics")

        with patch(
            "prometheus_client.generate_latest", side_effect=RuntimeError("registry broken")
        ):
            result = await handle_system_metrics(_ns())

        assert result.data["metrics"] == {}
        assert "error" in result.data


# ---------------------------------------------------------------------------
# handle_select_provider_strategy — reads args.provider_name, no bus
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHandleSelectProviderStrategy:
    @pytest.mark.asyncio
    async def test_delegates_to_set_default(self):
        """select_provider_strategy delegates to the provider handler's set_default."""
        from orb.interface.system_command_handlers import SystemCommandHandlers
        from tests.utilities.cli_handlers import make_handler

        provider_handler = MagicMock()
        provider_handler.set_default = AsyncMock(
            return_value={"message": "Default provider set", "provider": "aws"}
        )
        handler = make_handler(SystemCommandHandlers, provider_config_handler=provider_handler)

        result = await handler.select_provider_strategy(_ns(provider_name="aws"))

        provider_handler.set_default.assert_awaited_once()
        assert result["provider"] == "aws"

    @pytest.mark.asyncio
    async def test_propagates_error_from_set_default(self):
        from orb.interface.system_command_handlers import SystemCommandHandlers
        from tests.utilities.cli_handlers import make_handler

        provider_handler = MagicMock()
        provider_handler.set_default = AsyncMock(
            return_value={"error": True, "message": "Provider 'bad' not found", "exit_code": 1}
        )
        handler = make_handler(SystemCommandHandlers, provider_config_handler=provider_handler)

        result = await handler.select_provider_strategy(_ns(provider_name="bad"))

        assert result["error"] is True


@pytest.mark.unit
class TestReloadWithUnresolvableRegistry:
    @pytest.mark.asyncio
    async def test_reports_a_failed_reload_instead_of_raising(self):
        from orb.application.dto.interface_response import InterfaceResponse
        from orb.interface.response_formatting_service import ResponseFormattingService
        from orb.interface.system_command_handlers import SystemCommandHandlers
        from tests.utilities.cli_handlers import make_handler

        def broken():
            raise RuntimeError("registry unavailable")

        formatter = MagicMock(spec=ResponseFormattingService)
        formatter.format_error.return_value = InterfaceResponse(data={"error": "x"}, exit_code=1)
        handler = make_handler(SystemCommandHandlers, registry_provider=broken, formatter=formatter)

        result = await handler.reload_provider_config(_ns())

        assert result.exit_code == 1
        assert "Reload failed" in formatter.format_error.call_args[0][0]
