"""GCP provider health checks and operational metadata."""

from __future__ import annotations

from typing import Optional

from orb.domain.base.ports import LoggingPort
from orb.infrastructure.mocking.dry_run_context import is_dry_run_active
from orb.providers.base.health import run_health_check
from orb.providers.base.strategy import ProviderHealthStatus
from orb.providers.gcp.configuration.config import GCPProviderConfig


class GCPHealthCheckService:
    """Own GCP provider health checks and credential helpers."""

    def __init__(self, config: GCPProviderConfig, logger: LoggingPort) -> None:
        self._config = config
        self._logger = logger

    def check_health(self) -> ProviderHealthStatus:
        """Verify GCP credentials by refreshing the ADC token."""
        return run_health_check(
            self.authenticate,
            dry_run_message=f"GCP provider healthy (DRY-RUN) - Project: {self._config.project_id}",
            healthy_message=lambda project, _elapsed: (
                f"GCP provider healthy - Project: {project or self._config.project_id}"
            ),
            failure_message="GCP credential check failed",
            failure_details={
                "project_id": self._config.project_id,
                "hint": (
                    "Set GOOGLE_APPLICATION_CREDENTIALS or run under workload identity / gcloud ADC "
                    "(https://cloud.google.com/docs/authentication/application-default-credentials)"
                ),
            },
            logger=self._logger,
            log_label="GCP health check",
        )

    @staticmethod
    def authenticate() -> str | None:
        """Refresh Application Default Credentials and return their project."""
        import google.auth
        import google.auth.transport.requests

        credentials, project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        credentials.refresh(google.auth.transport.requests.Request())
        return project

    @classmethod
    def get_available_credential_sources(cls) -> list[dict]:
        """Return supported credential sources."""
        return [
            {
                "name": "adc",
                "description": "Application Default Credentials / workload identity",
                "config_delta": {},
            }
        ]

    @classmethod
    def test_credentials(cls, credential_source: Optional[str] = None, **kwargs) -> dict:
        """Test ADC availability without fetching real SDK clients."""
        del credential_source, kwargs
        if is_dry_run_active():
            return {"success": True}
        try:
            import google.auth.transport.requests

            from orb.providers.gcp.services.init_discovery import cached_default_credentials

            # Credentials are shared with the discovery steps that follow; the
            # runtime health check keeps resolving them afresh via authenticate().
            credentials, project = cached_default_credentials()
            credentials.refresh(google.auth.transport.requests.Request())
            return {"success": True, "project_id": project}
        except ImportError:
            return {"success": False, "error": "Install orb-py[gcp] to use GCP init."}
        except Exception as exc:
            # Drop the cached credentials so a retry in the same run re-resolves them.
            from orb.providers.gcp.services.init_discovery import clear_default_credentials

            clear_default_credentials()
            return {"success": False, "error": f"GCP credential check failed: {exc!s}"}

    @classmethod
    def get_credential_requirements(cls) -> dict:
        """Describe GCP auth requirements."""
        return {}

    @classmethod
    def get_operational_requirements(cls) -> dict:
        """Describe non-secret operational requirements."""
        return {
            "project_id": {"required": True, "description": "GCP project ID"},
            "region": {"required": True, "description": "Default GCP region"},
        }
