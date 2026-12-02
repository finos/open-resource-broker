"""Azure provider health checks."""

from __future__ import annotations

from orb.domain.base.ports import LoggingPort
from orb.providers.azure.configuration.config import AzureProviderConfig
from orb.providers.azure.infrastructure.credential_factory import (
    AsyncDefaultAzureAccessTokenProvider,
    DefaultAzureAccessTokenProvider,
)
from orb.providers.base.health import run_health_check, run_health_check_async
from orb.providers.base.strategy import ProviderHealthStatus


class AzureHealthCheckService:
    """Own the Azure provider health-check interaction."""

    _MANAGEMENT_SCOPE = "https://management.azure.com/.default"

    def __init__(self, config: AzureProviderConfig, logger: LoggingPort) -> None:
        self._config = config
        self._logger = logger

    def check_health(self) -> ProviderHealthStatus:
        """Perform a synchronous health check with short-lived Azure credentials."""

        def probe() -> None:
            """Fetch a management token."""
            DefaultAzureAccessTokenProvider(
                client_id=self._config.client_id,
                logger=self._logger,
            ).get_access_token(self._MANAGEMENT_SCOPE)

        return run_health_check(probe, **self._report_arguments())

    async def check_health_async(self) -> ProviderHealthStatus:
        """Perform an async health check with short-lived async Azure credentials."""

        async def probe() -> None:
            await AsyncDefaultAzureAccessTokenProvider(
                client_id=self._config.client_id,
                logger=self._logger,
            ).get_access_token(self._MANAGEMENT_SCOPE)

        return await run_health_check_async(probe, **self._report_arguments())

    def _report_arguments(self) -> dict:
        return {
            "dry_run_message": f"Azure provider healthy (DRY-RUN) - Region: {self._config.region}",
            "healthy_message": lambda _result, elapsed: (
                f"Azure provider healthy - Token fetched successfully in {elapsed}, "
                f"Region: {self._config.region}"
            ),
            "logger": self._logger,
            "log_label": "Azure health check",
        }
