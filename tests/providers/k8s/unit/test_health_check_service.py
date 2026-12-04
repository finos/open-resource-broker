"""Kubernetes health check: shared helper flow, details and messages."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from orb.domain.base.operations import OperationType
from orb.infrastructure.mocking.dry_run_context import dry_run_context
from orb.providers.base.strategy import ProviderOperation
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.services.health_check_service import K8sHealthCheckService
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy

_VERSION_API = "kubernetes.client.VersionApi"


def _service(logger: MagicMock | None = None) -> K8sHealthCheckService:
    config = K8sProviderConfig(namespace="team-a")  # type: ignore[call-arg]
    return K8sHealthCheckService(config=config, logger=logger or MagicMock())


def _client(resources: int = 3, host: str = "https://k8s.local") -> MagicMock:
    client = MagicMock()
    client.core_v1.get_api_resources.return_value = MagicMock(resources=list(range(resources)))
    client.api_client.configuration.host = host
    return client


def _version(git_version: str = "v1.30.1") -> MagicMock:
    return MagicMock(
        return_value=MagicMock(get_code=MagicMock(return_value=MagicMock(git_version=git_version)))
    )


def test_healthy_status_reports_cluster_details() -> None:
    with patch(_VERSION_API, _version()):
        status = _service().check_health(_client())

    assert status.is_healthy
    assert status.status_message == (
        "Kubernetes API server reachable; 3 core/v1 resources; "
        "endpoint=https://k8s.local; version=v1.30.1; namespace=team-a"
    )
    assert status.error_details is not None
    assert {k: v for k, v in status.error_details.items() if k != "response_time_ms"} == {
        "cluster_endpoint": "https://k8s.local",
        "server_version": "v1.30.1",
        "namespace": "team-a",
    }
    assert status.error_details["response_time_ms"] == status.response_time_ms


def test_failed_enrichment_does_not_make_the_cluster_unhealthy() -> None:
    client = _client()
    client.api_client.configuration = None  # reading the endpoint raises
    with patch(_VERSION_API, MagicMock(side_effect=RuntimeError("no version api"))):
        status = _service().check_health(client)

    assert status.is_healthy
    assert status.status_message == (
        "Kubernetes API server reachable; 3 core/v1 resources; namespace=team-a"
    )
    assert status.error_details is not None
    assert set(status.error_details) == {"namespace", "response_time_ms"}


def test_unreachable_cluster_hides_the_exception_text() -> None:
    logger = MagicMock()
    client = MagicMock()
    client.core_v1.get_api_resources.side_effect = ConnectionError("refused token=abc")

    status = _service(logger).check_health(client)

    assert not status.is_healthy
    assert status.status_message == "Kubernetes API server unreachable"
    assert status.error_details is not None
    assert set(status.error_details) == {"error_type", "response_time_ms"}
    assert status.error_details["error_type"] == "ConnectionError"
    logger.warning.assert_called_once()
    assert logger.warning.call_args.args[0] % logger.warning.call_args.args[1:] == (
        "Kubernetes health check failed: refused token=abc"
    )
    assert logger.warning.call_args.kwargs == {"exc_info": True}


def test_dry_run_reports_healthy_without_contacting_the_cluster() -> None:
    client = _client()

    with dry_run_context(True):
        status = _service().check_health(client)

    assert status.is_healthy
    client.core_v1.get_api_resources.assert_not_called()


@pytest.mark.asyncio
async def test_global_dry_run_reaches_the_strategy_health_operation() -> None:
    """``orb --dry-run`` sets the flag the strategy's health operation then sees."""
    client = _client()
    strategy = K8sProviderStrategy(
        config=K8sProviderConfig(namespace="team-a"),  # type: ignore[call-arg]
        logger=MagicMock(),
        kubernetes_client=client,
    )
    strategy._initialized = True

    with dry_run_context(True):
        result = await strategy.execute_operation(
            ProviderOperation(operation_type=OperationType.HEALTH_CHECK, parameters={})
        )

    assert result.success
    assert result.data["is_healthy"] is True
    client.core_v1.get_api_resources.assert_not_called()
