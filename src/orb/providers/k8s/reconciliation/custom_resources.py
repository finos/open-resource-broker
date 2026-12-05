"""Custom resource kinds swept by the orphan garbage collector.

A provider type built on the Kubernetes provider names the kinds its handlers
create in ``K8sProviderStrategy._ORPHAN_GC_KINDS``; the collector lists each
one in every watched namespace and treats its objects exactly like pods (see
:mod:`orb.providers.k8s.reconciliation.orphan_gc`).  This module holds the kind
type and the list, classify and delete steps for custom objects.

Only namespaced kinds are supported.  An object without a namespace (a
cluster-scoped kind) is never classified, so nothing is ever deleted with an
empty namespace.  Built-in API groups are refused outright, so a declaration
like ``deployments.apps`` cannot turn the collector loose on workloads it does
not own.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable, Literal, Optional, Protocol, Union

from orb.domain.base.ports import LoggingPort
from orb.providers.k8s.infrastructure.k8s_client import K8sClient

_LIST_TIMEOUT_SECONDS = 60

#: Built-in API groups that are never swept: ``""`` is the core group.  Any
#: group ending in ``.k8s.io`` (or equal to ``k8s.io``) is refused as well.
_BUILTIN_GROUPS = frozenset({"", "core", "apps", "batch", "autoscaling", "policy", "extensions"})

#: The pods kind.  ``_ORPHAN_GC_KINDS`` names it next to custom resources.
PODS: Literal["pods"] = "pods"


def _is_builtin_group(group: str) -> bool:
    return group in _BUILTIN_GROUPS or group == "k8s.io" or group.endswith(".k8s.io")


@dataclass(frozen=True)
class K8sCustomResource:
    """A namespaced custom resource kind whose orphans the GC may delete.

    Only objects carrying ``<label_prefix>/managed=true``, this installation's
    ``<label_prefix>/orb-instance`` and a ``<label_prefix>/request-id`` label
    are ever considered.
    """

    group: str
    version: str
    plural: str

    def __post_init__(self) -> None:
        for name in ("version", "plural"):
            # getattr: name is data: it iterates the dataclass's own field names
            if not getattr(self, name):
                raise ValueError(f"K8sCustomResource.{name} must be a non-empty string")
        if _is_builtin_group(self.group):
            raise ValueError(
                f"K8sCustomResource.group {self.group!r} is a built-in API group; "
                "only custom resource kinds can be swept"
            )

    def __str__(self) -> str:
        return f"{self.plural}.{self.group}/{self.version}"


#: A kind the orphan GC sweeps: pods, or a custom resource kind.
OrphanKind = Union[Literal["pods"], K8sCustomResource]


@dataclass(frozen=True)
class OrphanCustomResource:
    """A custom object that carries the managed labels of an unknown request."""

    resource: K8sCustomResource
    name: str
    namespace: str
    uid: Optional[str]
    request_id: Optional[str]
    creation_timestamp: Optional[str]


class _SweepStats(Protocol):
    """The counters of ``OrphanGCStats`` this module updates (no import, no cycle)."""

    skipped_unlabeled: int
    total_orphans_deleted: int
    delete_failures: int


def _status(exc: BaseException) -> Optional[int]:
    return getattr(exc, "status", None)  # getattr: ApiException carries status; others do not


class CustomResourceSweep:
    """List, classify and delete orphaned objects of the declared kinds.

    Owned by :class:`OrphanGarbageCollector`, which supplies the shared
    statistics and the min-age / storage re-check guard (*may_delete*).
    """

    def __init__(
        self,
        *,
        client: K8sClient,
        logger: LoggingPort,
        stats: _SweepStats,
        stats_lock: threading.Lock,
        may_delete: Callable[[str, Optional[str], Optional[str]], bool],
        set_last_error: Callable[[Optional[str]], None],
    ) -> None:
        """Share the collector's client, stats, delete guard and last-error setter.

        *set_last_error* takes *stats_lock* itself, so it is never called while
        the lock is held.
        """
        self._client = client
        self._logger = logger
        self._stats = stats
        self._stats_lock = stats_lock
        self._may_delete = may_delete
        self._set_last_error = set_last_error
        # Kinds already reported as not served (404) or forbidden (403), and
        # objects already reported as listed without a uid.
        self._warned: set[str] = set()

    def collect(
        self,
        resource: K8sCustomResource,
        namespace: Optional[str],
        label_selector: str,
        *,
        request_id_label: str,
        instance_label: str,
        instance_id: str,
        known_ids: set[str],
    ) -> list[OrphanCustomResource]:
        """Return the orphaned objects of *resource* in *namespace* (``None``: all)."""
        orphans: list[OrphanCustomResource] = []
        for obj in self._list(resource, namespace, label_selector):
            orphan = classify(
                obj,
                resource=resource,
                known_ids=known_ids,
                request_id_label=request_id_label,
                instance_label=instance_label,
                instance_id=instance_id,
            )
            if orphan is None:
                continue
            if not orphan.request_id:
                with self._stats_lock:
                    self._stats.skipped_unlabeled += 1
                self._logger.warning(
                    "Managed custom resource has no request-id label; not deleting: "
                    "kind=%s name=%s namespace=%s",
                    resource,
                    orphan.name,
                    orphan.namespace,
                )
                continue
            orphans.append(orphan)
        return orphans

    def _list(
        self, resource: K8sCustomResource, namespace: Optional[str], label_selector: str
    ) -> list[dict[str, Any]]:
        api = self._client.custom_objects_api
        kwargs = {
            "group": resource.group,
            "version": resource.version,
            "plural": resource.plural,
            "label_selector": label_selector,
            "timeout_seconds": _LIST_TIMEOUT_SECONDS,
        }
        try:
            if namespace is None:
                response = api.list_cluster_custom_object(**kwargs)
            else:
                response = api.list_namespaced_custom_object(namespace=namespace, **kwargs)
        except Exception as exc:
            self._report_list_failure(resource, namespace, exc)
            return []
        with self._stats_lock:
            # Listed again: the next 404 or 403 is a new outage and warns again.
            self._warned.discard(f"404:{resource}")
            self._warned.discard(f"403:{resource}:{namespace}")
        items = response.get("items") if isinstance(response, dict) else None
        return [item for item in items or [] if isinstance(item, dict)]

    def _report_list_failure(
        self, resource: K8sCustomResource, namespace: Optional[str], exc: BaseException
    ) -> None:
        ns_label = namespace if namespace is not None else "*"
        status = _status(exc)
        if status in (403, 404):
            # Not served (CRD missing) or not permitted: an install-time state,
            # not a transient failure.  Say so once per kind, without a traceback.
            reason = "is not served by the cluster" if status == 404 else "may not be listed"
            # A missing CRD is cluster-wide; a missing Role is per namespace.
            key = f"404:{resource}" if status == 404 else f"403:{resource}:{namespace}"
            with self._stats_lock:
                first = key not in self._warned
                self._warned.add(key)
            if status == 403:
                self._set_last_error(f"list {resource} forbidden (namespace={ns_label})")
            log = self._logger.warning if first else self._logger.debug
            log("Orphan GC: %s %s; skipping it (namespace=%s)", resource, reason, ns_label)
            return
        self._set_last_error(f"list {resource} failed: {exc}")
        self._logger.warning(
            "Orphan GC: list %s failed for namespace=%s: %s",
            resource,
            ns_label,
            exc,
            exc_info=True,
        )

    def delete(self, orphan: OrphanCustomResource) -> None:
        """Best-effort delete under the GC's guards; 404 and a changed uid are not failures.

        An object listed without a uid is kept: its delete could not be pinned to
        it.  That is warned once per object, then logged at debug on later sweeps.
        """
        label = f"{orphan.resource} {orphan.namespace}/{orphan.name}"
        if not orphan.uid:
            # Without a uid the delete could not be pinned to the listed object.
            key = f"nouid:{label}"
            with self._stats_lock:
                first = key not in self._warned
                self._warned.add(key)
            log = self._logger.warning if first else self._logger.debug
            log("Keeping %s: it was listed without a uid", label)
            return
        if not self._may_delete(label, orphan.request_id, orphan.creation_timestamp):
            return
        from kubernetes.client import V1DeleteOptions, V1Preconditions

        # Delete only the object that was listed, not one recreated under its name.
        body = V1DeleteOptions(preconditions=V1Preconditions(uid=orphan.uid))
        try:
            self._client.custom_objects_api.delete_namespaced_custom_object(
                group=orphan.resource.group,
                version=orphan.resource.version,
                namespace=orphan.namespace,
                plural=orphan.resource.plural,
                name=orphan.name,
                body=body,
            )
        except Exception as exc:
            status = _status(exc)
            if status == 404:
                with self._stats_lock:
                    self._stats.total_orphans_deleted += 1
                self._logger.debug("Orphan %s already gone (404)", label)
                return
            if status == 409:
                self._logger.info("Keeping %s: it was recreated after the sweep listed it", label)
                return
            with self._stats_lock:
                self._stats.delete_failures += 1
            self._set_last_error(f"delete {label}: {exc}")
            self._logger.warning("Orphan custom resource delete failed: %s error=%s", label, exc)
            return
        with self._stats_lock:
            self._stats.total_orphans_deleted += 1
        self._logger.info(
            "Orphan custom resource deleted: kind=%s name=%s namespace=%s request_id=%s",
            orphan.resource,
            orphan.name,
            orphan.namespace,
            orphan.request_id,
        )


def classify(
    obj: dict[str, Any],
    *,
    resource: K8sCustomResource,
    known_ids: set[str],
    request_id_label: str,
    instance_label: str,
    instance_id: str,
) -> Optional[OrphanCustomResource]:
    """Return *obj* as an orphan, or ``None`` when it is not one or cannot be deleted safely.

    ``None`` for: no name, no namespace (a cluster-scoped kind), already being
    deleted, another installation's object, or a request ORB still knows.
    """
    metadata = obj.get("metadata")
    if not isinstance(metadata, dict):
        return None
    name = metadata.get("name")
    namespace = metadata.get("namespace")
    if not name or not namespace or metadata.get("deletionTimestamp"):
        return None
    labels = dict(metadata.get("labels") or {})
    if not instance_id or labels.get(instance_label) != instance_id:
        return None
    request_id = labels.get(request_id_label)
    if request_id is not None and request_id in known_ids:
        return None
    uid = metadata.get("uid")
    created = metadata.get("creationTimestamp")
    return OrphanCustomResource(
        resource=resource,
        name=str(name),
        namespace=str(namespace),
        uid=str(uid) if uid else None,
        request_id=request_id,
        creation_timestamp=str(created) if created is not None else None,
    )


__all__ = [
    "PODS",
    "CustomResourceSweep",
    "K8sCustomResource",
    "OrphanCustomResource",
    "OrphanKind",
    "classify",
]
