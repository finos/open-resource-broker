"""K8sPodHandler — direct ``v1/Pod`` provisioning handler.

Contract:

* ``acquire_hosts``   — creates N pods concurrently via
  :meth:`CoreV1Api.create_namespaced_pod` wrapped in :func:`asyncio.to_thread`.
* ``check_hosts_status`` — delegated to
  :class:`orb.providers.k8s.handlers.pod_status.PodStatusResolver`, which
  lists pods by ``orb.io/request-id`` label and maps ``status.phase`` to
  an ORB :class:`ProviderFulfilment` verdict.
* ``release_hosts``   — deletes pods by name; 404s are treated as
  best-effort (already gone) and logged at debug.

The handler falls back to on-demand polling when no
:class:`PodStateCache` is wired in.  When a cache is provided the read
path is served from the asyncio watcher's in-memory state instead of
issuing a ``list_namespaced_pod`` per call.
"""

from __future__ import annotations

import asyncio
import copy
from typing import Any, Callable, Optional

from orb.domain.base.ports import LoggingPort
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.infrastructure.di.injectable import injectable
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase
from orb.providers.k8s.infrastructure.handlers.pod_status import PodStatusResolver
from orb.providers.k8s.infrastructure.k8s_client import K8sClient
from orb.providers.k8s.utilities.pod_spec import (
    build_pod_spec,
    make_pod_name,
)
from orb.providers.k8s.watch.pod_state_cache import PodStateCache

# Cap on concurrent ``create_namespaced_pod`` calls.  The kubernetes
# apiserver can throttle requests aggressively; 50 leaves headroom for
# other components on the same controller.
_MAX_CONCURRENT_CREATES = 50


def _classify_pod_create_error(exc: BaseException) -> str:
    """Map a create_namespaced_pod exception to a bounded metric status.

    Falls back to ``"error"`` for anything the classifier does not
    recognise; the metrics module further coerces unknown values to
    ``"unknown"`` so cardinality stays bounded.
    """
    status = getattr(exc, "status", None)  # getattr: exc.status: only ApiException has it
    if status == 409:
        return "conflict"
    if status == 403:
        # 403 with reason=Forbidden covers both RBAC denials and quota
        # exceeded — quota rejections come back as ``reason=Forbidden``
        # with the quota message in the body.
        body = getattr(exc, "body", "") or ""  # getattr: exc.body: only ApiException has it
        if "exceeded quota" in str(body):
            return "quota_exceeded"
        return "forbidden"
    return "error"


@injectable
class K8sPodHandler(K8sHandlerBase):
    """Handler for the ``Pod`` provider-API key.

    One ORB capacity unit equals one ``v1/Pod``.  The pod's ``restartPolicy``
    defaults to ``Never`` but can be set to ``OnFailure`` or ``Always`` via the
    template ``restart_policy`` field or the provider ``default_restart_policy``.
    """

    PROVIDER_API: str = "Pod"
    resource_ids_name_machines = True

    def __init__(
        self,
        kubernetes_client: K8sClient,
        config: K8sProviderConfig,
        logger: LoggingPort,
        max_concurrent_creates: int = _MAX_CONCURRENT_CREATES,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        *,
        circuit_breaker_failure_threshold: int = 5,
        circuit_breaker_reset_timeout: int = 60,
        pod_state_cache: Optional[PodStateCache] = None,
        cache_alive: Optional[Callable[[], bool]] = None,
        stale_cache_timeout_seconds: Optional[float] = None,
        native_spec_service: Optional[Any] = None,
        node_state_cache: Optional[Any] = None,
        metrics: Optional[Any] = None,
    ) -> None:
        super().__init__(
            kubernetes_client=kubernetes_client,
            config=config,
            logger=logger,
            max_retries=max_retries,
            base_delay=base_delay,
            max_delay=max_delay,
            circuit_breaker_failure_threshold=circuit_breaker_failure_threshold,
            circuit_breaker_reset_timeout=circuit_breaker_reset_timeout,
            pod_state_cache=pod_state_cache,
            cache_alive=cache_alive,
            stale_cache_timeout_seconds=stale_cache_timeout_seconds,
            native_spec_service=native_spec_service,
            metrics=metrics,
            node_state_cache=node_state_cache,
        )
        self._max_concurrent_creates = max_concurrent_creates
        self._status_resolver = PodStatusResolver(self)

    # ------------------------------------------------------------------
    # acquire_hosts
    # ------------------------------------------------------------------

    async def acquire_hosts(self, request: Request, template: Template) -> dict[str, Any]:
        """Create ``request.requested_count`` pods concurrently.

        Pod naming: ``orb-{request_id[:8]}-{seq:04d}``.  All pods share
        the request-id label so :meth:`check_hosts_status` can list them
        with a single label selector.

        Returns a dict consumed by the strategy's ``acquire`` to build
        the :class:`Accepted` outcome:

        * ``resource_ids`` — list of pod names that were submitted.
        * ``machine_ids``  — identical to ``resource_ids`` for the Pod
          handler.
        * ``provider_data`` — ``{"namespace": ns, "pod_names": [...]}``.
        """
        namespace = self.resolve_namespace(template)
        count = max(int(request.requested_count), 1)
        self._record_acquire(namespace=namespace, spec_kind=self.PROVIDER_API)
        self._logger.info(
            "Kubernetes pod acquire: request_id=%s namespace=%s count=%s",
            request.request_id,
            namespace,
            count,
        )

        # Native-spec escape hatch (opt-in via K8sProviderConfig.native_spec_enabled):
        # when the operator-supplied template carries a native_spec and
        # the feature is enabled, the rendered dict replaces the body
        # built by build_pod_spec.  Each pod gets a per-pod copy with
        # its unique name / machine-id stamped over the rendered body so
        # the request-scoped label selector still works.
        native_pod_body = (
            self._native_spec_service.process_pod_spec(template, request, namespace=namespace)
            if self._native_spec_service is not None
            else None
        )

        sem = asyncio.Semaphore(self._max_concurrent_creates)
        pods_to_create: list[tuple[str, Any]] = []
        _audited = False
        for seq in range(count):
            pod_name = make_pod_name(str(request.request_id), seq, naming=self._config.naming)
            if native_pod_body is not None:
                pod_body: Any = self._stamp_native_pod_body(
                    native_pod_body,
                    pod_name=pod_name,
                    machine_id=pod_name,
                    namespace=namespace,
                    request=request,
                )
            else:
                pod_body = build_pod_spec(
                    template,
                    request,
                    pod_name=pod_name,
                    machine_id=pod_name,  # 1 pod = 1 machine for Pod
                    namespace=namespace,
                    provider_api=self.PROVIDER_API,
                    config=self._config,
                )
            # Audit the spec once per acquire call (all pods share the same
            # spec shape so auditing the first body is sufficient).
            if not _audited:
                self._audit_spec_body(pod_body)
                _audited = True
            pods_to_create.append((pod_name, pod_body))

        results = await asyncio.gather(
            *(
                self._create_one_pod(sem=sem, namespace=namespace, pod_name=name, body=body)
                for name, body in pods_to_create
            ),
            return_exceptions=True,
        )

        created: list[str] = []
        failures: list[tuple[str, str]] = []
        for (pod_name, _), result in zip(pods_to_create, results, strict=True):
            if isinstance(result, BaseException):
                failures.append((pod_name, str(result)))
                self._record_pod_creation(
                    namespace=namespace,
                    status=_classify_pod_create_error(result),
                )
                self._logger.warning(
                    "Pod create failed: request_id=%s pod=%s error=%s",
                    request.request_id,
                    pod_name,
                    result,
                )
            else:
                created.append(pod_name)
                self._record_pod_creation(namespace=namespace, status="success")

        if failures and not created:
            # Hard fail — surface the first error as the outcome so callers
            # can present something actionable.
            first_error = failures[0][1]
            raise RuntimeError(
                f"All pod creates failed for request {request.request_id}: {first_error}"
            )

        return {
            "success": True,
            "resource_ids": created,
            "machine_ids": created,
            "provider_data": {
                "request_id": str(request.request_id),
                "namespace": namespace,
                "pod_names": created,
                "failed_pod_names": [name for name, _ in failures],
            },
        }

    def _stamp_native_pod_body(
        self,
        native_body: dict[str, Any],
        *,
        pod_name: str,
        machine_id: str,
        namespace: str,
        request: Request,
    ) -> dict[str, Any]:
        """Stamp per-pod identity onto a rendered native pod body.

        The native_spec is rendered once for the whole acquire call, so
        the same dict would be submitted N times without re-stamping —
        the kubernetes API server would reject the second create as a
        duplicate.  This helper deep-copies the rendered dict and
        overwrites the per-pod fields (name, machine-id label, namespace).

        Operator-controlled non-identity fields (labels, annotations,
        spec.*) are preserved.
        """
        body = copy.deepcopy(native_body)
        metadata = body.setdefault("metadata", {})
        metadata["name"] = pod_name
        metadata["namespace"] = namespace
        labels = dict(metadata.get("labels", {}) or {})
        labels[f"{self._config.label_prefix}/machine-id"] = machine_id
        labels[f"{self._config.label_prefix}/request-id"] = str(request.request_id)
        labels[f"{self._config.label_prefix}/managed"] = "true"
        if self._config.orb_instance_id:
            labels[f"{self._config.label_prefix}/orb-instance"] = self._config.orb_instance_id
        metadata["labels"] = labels
        return body

    async def _create_one_pod(
        self,
        *,
        sem: asyncio.Semaphore,
        namespace: str,
        pod_name: str,
        body: Any,
    ) -> str:
        """Submit a single ``create_namespaced_pod`` call under the semaphore.

        409 AlreadyExists idempotency: when a retried create returns 409, the
        pod may already exist from a previous attempt (e.g. the response was
        lost in flight).  If the existing pod carries the same
        ``orb.io/request-id`` label as the body being submitted, we treat the
        create as succeeded — the pod is ours and is already present.  A 409
        on a pod that belongs to a different request (genuine conflict) is
        still treated as a failure.
        """
        async with sem:
            try:
                with self._timed_api_call("create_namespaced_pod"):
                    await asyncio.to_thread(
                        self.with_retry,
                        self.client.core_v1.create_namespaced_pod,
                        namespace=namespace,
                        body=body,
                        operation_name="create_namespaced_pod",
                    )
            except Exception as exc:
                if getattr(exc, "status", None) == 409:  # getattr: only ApiException has it
                    # 409 AlreadyExists — check whether the existing pod is ours.
                    if await self._is_our_pod(namespace, pod_name, body):
                        self._logger.debug(
                            "Pod %s in %s already exists and belongs to this request "
                            "(idempotent retry) — treating as created",
                            pod_name,
                            namespace,
                        )
                        return pod_name
                    # Genuine conflict — a pod with this name exists but it is not
                    # ours (different request-id label or no label at all).
                raise self._classify_and_record_api_exception(
                    exc, operation="create_namespaced_pod"
                ) from exc
        return pod_name

    async def _is_our_pod(self, namespace: str, pod_name: str, body: Any) -> bool:
        """Return True when the existing pod at ``pod_name`` carries our request-id label.

        Used to distinguish idempotent 409s (retried create that already
        landed) from genuine conflicts (same pod name, different request).
        Returns False on any read failure so the caller falls through to the
        normal error path.
        """
        label_prefix = self._config.label_prefix
        # Extract the request-id from the body we were trying to submit so
        # we can compare it against the existing pod's label.
        try:
            if isinstance(body, dict):
                body_metadata: Any = body.get("metadata", {}) or {}
            else:
                # getattr: a non-dict body is a V1Pod, whose metadata is None when unset
                body_metadata = getattr(body, "metadata", None) or {}
            if isinstance(body_metadata, dict):
                body_labels: dict[str, str] = dict(body_metadata.get("labels", {}) or {})
            else:
                # getattr: V1ObjectMeta.labels is None when the pod body has no labels
                body_labels = dict(getattr(body_metadata, "labels", None) or {})
            our_request_id = body_labels.get(f"{label_prefix}/request-id")
        except Exception:
            return False

        if not our_request_id:
            return False

        try:
            existing = await asyncio.to_thread(
                self.client.core_v1.read_namespaced_pod,
                name=pod_name,
                namespace=namespace,
            )
            existing_metadata = getattr(existing, "metadata", None)  # getattr: Optional in V1Pod
            # getattr: V1ObjectMeta.labels is Optional and None when the API server omits it
            existing_labels: dict[str, str] = dict(getattr(existing_metadata, "labels", None) or {})
            return existing_labels.get(f"{label_prefix}/request-id") == our_request_id
        except Exception:
            return False

    # ------------------------------------------------------------------
    # check_hosts_status — delegated to PodStatusResolver
    # ------------------------------------------------------------------

    def check_hosts_status(self, request: Request) -> CheckHostsStatusResult:
        """Delegate the status read path to :class:`PodStatusResolver`."""
        return self._status_resolver.check_hosts_status(request)

    # ------------------------------------------------------------------
    # release_hosts
    # ------------------------------------------------------------------

    async def release_hosts(
        self,
        machine_ids: list[str],
        provider_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Delete the named pods concurrently; 404s are best-effort.

        Mirrors the partial-failure semantics of ``acquire_hosts``:
        individual pod deletes that fail are logged at WARNING and
        collected, but do not abort the remaining deletes.  The method
        only raises when *all* deletes failed, so that orphaned pods are
        surfaced rather than silently dropped.

        Returns a dict with:
        * ``deleted``        — pod names successfully removed.
        * ``failed_deletes`` — pod names that could not be deleted after
          retries (each entry is a ``(name, reason)`` tuple).

        Args:
            machine_ids: Pod names to delete.  For the Pod handler the
                machine_id IS the pod name (1 ORB unit = 1 pod).
            provider_data: The ``provider_data`` dict stamped onto the
                Request aggregate at acquire time.  Carries
                ``namespace`` (falls back to the provider default when
                absent).
        """
        request_id = provider_data.get("request_id", "unknown")
        if not machine_ids:
            self._logger.debug(
                "release_hosts called with no machine_ids for request %s — no-op",
                request_id,
            )
            return {"deleted": [], "failed_deletes": []}

        namespace = self._resolve_namespace_from_provider_data(provider_data)
        self._record_release(namespace=namespace, spec_kind=self.PROVIDER_API)
        self._logger.info(
            "Kubernetes pod release: request_id=%s namespace=%s pods=%s",
            request_id,
            namespace,
            machine_ids,
        )

        sem = asyncio.Semaphore(self._max_concurrent_creates)
        results = await asyncio.gather(
            *(
                self._delete_one_pod(sem=sem, namespace=namespace, pod_name=pid)
                for pid in machine_ids
            ),
            return_exceptions=True,
        )

        deleted: list[str] = []
        failed_deletes: list[tuple[str, str]] = []
        for pod_name, result in zip(machine_ids, results, strict=True):
            if isinstance(result, BaseException):
                reason = str(result)
                failed_deletes.append((pod_name, reason))
                self._logger.warning(
                    "Pod delete failed: request_id=%s pod=%s reason=%s",
                    request_id,
                    pod_name,
                    reason,
                )
            else:
                deleted.append(pod_name)

        if failed_deletes and not deleted:
            # All deletes failed — raise so the caller can surface the error.
            first_error = failed_deletes[0][1]
            raise RuntimeError(f"All pod deletes failed for request {request_id}: {first_error}")

        return {"deleted": deleted, "failed_deletes": failed_deletes}

    async def _delete_one_pod(
        self,
        *,
        sem: asyncio.Semaphore,
        namespace: str,
        pod_name: str,
    ) -> None:
        """Delete a single pod by name; swallow 404s silently.

        Uses a single try/except path.  A thin ``_delete_pod_or_skip``
        helper wraps the raw API call so that 404 responses are converted
        to a no-op *before* the retry layer sees them — this prevents
        consuming retry budget on an already-gone pod while keeping the
        two-exception-class behaviour (404 → silent success, other errors
        → WARNING + re-raise) in one place.
        """

        def _delete_pod_or_skip() -> None:
            """Call delete_namespaced_pod; silently return on 404."""
            try:
                self.client.core_v1.delete_namespaced_pod(
                    name=pod_name,
                    namespace=namespace,
                )
            except Exception as exc:
                if self.is_not_found(exc):
                    # Already gone — treat as success so the retry layer
                    # never sees this and no retry budget is consumed.
                    return
                raise

        async with sem:
            try:
                with self._timed_api_call("delete_namespaced_pod"):
                    await asyncio.to_thread(
                        self.with_retry,
                        _delete_pod_or_skip,
                        operation_name="delete_namespaced_pod",
                    )
            except Exception as exc:
                if self.is_not_found(exc):
                    # Defensive: with_retry may re-raise after max attempts;
                    # unwrap and swallow if it wraps a 404.
                    self._logger.debug(
                        "Pod %s in %s already gone (404) — treating as success",
                        pod_name,
                        namespace,
                    )
                    return
                self._logger.warning(
                    "Pod delete failed: pod=%s namespace=%s error=%s",
                    pod_name,
                    namespace,
                    exc,
                )
                typed = self._classify_and_record_api_exception(
                    exc, operation="delete_namespaced_pod"
                )
                raise typed from exc

    # ------------------------------------------------------------------
    # Pod labels (TAG_INSTANCES)
    # ------------------------------------------------------------------

    async def patch_pod_labels(
        self, *, namespace: str, pod_name: str, labels: dict[str, str]
    ) -> bool:
        """Merge ``labels`` into one pod's ``metadata.labels``.

        Returns ``False`` when the pod does not exist in ``namespace`` (404)
        and ``True`` once the patch is applied.  Other errors are recorded in
        ``orb_k8s_api_errors_total`` and raised.  The 404 is turned into a
        return value before the retry layer sees it, as the delete path does,
        so a missing pod costs no retry budget and does not count towards the
        circuit breaker.
        """
        body = {"metadata": {"labels": dict(labels)}}

        def _patch_or_report_missing() -> bool:
            try:
                self.client.core_v1.patch_namespaced_pod(
                    name=pod_name, namespace=namespace, body=body
                )
            except Exception as exc:
                if self.is_not_found(exc):
                    return False
                raise
            return True

        try:
            with self._timed_api_call("patch_namespaced_pod"):
                return await asyncio.to_thread(
                    self.with_retry,
                    _patch_or_report_missing,
                    operation_name="patch_namespaced_pod",
                )
        except Exception as exc:
            if self.is_not_found(exc):
                return False
            self._record_api_exception(exc, operation="patch_namespaced_pod")
            raise

    async def find_managed_pod_namespace(self, pod_name: str) -> Optional[str]:
        """Return the namespace of the ORB-managed pod named ``pod_name``, if any.

        Used when the provider watches every namespace (``namespaces: ["*"]``)
        and the pod is not in the default namespace.  Lists across all
        namespaces with a field selector on the name and the
        ``<label_prefix>/managed=true`` label, so a pod ORB did not create is
        never matched.  ``pod_name`` must already be a valid pod name.
        """
        from orb.providers.k8s.utilities.labels import build_label_selector

        selector = build_label_selector(self.config.label_prefix, "managed", "true")
        try:
            with self._timed_api_call("list_pod_for_all_namespaces"):
                response = await asyncio.to_thread(
                    self.with_retry,
                    self.client.core_v1.list_pod_for_all_namespaces,
                    field_selector=f"metadata.name={pod_name}",
                    label_selector=selector,
                    operation_name="list_pod_for_all_namespaces",
                )
        except Exception as exc:
            self._record_api_exception(exc, operation="list_pod_for_all_namespaces")
            raise
        # getattr: the SDK returns V1PodList / V1Pod objects, but tests and
        # degraded apiserver responses can omit items, metadata or namespace.
        for pod in getattr(response, "items", None) or []:
            namespace = getattr(getattr(pod, "metadata", None), "namespace", None)
            if namespace:
                return str(namespace)
        return None

    # ------------------------------------------------------------------
    # Examples
    # ------------------------------------------------------------------

    @classmethod
    def get_example_templates(cls) -> list[Template]:
        """Return one example template that submits as a ``Pod``."""
        from orb.providers.k8s.domain.template.k8s_template_aggregate import (
            K8sResourceQuantities,
            K8sTemplate,
        )

        return [
            K8sTemplate(
                template_id="k8s-pod-example",
                name="Kubernetes Pod example",
                description="Submit a single pod via the kubernetes provider.",
                provider_api="Pod",
                machine_image="registry.k8s.io/pause:3.9",
                max_machines=1,
                resource_requests=K8sResourceQuantities(cpu="100m", memory="128Mi"),
                resource_limits=K8sResourceQuantities(cpu="500m", memory="256Mi"),
            ),
        ]


__all__ = ["K8sPodHandler"]
