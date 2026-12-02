"""AWS Health Check Service - Handles provider health monitoring and credentials."""

from typing import TYPE_CHECKING, Optional

from orb.domain.base.ports import LoggingPort
from orb.providers.base.health import run_health_check
from orb.providers.base.strategy import ProviderHealthStatus

if TYPE_CHECKING:
    from orb.providers.aws.configuration.config import AWSProviderConfig
    from orb.providers.aws.infrastructure.aws_client import AWSClient


class AWSHealthCheckService:
    """Service for AWS provider health monitoring and credential management."""

    def __init__(self, aws_client: "AWSClient", config: "AWSProviderConfig", logger: LoggingPort):
        self._aws_client = aws_client
        self._config = config
        self._logger = logger

    def check_health(self) -> ProviderHealthStatus:
        """Check AWS provider health status."""
        if not self._aws_client:
            return ProviderHealthStatus.unhealthy(
                "AWS client initialization failed", {"error": "client_initialization_failed"}
            )

        def probe() -> str:
            """Ask STS who the caller is."""
            from orb.providers.aws.infrastructure.dry_run_adapter import aws_dry_run_context

            with aws_dry_run_context():
                response = self._aws_client.sts_client.get_caller_identity()
                return response.get("Account", "unknown")

        return run_health_check(
            probe,
            dry_run_message=f"AWS provider healthy (DRY-RUN) - Region: {self._config.region}",
            healthy_message=lambda account_id, _elapsed: (
                f"AWS provider healthy - Account: {account_id}, Region: {self._config.region}"
            ),
            failure_message="AWS connectivity check failed",
            failure_details={"region": self._config.region},
        )

    def get_available_credential_sources(self) -> list[dict]:
        """Get available AWS credential sources."""
        from orb.providers.aws.profile_discovery import get_available_profiles

        return get_available_profiles()

    def test_credentials(self, credential_source: Optional[str] = None, **kwargs) -> dict:
        """Test AWS credentials."""
        from orb.providers.aws.session_factory import AWSSessionFactory

        region = kwargs.get("region")
        return AWSSessionFactory.discover_credentials(credential_source, region)

    def get_credential_requirements(self) -> dict:
        """AWS profiles are region-independent; region is collected separately."""
        return {}

    def get_operational_requirements(self) -> dict:
        """AWS requires a region to operate."""
        return {"region": {"required": True, "description": "AWS region"}}
