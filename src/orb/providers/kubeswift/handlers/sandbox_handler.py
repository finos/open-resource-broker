"""KubeSwiftSandboxHandler: one ``SwiftSandbox`` microVM per ORB machine.

Each machine is a KubeSwift ``SwiftSandbox`` (``sandbox.kubeswift.io/v1alpha1``):
an OCI image booted as a microVM, either cold or checked out of a pre-booted
``SwiftSandboxPool`` (the template's ``pool``).

* acquire creates one ``SwiftSandbox`` per machine, labelled with the
  provider's label prefix (``managed``, ``request-id``, ``machine-id``,
  ``orb-instance``);
* status lists them by request id and maps ``status.phase`` plus the ``GuestRunning``
  condition to ORB machine status; one still starting after
  ``pod_timeout_seconds`` is ``failed``;
* return reads the sandboxes themselves (their launcher pods carry no ORB
  labels), so a return completes only once each sandbox is gone;
* release deletes the named sandboxes (404 counts as deleted).

Every API call is timed and its failures are classified and counted through the
base handler's helpers, as in the Pod handler.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.providers.k8s.exceptions.k8s_exceptions import K8sConflictError, classify_api_exception
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase, PodReadResult
from orb.providers.k8s.infrastructure.k8s_client import K8sClient
from orb.providers.k8s.utilities.labels import instance_label_key
from orb.providers.k8s.utilities.pod_spec import make_pod_name
from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate
from orb.providers.kubeswift.handlers import (
    GROUP,
    POOL_PLURAL,
    PROVIDER_API,
    SANDBOX_KIND,
    SANDBOX_PLURAL,
    VERSION,
)
from orb.providers.kubeswift.handlers.sandbox_spec import KubeSwiftTemplateError, build_spec
from orb.providers.kubeswift.handlers.sandbox_status import (
    fulfilment_for,
    reportable_ip,
    sandbox_machine_status,
)
from orb.providers.kubeswift.validation.template_validator import as_kubeswift_template

# Same cap as the Pod handler's concurrent creates.
_MAX_CONCURRENT_CALLS = 50


def _items(response: Any) -> list[dict[str, Any]]:
    items = response.get("items") if isinstance(response, dict) else None
    return [item for item in items or [] if isinstance(item, dict)]


def _is_conflict(exc: BaseException) -> bool:
    """Whether *exc* is (or wraps) a 409 from the API server."""
    # getattr: the retry layer may wrap the API error as ``last_exception``.
    cause = getattr(exc, "last_exception", None)
    candidate = cause if isinstance(cause, BaseException) else exc
    return isinstance(classify_api_exception(candidate), K8sConflictError)


def list_sandbox_names(client: K8sClient, namespace: str, label_selector: str) -> list[str]:
    """``CancelKind`` list step: the names of the sandboxes matching *label_selector*."""
    response = client.custom_objects_api.list_namespaced_custom_object(
        group=GROUP,
        version=VERSION,
        namespace=namespace,
        plural=SANDBOX_PLURAL,
        label_selector=label_selector,
    )
    return [str(obj["metadata"]["name"]) for obj in _items(response) if obj.get("metadata")]


def delete_sandbox(client: K8sClient, namespace: str, name: str) -> None:
    """``CancelKind`` delete step: delete one sandbox (a 404 is handled by the caller)."""
    client.custom_objects_api.delete_namespaced_custom_object(
        group=GROUP, version=VERSION, namespace=namespace, plural=SANDBOX_PLURAL, name=name
    )


class KubeSwiftSandboxHandler(K8sHandlerBase):
    """Provider API ``KubeSwiftSandbox``: KubeSwift ``SwiftSandbox`` microVMs."""

    PROVIDER_API = PROVIDER_API
    # The ids an acquire reports are the sandbox (machine) names.
    resource_ids_name_machines = True
    # Machines are not pods: never delete a pod by name after a timeout.
    timeout_delete_enabled = False

    # ------------------------------------------------------------------
    # acquire
    # ------------------------------------------------------------------

    def _labels(self, request: Request, machine_id: str) -> dict[str, str]:
        prefix = self._config.label_prefix
        labels = {
            f"{prefix}/managed": "true",
            f"{prefix}/request-id": str(request.request_id),
            f"{prefix}/machine-id": machine_id,
            f"{prefix}/provider-api": PROVIDER_API,
        }
        if self._config.orb_instance_id:
            labels[instance_label_key(prefix)] = self._config.orb_instance_id
        return labels

    def _get_pool(self, namespace: str, name: str) -> dict[str, Any]:
        operation = "get_swiftsandboxpool"
        try:
            with self._timed_api_call(operation):
                return self.with_retry(
                    self.client.custom_objects_api.get_namespaced_custom_object,
                    group=GROUP,
                    version=VERSION,
                    namespace=namespace,
                    plural=POOL_PLURAL,
                    name=name,
                    operation_name=operation,
                )
        except Exception as exc:
            if self.is_not_found(exc):
                self._record_api_exception(exc, operation=operation)
                raise KubeSwiftTemplateError(
                    f"SwiftSandboxPool {namespace}/{name} not found"
                ) from exc
            raise self._classify_and_record_api_exception(exc, operation=operation) from exc

    def _create(
        self, namespace: str, name: str, labels: dict[str, str], spec: dict[str, Any]
    ) -> None:
        """Create one sandbox; a 409 on a sandbox of the same request counts as created.

        Names are deterministic, so a retry after a lost response finds its own
        sandbox already there.  A 409 on a sandbox of another request, one that
        is being deleted, or one that cannot be read is a real conflict.
        """
        operation = "create_swiftsandbox"
        try:
            with self._timed_api_call(operation):
                self.with_retry(
                    self.client.custom_objects_api.create_namespaced_custom_object,
                    group=GROUP,
                    version=VERSION,
                    namespace=namespace,
                    plural=SANDBOX_PLURAL,
                    body={
                        "apiVersion": f"{GROUP}/{VERSION}",
                        "kind": SANDBOX_KIND,
                        "metadata": {"name": name, "namespace": namespace, "labels": labels},
                        "spec": spec,
                    },
                    operation_name=operation,
                )
        except Exception as exc:
            if _is_conflict(exc) and self._is_ours(namespace, name, labels):
                self._logger.debug(
                    "SwiftSandbox %s/%s already exists for this request; treating as created",
                    namespace,
                    name,
                )
                return
            raise self._classify_and_record_api_exception(exc, operation=operation) from exc

    def _is_ours(self, namespace: str, name: str, labels: dict[str, str]) -> bool:
        """Whether the existing sandbox *name* carries this request's label and is not going away."""
        key = f"{self._config.label_prefix}/request-id"
        try:
            existing = self.client.custom_objects_api.get_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=namespace, plural=SANDBOX_PLURAL, name=name
            )
        except Exception as exc:
            self._record_api_exception(exc, operation="get_swiftsandbox")
            return False
        metadata = (existing or {}).get("metadata") or {}
        if metadata.get("deletionTimestamp"):
            return False
        found = metadata.get("labels") or {}
        return bool(labels.get(key)) and found.get(key) == labels.get(key)

    async def acquire_hosts(self, request: Request, template: Template) -> dict[str, Any]:
        typed: KubeSwiftTemplate = as_kubeswift_template(template)
        namespace = self.resolve_namespace(typed)
        count = max(int(request.requested_count), 1)
        pool = (
            await asyncio.to_thread(self._get_pool, namespace, typed.pool) if typed.pool else None
        )
        spec = build_spec(typed, pool)
        self._record_acquire(namespace=namespace, spec_kind=PROVIDER_API)

        names = [
            make_pod_name(str(request.request_id), seq, naming=self._config.naming)
            for seq in range(count)
        ]
        sem = asyncio.Semaphore(_MAX_CONCURRENT_CALLS)

        async def create(name: str) -> None:
            async with sem:
                labels = self._labels(request, name)
                await asyncio.to_thread(self._create, namespace, name, labels, spec)

        results = await asyncio.gather(*(create(n) for n in names), return_exceptions=True)
        created = [
            n for n, r in zip(names, results, strict=True) if not isinstance(r, BaseException)
        ]
        failed = [
            (n, str(r)) for n, r in zip(names, results, strict=True) if isinstance(r, BaseException)
        ]
        for name, error in failed:
            self._logger.warning("SwiftSandbox create failed: %s/%s: %s", namespace, name, error)
        if not created:
            raise RuntimeError(f"no SwiftSandbox created: {failed[0][1] if failed else 'unknown'}")
        return {
            "success": True,
            "resource_ids": created,
            "machine_ids": created,
            "provider_data": {
                "request_id": str(request.request_id),
                "namespace": namespace,
                # The registry reconciles machine ids against this confirmed set.
                "pod_names": created,
                "failed_sandbox_names": [n for n, _ in failed],
                "pool": typed.pool,
            },
        }

    # ------------------------------------------------------------------
    # status
    # ------------------------------------------------------------------

    def instance_dict(self, obj: dict[str, Any]) -> dict[str, Any]:
        """Return ORB's per-instance dict for one ``SwiftSandbox``."""
        metadata = obj.get("metadata") or {}
        status = obj.get("status") or {}
        network = status.get("network") or {}
        machine_status, reason = sandbox_machine_status(
            obj, start_timeout_seconds=self._config.pod_timeout_seconds
        )
        name = metadata.get("name")
        return {
            "instance_id": name,
            "resource_id": name,
            "name": name,
            "status": machine_status,
            "status_reason": reason,
            "private_ip": reportable_ip(obj),
            "public_ip": None,
            "private_dns_name": None,
            "public_dns_name": None,
            "launch_time": status.get("startedAt"),
            "instance_type": f"kubeswift/{PROVIDER_API}",
            "image_id": (obj.get("spec") or {}).get("image"),
            "subnet_id": None,
            "security_group_ids": [],
            "vpc_id": None,
            "tags": metadata.get("labels") or {},
            "provider_data": {
                "namespace": metadata.get("namespace"),
                "node_name": status.get("nodeName"),
                "pod_ip": network.get("podIP"),
                "primary_ip_scope": network.get("primaryIPScope"),
                "phase": status.get("phase"),
                "exit_code": status.get("exitCode"),
            },
        }

    def _list(self, namespace: str, label_selector: str) -> list[dict[str, Any]]:
        operation = "list_swiftsandboxes"
        try:
            with self._timed_api_call(operation):
                response = self.with_retry(
                    self.client.custom_objects_api.list_namespaced_custom_object,
                    group=GROUP,
                    version=VERSION,
                    namespace=namespace,
                    plural=SANDBOX_PLURAL,
                    label_selector=label_selector,
                    operation_name=operation,
                )
        except Exception as exc:
            raise self._classify_and_record_api_exception(exc, operation=operation) from exc
        return _items(response)

    def check_hosts_status(self, request: Request) -> CheckHostsStatusResult:
        """List the request's sandboxes and summarise them into a fulfilment verdict."""
        namespace = self._resolve_request_namespace(request)
        objects = self._list(namespace, self.build_label_selector(request))
        instances = [self.instance_dict(obj) for obj in objects]
        return CheckHostsStatusResult(
            instances=instances,
            fulfilment=fulfilment_for(instances, max(int(request.requested_count), 1)),
        )

    def read_pods_for_return(
        self,
        namespace: str,
        origin_request_id: Optional[str],
        names: list[str],
    ) -> PodReadResult:
        """Read the returned sandboxes (not pods): one that is still listed is not gone.

        A listed sandbox reads ``shutting-down`` even when its own status maps to
        ``terminated`` or ``unknown`` (a ``Completed`` sandbox, an unrecognised
        ``status.phase``, a delete that failed), so the return completes
        only once the sandbox has disappeared.  Any failure to list leaves every
        name unreadable so the caller retries rather than treating the
        sandboxes as gone.
        """
        prefix = self._config.label_prefix
        selector = (
            f"{prefix}/request-id={origin_request_id}"
            if origin_request_id
            else f"{prefix}/managed=true"
        )
        wanted = set(names)
        try:
            objects = self._list(namespace, selector)
        except Exception as exc:
            self._logger.error(
                "list swiftsandboxes failed for return read in %s: %s", namespace, exc
            )
            return PodReadResult(instances=[], unreadable=wanted)
        instances = []
        for obj in objects:
            if (obj.get("metadata") or {}).get("name") not in wanted:
                continue
            instance = self.instance_dict(obj)
            if instance["status"] in ("terminated", "unknown"):
                phase = (obj.get("status") or {}).get("phase") or "unset"
                instance["status"] = "shutting-down"
                instance["status_reason"] = f"SwiftSandbox still exists (phase {phase})"
            instances.append(instance)
        return PodReadResult(instances=instances)

    # ------------------------------------------------------------------
    # release
    # ------------------------------------------------------------------

    def _delete(self, namespace: str, name: str) -> None:
        operation = "delete_swiftsandbox"
        try:
            with self._timed_api_call(operation):
                self.with_retry(
                    delete_sandbox, self.client, namespace, name, operation_name=operation
                )
        except Exception as exc:
            if self.is_not_found(exc):
                return
            raise self._classify_and_record_api_exception(exc, operation=operation) from exc

    async def release_hosts(
        self, machine_ids: list[str], provider_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Delete the named sandboxes; same partial-failure contract as the Pod handler.

        Returns ``deleted`` and ``failed_deletes`` (``(name, reason)`` tuples) and
        raises only when every delete failed.
        """
        if not machine_ids:
            return {"deleted": [], "failed_deletes": []}
        namespace = self._resolve_namespace_from_provider_data(provider_data)
        self._record_release(namespace=namespace, spec_kind=PROVIDER_API)
        sem = asyncio.Semaphore(_MAX_CONCURRENT_CALLS)

        async def delete(name: str) -> None:
            async with sem:
                await asyncio.to_thread(self._delete, namespace, name)

        results = await asyncio.gather(*(delete(m) for m in machine_ids), return_exceptions=True)
        deleted = [
            m for m, r in zip(machine_ids, results, strict=True) if not isinstance(r, BaseException)
        ]
        failed = [
            (m, str(r))
            for m, r in zip(machine_ids, results, strict=True)
            if isinstance(r, BaseException)
        ]
        for name, error in failed:
            self._logger.warning("SwiftSandbox delete failed: %s/%s: %s", namespace, name, error)
        if failed and not deleted:
            raise RuntimeError(f"All SwiftSandbox deletes failed: {failed[0][1]}")
        return {"deleted": deleted, "failed_deletes": failed}

    # ------------------------------------------------------------------
    # examples
    # ------------------------------------------------------------------

    @classmethod
    def get_example_templates(cls) -> list[Template]:
        """Return a pooled and a cold-boot example template."""
        loop = ["/bin/sh", "-c", "while true; do sleep 30; done"]
        return [
            KubeSwiftTemplate(
                template_id="kubeswift-sandbox-pooled",
                name="KubeSwift sandbox from a warm pool",
                description=(
                    "A worker in a SwiftSandbox microVM checked out of the SwiftSandboxPool "
                    "named in pool. Size and network come from the pool; machine_image must "
                    "be the pool's image."
                ),
                provider_api=PROVIDER_API,
                machine_image="docker.io/library/alpine:3.20",
                max_machines=10,
                pool="workers",
                command=loop,
            ),
            KubeSwiftTemplate(
                template_id="kubeswift-sandbox-cold",
                name="KubeSwift sandbox, cold boot",
                description="A SwiftSandbox microVM booted on request (no pool).",
                provider_api=PROVIDER_API,
                machine_image="docker.io/library/alpine:3.20",
                max_machines=10,
                cpu=1,
                memory="512Mi",
                network_mode="restricted",
                command=loop,
            ),
        ]


__all__ = ["KubeSwiftSandboxHandler", "delete_sandbox", "list_sandbox_names"]
