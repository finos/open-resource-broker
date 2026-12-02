"""K8s Health Check Service — provider health monitoring.

Extracted from :class:`K8sProviderStrategy` to mirror the AWS
``AWSHealthCheckService`` pattern.  Owns the ``check_health`` logic
(``CoreV1Api.get_api_resources`` probe + enrichment) and the
``register_health_checks`` wiring so the strategy stays focused on
lifecycle management.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.providers.base.health import run_health_check
from orb.providers.base.strategy import ProviderHealthStatus
from orb.providers.k8s.configuration.config import K8sProviderConfig

if TYPE_CHECKING:
    from orb.monitoring.health import HealthCheck
    from orb.providers.k8s.infrastructure.k8s_client import K8sClient

# Client-side bound on the API-server probe so a hung server cannot hold the
# probe's worker thread indefinitely.
_PROBE_TIMEOUT_SECONDS = 5


@dataclass(frozen=True)
class _ProbeResult:
    """What one successful API-server probe learned about the cluster."""

    resource_count: int
    cluster_endpoint: Optional[str]
    server_version: Optional[str]
    namespace: Optional[str]

    def message_parts(self) -> list[str]:
        """Return the summary fragments for the health message."""
        parts = [f"Kubernetes API server reachable; {self.resource_count} core/v1 resources"]
        for label, value in (
            ("endpoint", self.cluster_endpoint),
            ("version", self.server_version),
            ("namespace", self.namespace),
        ):
            if value:
                parts.append(f"{label}={value}")
        return parts

    def details(self, response_time_ms: float) -> dict[str, Any]:
        """Return the health details, omitting values the probe could not read."""
        details: dict[str, Any] = {"response_time_ms": response_time_ms}
        for key, value in (
            ("cluster_endpoint", self.cluster_endpoint),
            ("server_version", self.server_version),
            ("namespace", self.namespace),
        ):
            if value:
                details[key] = value
        return details


class K8sHealthCheckService:
    """Service for Kubernetes provider health monitoring.

    Args:
        config:  Validated :class:`K8sProviderConfig`.
        logger:  Injected :class:`LoggingPort` — no stdlib logging here.
        min_version_gate: When ``True``, the health check enforces the
            minimum API-server version declared in the config.  Defaults
            to ``False`` because the live version API call may not be
            available in all cluster flavours.
    """

    def __init__(
        self,
        config: K8sProviderConfig,
        logger: LoggingPort,
    ) -> None:
        self._config = config
        self._logger = logger

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    def check_health(self, kubernetes_client: K8sClient) -> ProviderHealthStatus:
        """Probe the Kubernetes API server via ``CoreV1Api.get_api_resources``.

        On success the status message and ``error_details`` dict are
        enriched with the cluster endpoint, server version, and current
        namespace so operators running against multiple clusters can
        identify which cluster the probe hit.  Each enrichment field is
        fetched defensively — a failure to retrieve the server version or
        endpoint never causes the overall health check to fail.  An
        unreachable cluster reports the exception type only, never its text.
        """
        return run_health_check(
            lambda: self._probe(kubernetes_client),
            dry_run_message="Kubernetes health check skipped in dry-run mode",
            healthy_message=lambda probe, _elapsed: "; ".join(probe.message_parts()),
            healthy_details=lambda probe, elapsed: probe.details(elapsed),
            failure_message="Kubernetes API server unreachable",
            redact_error=True,
            logger=self._logger,
            log_label="Kubernetes health check",
        )

    def _probe(self, kubernetes_client: K8sClient) -> _ProbeResult:
        resources = kubernetes_client.core_v1.get_api_resources(
            _request_timeout=_PROBE_TIMEOUT_SECONDS
        )
        # getattr: V1APIResourceList.resources is None when the group version lists none
        resource_count = len(getattr(resources, "resources", []) or [])

        cluster_endpoint: Optional[str] = None
        try:
            # getattr: ApiClient.configuration.host is unset for a client built without a host
            cluster_endpoint = getattr(
                kubernetes_client.api_client.configuration,  # type: ignore[union-attr]  # configuration is not declared on ApiClient; it exists on the runtime object
                "host",
                None,
            )
        except Exception as exc:
            self._logger.debug("Could not read cluster endpoint from api_client: %s", exc)

        server_version: Optional[str] = None
        try:
            from kubernetes.client import VersionApi

            version_info = VersionApi(api_client=kubernetes_client.api_client).get_code(
                _request_timeout=_PROBE_TIMEOUT_SECONDS
            )
            # getattr: V1VersionInfo.git_version is None when the server does not report it
            server_version = getattr(version_info, "git_version", None)
        except Exception as exc:
            self._logger.debug("Could not read server version from VersionApi: %s", exc)

        current_namespace: Optional[str] = self._config.namespace
        if current_namespace is None and self._config.in_cluster:
            try:
                from orb.providers.k8s.configuration.config import (
                    _read_in_cluster_namespace,
                )

                current_namespace = _read_in_cluster_namespace()
            except Exception as exc:
                self._logger.debug("Could not read in-cluster namespace: %s", exc)

        return _ProbeResult(resource_count, cluster_endpoint, server_version, current_namespace)

    # ------------------------------------------------------------------
    # Health-check registration
    # ------------------------------------------------------------------

    def register_health_checks(
        self,
        health_check: HealthCheck,
        kubernetes_client: K8sClient,
        *,
        kind: str = "provider",
        check_name: str = "kubernetes_api",
    ) -> None:
        """Register Kubernetes-specific health checks.

        ``kind`` is the readiness classification for the connectivity check;
        the caller (the strategy) decides it via
        ``providers.health_scoping.connectivity_check_kind`` after applying the
        default-instance scoping gate.
        """
        from orb.providers.k8s.health import register_k8s_health_checks

        register_k8s_health_checks(
            health_check, kubernetes_client, kind=kind, check_name=check_name
        )


__all__ = ["K8sHealthCheckService"]
