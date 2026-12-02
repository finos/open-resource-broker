"""Kubernetes health checks — registered with the application HealthCheck instance.

Mirrors ``orb.providers.aws.health.register_aws_health_checks`` for the
modern kubernetes provider.  The ``kubernetes_api`` check calls
``CoreV1Api.get_api_resources`` which is the cheapest authenticated probe
of the API server.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from orb.domain.base.ports.health_check_port import HealthCheckPort
from orb.monitoring.health import HealthStatus, failure_details

if TYPE_CHECKING:
    from orb.providers.k8s.infrastructure.k8s_client import K8sClient

_PROBE_TIMEOUT_SECONDS = 5


def register_k8s_health_checks(
    health_check: HealthCheckPort,
    kubernetes_client: K8sClient,
    *,
    kind: str = "provider",
    check_name: str = "kubernetes_api",
) -> None:
    """Register Kubernetes-specific health checks with the given HealthCheck instance.

    The ``kubernetes_api`` check validates connectivity to the API server
    using a cheap, read-only ``get_api_resources`` call.

    Args:
        health_check: The application HealthCheckPort to register checks on.
        kubernetes_client: Authenticated K8sClient used by the checks.
        kind: Readiness classification for the connectivity check
            (``"core"`` when Kubernetes is the sole enabled provider so a
            broken provider gates ``/readyz``; ``"provider"`` otherwise). See
            ``providers.health_scoping.connectivity_check_kind``.
        check_name: Name the check is registered under.  A provider type built
            on the Kubernetes provider passes its own so two types do not
            collide.
    """

    def _check_kubernetes_api_health() -> HealthStatus:
        try:
            resources = kubernetes_client.core_v1.get_api_resources(
                _request_timeout=_PROBE_TIMEOUT_SECONDS
            )
            # getattr: V1APIResourceList.resources is None when the group version lists none
            resource_count = len(getattr(resources, "resources", []) or [])
            return HealthStatus(
                name=check_name,
                status="healthy",
                details={
                    # getattr: V1APIResourceList.group_version is None when the server omits it
                    "group_version": getattr(resources, "group_version", "v1"),
                    "resource_count": resource_count,
                    "api_status": "available",
                },
                dependencies=[check_name],
            )
        except Exception as exc:
            # An unreachable API server is a degraded signal for this provider,
            # not a hard failure of the process. /health maps degraded -> 200,
            # so a single unreachable cluster no longer forces the endpoint to
            # 503.
            return HealthStatus(
                name=check_name,
                status="degraded",
                details=failure_details(check_name, exc),
                dependencies=[check_name],
            )

    health_check.register_check(check_name, _check_kubernetes_api_health, kind=kind)
