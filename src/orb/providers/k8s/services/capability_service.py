"""K8s Capability Service — provider capabilities and CLI/credential helpers.

Extracted from :class:`K8sProviderStrategy` to mirror the AWS
``AWSCapabilityService`` pattern.  Houses every classmethod and property
that describes *what the provider supports* rather than *doing* work:

* ``get_capabilities``   — the ``ProviderCapabilities`` value object
* ``get_ui_column_schema``
* Credential and operational requirement declarations
* CLI config-key routing helpers
* Provider-name generation / parsing
* ``get_available_regions`` / ``get_default_region``

The strategy delegates all of these via ``self._capability_service`` so the
``K8sProviderStrategy`` class stays focused on lifecycle wiring.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Optional

from orb.domain.base.ports import LoggingPort
from orb.providers.base.strategy import ProviderCapabilities, ProviderOperationType
from orb.providers.k8s.value_objects import K8S_PROVIDER_APIS, KubernetesProviderApi

if TYPE_CHECKING:  # pragma: no cover
    from orb.providers.k8s.configuration.config import K8sProviderConfig

# Sentinel value used when the user selects the in-cluster ServiceAccount
# credential source.
_IN_CLUSTER_SENTINEL = "in_cluster"


def _normalise_sentinel(value: str) -> str:
    """Normalise ``"in-cluster"`` → ``"in_cluster"`` for sentinel comparison."""
    return value.replace("-", "_").lower()


class K8sCapabilityService:
    """Service for k8s provider capabilities, naming, and CLI/credential helpers."""

    def __init__(
        self,
        logger: LoggingPort,
        config: Optional[K8sProviderConfig] = None,
        *,
        provider_type: str = "k8s",
        orphan_gc_available: bool = True,
        supported_apis: Iterable[str] = K8S_PROVIDER_APIS,
    ) -> None:
        self._logger = logger
        self._config = config
        self._provider_type = provider_type
        # False when the provider type does not run the orphan GC at all.
        self._orphan_gc_available = orphan_gc_available
        # The provider APIs reported in the capability surface.
        self._supported_apis: tuple[str, ...] = tuple(supported_apis)

    # ------------------------------------------------------------------
    # Capabilities
    # ------------------------------------------------------------------

    def _deletes_unrecorded_objects(self) -> bool:
        """Whether the orphan GC runs with deletion enabled (the same gate it starts on).

        Independent of which kinds the GC sweeps: a type that sweeps only custom
        resources deletes live objects too once their request history is gone.
        """
        config = self._config
        return bool(
            self._orphan_gc_available
            and config is not None
            and config.orphan_gc_enabled
            and config.auto_cleanup_orphans
            and config.orb_instance_id
        )

    def get_capabilities(self) -> ProviderCapabilities:
        """Return the provider's declared operation and API surface.

        The surface comes from :meth:`_build_capabilities`; the
        ``deletes_pods_without_request_record`` feature is added here, after the
        hook, so a type that overrides the hook cannot leave it out.  ``orb
        cleanup`` reads it to warn before pruning request history.
        """
        capabilities = self._build_capabilities()
        features = {
            **capabilities.features,
            "deletes_pods_without_request_record": self._deletes_unrecorded_objects(),
        }
        return capabilities.model_copy(update={"features": features})

    def _build_capabilities(self) -> ProviderCapabilities:
        """Build the declared operation and API surface (override per provider type)."""
        return ProviderCapabilities(
            provider_type=self._provider_type,
            supported_operations=[
                ProviderOperationType.CREATE_INSTANCES,
                ProviderOperationType.TERMINATE_INSTANCES,
                ProviderOperationType.CANCEL_PROVISIONING,
                ProviderOperationType.GET_INSTANCE_STATUS,
                ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
                ProviderOperationType.VALIDATE_TEMPLATE,
                ProviderOperationType.HEALTH_CHECK,
                # START / STOP are supported for Deployment and StatefulSet
                # workloads via spec.replicas scaling.  Pod and Job return
                # UNSUPPORTED_OPERATION_FOR_KIND at runtime — they are listed
                # here because the operation type IS handled (not blindly
                # rejected) and the caller needs to know it is wired.
                ProviderOperationType.START_INSTANCES,
                ProviderOperationType.STOP_INSTANCES,
                # Writes machine tags onto pods as labels (``orb:node-name`` ->
                # ``<label_prefix>/node-name``); see instance_tagging_service.
                # The service patches pods through the Pod handler, so a
                # provider type without one does not offer it.
                *(
                    [ProviderOperationType.TAG_INSTANCES]
                    if KubernetesProviderApi.POD.value in self._supported_apis
                    else []
                ),
            ],
            supported_apis=list(self._supported_apis),
            features={
                "selective_termination": False,
                "selective_termination_by_api": {
                    "Pod": True,
                    "Deployment": True,
                    "StatefulSet": True,
                    "Job": False,
                },
                # START / STOP via spec.replicas scale are supported only for
                # controller-backed workloads.  The top-level flag is the
                # lowest-common-denominator (False, because Pod and Job cannot
                # be scaled) — mirroring selective_termination above.  Callers
                # that need the accurate per-workload answer must consult
                # start_stop_supported_by_api; Pod/Job return
                # UNSUPPORTED_OPERATION_FOR_KIND at runtime.
                "start_stop_supported": False,
                "start_stop_supported_by_api": {
                    "Pod": False,
                    "Deployment": True,
                    "StatefulSet": True,
                    "Job": False,
                },
                "watch_supported": True,
                "namespaces_supported": True,
            },
        )

    # ------------------------------------------------------------------
    # Provider naming
    # ------------------------------------------------------------------

    @staticmethod
    def generate_provider_name(config: dict[str, Any], prefix: str = "k8s") -> str:
        """Generate a Kubernetes provider instance name.

        Pattern: ``{prefix}_{sanitized_context}``.
        """
        raw_context: str | None = config.get("context") or None

        if raw_context:
            sanitized = re.sub(r"[^a-zA-Z0-9\-_]", "-", raw_context)
            if sanitized == "in-cluster":
                sanitized = f"ctx_{sanitized}"
            return f"{prefix}_{sanitized}"

        return f"{prefix}_in-cluster"

    @staticmethod
    def parse_provider_name(provider_name: str, prefix: str = "k8s") -> dict[str, str]:
        """Inverse of :meth:`generate_provider_name`."""
        if not provider_name.startswith(f"{prefix}_"):
            return {}
        suffix = provider_name[len(prefix) + 1 :]
        return {"context_or_namespace": suffix}

    @staticmethod
    def get_provider_name_pattern(prefix: str = "k8s") -> str:
        """Return the naming pattern string."""
        return f"{prefix}_{{sanitized_context}}"

    @staticmethod
    def get_supported_apis() -> list[str]:
        """Return the Kubernetes provider's own provider APIs.

        A provider type built on the Kubernetes provider reports its APIs
        through :meth:`K8sProviderStrategy.get_supported_apis` instead.
        """
        return list(K8S_PROVIDER_APIS)

    # ------------------------------------------------------------------
    # Region helpers (Kubernetes has no regions)
    # ------------------------------------------------------------------

    @staticmethod
    def get_available_regions() -> list[tuple[str, str]]:
        """Kubernetes has contexts, not regions — return an empty list."""
        return []

    @staticmethod
    def get_default_region() -> str:
        """Kubernetes has no region concept; return an empty string."""
        return ""

    # ------------------------------------------------------------------
    # CLI helpers
    # ------------------------------------------------------------------

    @staticmethod
    def get_cli_extra_config_keys() -> set[str]:
        """Return k8s keys that belong in provider config, not template_defaults."""
        return {"context", "in_cluster", "namespace"}

    @staticmethod
    def get_cli_infrastructure_defaults(args: Any) -> dict[str, Any]:
        """Extract k8s infrastructure defaults from parsed CLI args."""
        return {}

    @staticmethod
    def get_cli_provider_config(args: Any) -> dict[str, Any]:
        """Extract Kubernetes provider config keys from parsed CLI args."""
        result: dict[str, Any] = {}
        # getattr: the flag is set only when the k8s CLI options are registered
        context = getattr(args, "kubernetes_context", None)
        if context is not None:
            result["context"] = context
        # getattr: the flag is set only when the k8s CLI options are registered
        kubeconfig = getattr(args, "kubernetes_kubeconfig", None)
        if kubeconfig is not None:
            result["kubeconfig_path"] = kubeconfig
        # getattr: the flag is set only when the k8s CLI options are registered
        namespace = getattr(args, "kubernetes_namespace", None)
        if namespace is not None:
            result["namespace"] = namespace
        return result

    @staticmethod
    def get_operational_param_choices(param: str) -> list[tuple[str, str]]:
        """Return picker choices for an operational parameter, if any."""
        return []

    @staticmethod
    def get_operational_param_default(param: str) -> str:
        """Return the default value for an operational parameter."""
        if param == "namespace":
            return "default"
        return ""

    # ------------------------------------------------------------------
    # Credentials
    # ------------------------------------------------------------------

    def get_available_credential_sources(self) -> list[dict]:
        """Return Kubernetes credential sources visible to ORB."""
        sources: list[dict] = []

        try:
            from orb.providers.k8s.auth.in_cluster import is_in_cluster

            if is_in_cluster():
                sources.append(
                    {
                        "name": _IN_CLUSTER_SENTINEL,
                        "description": "in-cluster ServiceAccount",
                        "config_delta": {"in_cluster": True},
                    }
                )
        except Exception as exc:
            self._logger.debug("in_cluster detection failed: %s", exc)

        try:
            from orb.providers.k8s.auth.kubeconfig import list_shared_kube_config_contexts

            contexts, current = list_shared_kube_config_contexts()
            current_name = current.get("name") if current else None
            for ctx in contexts or []:
                name = ctx.get("name", "")
                if not name:
                    continue
                marker = " (current)" if name == current_name else ""
                cluster = ctx.get("context", {}).get("cluster", "?")
                if name == cluster:
                    label = f"{name}{marker}"
                else:
                    label = f"{name} → {cluster}{marker}"
                sources.append(
                    {
                        "name": name,
                        "description": label,
                        "config_delta": {"context": name},
                    }
                )
        except Exception as exc:
            self._logger.debug("kubeconfig context enumeration failed: %s", exc)

        if not sources:
            sources.append(
                {
                    "name": "default",
                    "description": (
                        "Default credentials resolved by the kubernetes-client SDK "
                        "(in-cluster token or KUBECONFIG / ~/.kube/config)"
                    ),
                    "config_delta": {"context": "default"},
                }
            )

        return sources

    @staticmethod
    def test_credentials(credential_source: Optional[str] = None, **kwargs: Any) -> dict:
        """Verify the selected credentials can reach the apiserver."""
        try:
            import kubernetes.client as _k8s_client
            from kubernetes.client.exceptions import ApiException
        except ImportError:
            return {
                "success": False,
                "error": (
                    "The kubernetes SDK is not installed.  Install with: pip install 'orb-py[k8s]'"
                ),
            }

        from orb.providers.k8s.auth.kubeconfig import (
            discard_shared_api_client,
            get_shared_api_client,
        )

        source: dict[str, Any] = {}
        try:
            # The client is cached per credential source, so the discovery steps
            # that follow reuse this kubeconfig load instead of repeating it.
            if (
                credential_source is not None
                and _normalise_sentinel(credential_source) == _IN_CLUSTER_SENTINEL
            ):
                source = {"in_cluster": True}
                api_client = get_shared_api_client(**source)
                context_label = "in-cluster"
            elif credential_source and credential_source not in ("default", ""):
                source = {"context": credential_source}
                api_client = get_shared_api_client(**source)
                context_label = credential_source
            else:
                source = {"auto_detect": True}
                api_client = get_shared_api_client(**source)
                context_label = "auto-detected"

            api = _k8s_client.CoreV1Api(api_client=api_client)
            resources = api.get_api_resources(_request_timeout=5)
            endpoint = api_client.configuration.host

            return {
                "success": True,
                "context": context_label,
                "endpoint": endpoint,
                "api_groups": len(resources.resources) if resources else 0,
            }
        except ApiException as exc:
            # Drop the cached client so a retry in the same run re-resolves credentials.
            discard_shared_api_client(**source)
            return {
                "success": False,
                "error": (f"Apiserver rejected the probe ({exc.status}): {exc.reason}"),
            }
        except Exception as exc:
            discard_shared_api_client(**source)
            return {"success": False, "error": str(exc)}

    @staticmethod
    def get_credential_requirements() -> dict:
        """Document the Kubernetes credential parameters operators may set."""
        return {
            "kubeconfig_path": {
                "required": False,
                "description": "Path to a kubeconfig file (defaults to KUBECONFIG / ~/.kube/config)",
            },
            "context": {
                "required": False,
                "description": "Kubeconfig context name (defaults to current-context)",
            },
            "namespace": {
                "required": False,
                "description": "Target namespace (defaults to in-cluster SA namespace or 'default')",
            },
        }

    @staticmethod
    def get_operational_requirements() -> dict:
        """Document operational parameters the init flow may prompt for."""
        return {
            "namespace": {
                "required": False,
                "description": (
                    "Target namespace for managed pods "
                    "(defaults to in-cluster SA namespace or 'default')"
                ),
            },
        }

    @staticmethod
    def get_ui_column_schema() -> list:
        """Return k8s-specific UI column descriptors for machines, requests, and templates."""
        from orb.application.dto.system import UIColumnDescriptor

        return [
            # ------------------------------------------------------------------
            # machines — pod/workload-level columns
            # ------------------------------------------------------------------
            UIColumnDescriptor(
                key="k8s_namespace",
                path="provider_data.namespace",
                label="Namespace",
                kind="badge",
                resource_type="machines",
                provider="k8s",
                sortable=True,
                default_visible=True,
            ),
            UIColumnDescriptor(
                key="k8s_node_name",
                path="provider_data.node_name",
                label="Node",
                kind="text",
                resource_type="machines",
                provider="k8s",
                sortable=True,
                default_visible=True,
            ),
            UIColumnDescriptor(
                key="k8s_phase",
                path="provider_data.phase",
                label="Phase",
                kind="badge",
                resource_type="machines",
                provider="k8s",
                badge_color_map={
                    "Running": "green",
                    "Pending": "orange",
                    "Succeeded": "teal",
                    "Failed": "red",
                    "Unknown": "gray",
                },
                sortable=True,
                default_visible=True,
            ),
            UIColumnDescriptor(
                key="k8s_restart_count",
                path="provider_data.restart_count",
                label="Restarts",
                kind="count",
                resource_type="machines",
                provider="k8s",
                sortable=True,
                default_visible=False,
            ),
            UIColumnDescriptor(
                key="k8s_capacity_type",
                path="provider_data.node_capacity_type",
                label="Capacity Type",
                kind="badge",
                resource_type="machines",
                provider="k8s",
                badge_color_map={"spot": "orange", "on-demand": "blue", "on_demand": "blue"},
                sortable=True,
                default_visible=False,
            ),
            UIColumnDescriptor(
                key="k8s_workload_kind",
                path="provider_api",
                label="Workload Kind",
                kind="badge",
                resource_type="machines",
                provider="k8s",
                badge_color_map={
                    "Pod": "blue",
                    "Deployment": "purple",
                    "StatefulSet": "teal",
                    "Job": "orange",
                },
                sortable=True,
                default_visible=False,
            ),
            # ------------------------------------------------------------------
            # requests — provider-level request columns
            # ------------------------------------------------------------------
            UIColumnDescriptor(
                key="k8s_request_namespace",
                path="provider_data.namespace",
                label="Namespace",
                kind="badge",
                resource_type="requests",
                provider="k8s",
                sortable=True,
                default_visible=True,
            ),
            UIColumnDescriptor(
                key="k8s_request_provider_api",
                path="provider_data.provider_api",
                label="Workload Kind",
                kind="badge",
                resource_type="requests",
                provider="k8s",
                badge_color_map={
                    "Pod": "blue",
                    "Deployment": "purple",
                    "StatefulSet": "teal",
                    "Job": "orange",
                },
                default_visible=True,
            ),
            # ------------------------------------------------------------------
            # templates — k8s template surface
            # ------------------------------------------------------------------
            UIColumnDescriptor(
                key="k8s_template_provider_api",
                path="provider_api",
                label="Workload Kind",
                kind="badge",
                resource_type="templates",
                provider="k8s",
                badge_color_map={
                    "Pod": "blue",
                    "Deployment": "purple",
                    "StatefulSet": "teal",
                    "Job": "orange",
                },
                default_visible=True,
                sortable=True,
            ),
            UIColumnDescriptor(
                key="k8s_template_namespace",
                path="namespace",
                label="Namespace",
                kind="text",
                resource_type="templates",
                provider="k8s",
                default_visible=True,
                sortable=True,
            ),
        ]


__all__ = ["K8sCapabilityService"]
