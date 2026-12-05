"""Orphan GC sweep of custom resource kinds supplied by the provider type.

A provider type names the kinds the GC sweeps in ``_ORPHAN_GC_KINDS``: pods,
namespaced custom resource kinds, or both.  Custom objects are treated exactly
like pods: only this installation's objects, nothing on an empty or failed
request lookup, min-age and re-check before every delete.
"""

from __future__ import annotations

import datetime
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest
from kubernetes.client import V1DeleteOptions, V1Preconditions
from kubernetes.client.exceptions import ApiException

from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.reconciliation.custom_resources import (
    PODS,
    K8sCustomResource,
    OrphanCustomResource,
    OrphanKind,
)
from orb.providers.k8s.reconciliation.orphan_gc import OrphanGarbageCollector
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy
from orb.providers.k8s.strategy.reconciliation_lifecycle import K8sReconciliationLifecycle

_SANDBOXES = K8sCustomResource("sandbox.example.io", "v1alpha1", "sandboxes")
_OLD = "2026-06-19T11:00:00Z"


def _obj(
    *,
    name: str,
    request_id: str | None,
    namespace: str | None = "orb",
    instance: str = "orb-a",
    creation_timestamp: str = _OLD,
    deleting: bool = False,
    uid: str | None = "uid-1",
) -> dict[str, Any]:
    labels = {"orb.io/managed": "true", "orb.io/orb-instance": instance}
    if request_id is not None:
        labels["orb.io/request-id"] = request_id
    metadata: dict[str, Any] = {
        "name": name,
        "labels": labels,
        "creationTimestamp": creation_timestamp,
    }
    if namespace is not None:
        metadata["namespace"] = namespace
    if uid is not None:
        metadata["uid"] = uid
    if deleting:
        metadata["deletionTimestamp"] = "2026-06-19T12:00:00Z"
    return {"apiVersion": "sandbox.example.io/v1alpha1", "kind": "Sandbox", "metadata": metadata}


def _make_gc(
    *,
    objects: list[dict[str, Any]] | None = None,
    known: list[str] | None = None,
    existing: list[str] | None = None,
    list_raises: Exception | None = None,
    delete_raises: Exception | None = None,
    kinds: tuple[OrphanKind, ...] = (PODS, _SANDBOXES),
    **config: Any,
) -> tuple[OrphanGarbageCollector, MagicMock, MagicMock]:
    client = MagicMock()
    client.core_v1.list_namespaced_pod.return_value = MagicMock(items=[])
    client.core_v1.list_pod_for_all_namespaces.return_value = MagicMock(items=[])
    custom = client.custom_objects_api
    if list_raises is not None:
        custom.list_namespaced_custom_object.side_effect = list_raises
        custom.list_cluster_custom_object.side_effect = list_raises
    else:
        custom.list_namespaced_custom_object.return_value = {"items": list(objects or [])}
        custom.list_cluster_custom_object.return_value = {"items": list(objects or [])}
    if delete_raises is not None:
        custom.delete_namespaced_custom_object.side_effect = delete_raises

    settings: dict[str, Any] = {
        "orb_instance_id": "orb-a",
        "namespace": "orb",
        "orphan_min_age_seconds": 0,
    }
    settings.update(config)
    logger = MagicMock()
    gc = OrphanGarbageCollector(
        kubernetes_client=client,
        config=K8sProviderConfig(**settings),
        logger=logger,
        known_request_ids=lambda: list(known if known is not None else ["req-live"]),
        existing_request_ids=(
            (lambda ids: [i for i in ids if i in existing]) if existing is not None else None
        ),
        kinds=kinds,
    )
    return gc, custom, logger


# ---------------------------------------------------------------------------
# Kinds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "group", ["", "core", "apps", "batch", "policy", "k8s.io", "networking.k8s.io"]
)
def test_built_in_groups_are_refused(group: str) -> None:
    with pytest.raises(ValueError, match="built-in API group"):
        K8sCustomResource(group, "v1", "things")


@pytest.mark.parametrize(("version", "plural"), [("", "things"), ("v1", "")])
def test_version_and_plural_are_required(version: str, plural: str) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        K8sCustomResource("example.io", version, plural)


def test_kinds_are_required_and_typed() -> None:
    config = K8sProviderConfig(orb_instance_id="orb-a", namespace="orb")
    with pytest.raises(TypeError):
        OrphanGarbageCollector(MagicMock(), config, MagicMock(), known_request_ids=list)  # type: ignore[call-arg]
    with pytest.raises(TypeError, match="orphan GC kind"):
        OrphanGarbageCollector(
            MagicMock(),
            config,
            MagicMock(),
            known_request_ids=list,
            kinds=["deployments.apps"],  # type: ignore[list-item]
        )


def test_an_empty_kind_list_is_refused() -> None:
    config = K8sProviderConfig(orb_instance_id="orb-a", namespace="orb")
    with pytest.raises(ValueError, match="at least one kind"):
        OrphanGarbageCollector(MagicMock(), config, MagicMock(), known_request_ids=list, kinds=())


def test_kinds_are_deduplicated_and_reported() -> None:
    gc, _, _ = _make_gc(kinds=(PODS, _SANDBOXES, _SANDBOXES))
    assert gc.stats.kinds_checked == ["pods", "sandboxes.sandbox.example.io/v1alpha1"]


@pytest.mark.asyncio
async def test_without_pods_the_gc_never_lists_pods() -> None:
    gc, custom, _ = _make_gc(objects=[], kinds=(_SANDBOXES,))
    await gc.run_once()
    custom.list_namespaced_custom_object.assert_called_once()
    gc._client.core_v1.list_namespaced_pod.assert_not_called()
    gc._client.core_v1.list_pod_for_all_namespaces.assert_not_called()


@pytest.mark.asyncio
async def test_pods_only_never_touches_custom_objects() -> None:
    gc, custom, _ = _make_gc(kinds=(PODS,))
    await gc.run_once()
    custom.list_namespaced_custom_object.assert_not_called()
    custom.list_cluster_custom_object.assert_not_called()
    gc._client.core_v1.list_namespaced_pod.assert_called_once()


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reports_an_orphan_without_deleting_by_default() -> None:
    gc, custom, logger = _make_gc(
        objects=[
            _obj(name="sb-live", request_id="req-live"),
            _obj(name="sb-gone", request_id="req-gone"),
        ]
    )
    orphans = await gc.run_once()
    assert orphans == [
        OrphanCustomResource(
            resource=_SANDBOXES,
            name="sb-gone",
            namespace="orb",
            uid="uid-1",
            request_id="req-gone",
            creation_timestamp=_OLD,
        )
    ]
    custom.delete_namespaced_custom_object.assert_not_called()
    assert gc.stats.last_orphans_found == 1
    assert any("Orphan custom resource detected" in str(c) for c in logger.warning.call_args_list)


@pytest.mark.asyncio
async def test_lists_with_this_installations_selector() -> None:
    gc, custom, _ = _make_gc(objects=[])
    await gc.run_once()
    custom.list_namespaced_custom_object.assert_called_once()
    kwargs = custom.list_namespaced_custom_object.call_args.kwargs
    assert kwargs["group"] == "sandbox.example.io"
    assert kwargs["version"] == "v1alpha1"
    assert kwargs["plural"] == "sandboxes"
    assert kwargs["namespace"] == "orb"
    assert kwargs["label_selector"] == "orb.io/managed=true,orb.io/orb-instance=orb-a"


@pytest.mark.asyncio
async def test_cluster_wide_mode_lists_across_namespaces() -> None:
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone", namespace="team-a")], namespaces=["*"]
    )
    orphans = await gc.run_once()
    custom.list_cluster_custom_object.assert_called_once()
    custom.list_namespaced_custom_object.assert_not_called()
    assert [(o.namespace, o.name) for o in orphans] == [("team-a", "sb")]


@pytest.mark.asyncio
async def test_an_object_without_a_namespace_is_never_an_orphan() -> None:
    # A cluster-scoped kind: deleting it would need an empty namespace.
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone", namespace=None)],
        namespaces=["*"],
        auto_cleanup_orphans=True,
    )
    assert await gc.run_once() == []
    custom.delete_namespaced_custom_object.assert_not_called()


@pytest.mark.asyncio
async def test_ignores_objects_of_another_installation() -> None:
    gc, _, _ = _make_gc(objects=[_obj(name="sb", request_id="req-gone", instance="orb-b")])
    assert await gc.run_once() == []


@pytest.mark.asyncio
async def test_ignores_objects_already_being_deleted() -> None:
    gc, _, _ = _make_gc(objects=[_obj(name="sb", request_id="req-gone", deleting=True)])
    assert await gc.run_once() == []


@pytest.mark.asyncio
async def test_object_without_request_id_is_reported_but_never_deleted() -> None:
    gc, custom, _ = _make_gc(objects=[_obj(name="sb", request_id=None)], auto_cleanup_orphans=True)
    assert await gc.run_once() == []
    assert gc.stats.skipped_unlabeled == 1
    custom.delete_namespaced_custom_object.assert_not_called()


@pytest.mark.parametrize("known", [[], None])
@pytest.mark.asyncio
async def test_empty_request_store_lists_nothing(known: list[str] | None) -> None:
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone")], auto_cleanup_orphans=True
    )
    gc._known_request_ids_fn = (lambda: []) if known == [] else None
    assert await gc.run_once() == []
    custom.list_namespaced_custom_object.assert_not_called()
    custom.delete_namespaced_custom_object.assert_not_called()


@pytest.mark.asyncio
async def test_no_instance_id_lists_nothing() -> None:
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone")],
        orb_instance_id=None,
        auto_cleanup_orphans=True,
    )
    assert await gc.run_once() == []
    custom.list_namespaced_custom_object.assert_not_called()


@pytest.mark.parametrize("status", [404, 403])
@pytest.mark.asyncio
async def test_a_new_outage_after_a_good_list_warns_again(status: int) -> None:
    gc, custom, logger = _make_gc()
    outcomes: list[Any] = [ApiException(status=status), {"items": []}, ApiException(status=status)]

    def _list(**_: Any) -> dict[str, Any]:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    custom.list_namespaced_custom_object.side_effect = _list
    for _ in range(3):
        await gc.run_once()
    text = "not served by the cluster" if status == 404 else "may not be listed"
    assert len([c for c in logger.warning.call_args_list if text in str(c)]) == 2


@pytest.mark.asyncio
async def test_forbidden_in_one_namespace_warns_once_while_another_lists() -> None:
    gc, custom, logger = _make_gc(namespaces=["a", "b"])

    def _list(namespace: str, **_: Any) -> dict[str, Any]:
        if namespace == "a":
            raise ApiException(status=403)
        return {"items": []}

    custom.list_namespaced_custom_object.side_effect = _list
    for _ in range(3):
        await gc.run_once()
    assert len([c for c in logger.warning.call_args_list if "may not be listed" in str(c)]) == 1


@pytest.mark.parametrize(
    ("status", "text"), [(404, "not served by the cluster"), (403, "may not be listed")]
)
@pytest.mark.asyncio
async def test_not_served_or_forbidden_is_warned_once_without_traceback(
    status: int, text: str
) -> None:
    gc, _, logger = _make_gc(list_raises=ApiException(status=status))
    assert await gc.run_once() == []
    assert await gc.run_once() == []
    warnings = [c for c in logger.warning.call_args_list if text in str(c)]
    assert len(warnings) == 1
    assert "exc_info" not in warnings[0].kwargs
    assert any(text in str(c) for c in logger.debug.call_args_list)
    if status == 403:
        assert "forbidden" in (gc.stats.last_error or "")
    else:
        assert gc.stats.last_error is None
    gc._client.core_v1.list_namespaced_pod.assert_called()


@pytest.mark.asyncio
async def test_other_list_failure_is_recorded_and_pods_still_swept() -> None:
    gc, _, _ = _make_gc(list_raises=ApiException(status=500))
    assert await gc.run_once() == []
    assert gc.stats.last_error is not None
    assert "sandboxes.sandbox.example.io/v1alpha1" in gc.stats.last_error
    gc._client.core_v1.list_namespaced_pod.assert_called_once()


# ---------------------------------------------------------------------------
# Deletion
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auto_cleanup_deletes_the_listed_object_by_uid() -> None:
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb-gone", request_id="req-gone", uid="uid-9")],
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    custom.delete_namespaced_custom_object.assert_called_once_with(
        group="sandbox.example.io",
        version="v1alpha1",
        namespace="orb",
        plural="sandboxes",
        name="sb-gone",
        body=V1DeleteOptions(preconditions=V1Preconditions(uid="uid-9")),
    )
    assert gc.stats.total_orphans_deleted == 1


@pytest.mark.asyncio
async def test_an_object_listed_without_a_uid_is_never_deleted() -> None:
    gc, custom, logger = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone", uid=None)],
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    custom.delete_namespaced_custom_object.assert_not_called()
    assert gc.stats.total_orphans_deleted == 0
    assert gc.stats.delete_failures == 0
    assert any("without a uid" in str(c) for c in logger.warning.call_args_list)


@pytest.mark.asyncio
async def test_an_object_without_a_uid_is_warned_once_then_logged_at_debug() -> None:
    gc, _, logger = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone", uid=None)],
        auto_cleanup_orphans=True,
    )

    def uid_lines(calls: Any) -> int:
        return sum("without a uid" in str(c) for c in calls)

    for _ in range(3):
        await gc.run_once()
    assert uid_lines(logger.warning.call_args_list) == 1
    assert uid_lines(logger.debug.call_args_list) == 2


@pytest.mark.asyncio
async def test_an_object_recreated_under_the_same_name_is_kept() -> None:
    # The uid precondition fails with 409 Conflict.
    gc, _, logger = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone")],
        delete_raises=ApiException(status=409),
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    assert gc.stats.total_orphans_deleted == 0
    assert gc.stats.delete_failures == 0
    assert any("recreated" in str(c) for c in logger.info.call_args_list)


@pytest.mark.asyncio
async def test_recheck_keeps_an_object_whose_request_reappeared() -> None:
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-new")],
        existing=["req-new"],
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    custom.delete_namespaced_custom_object.assert_not_called()
    assert gc.stats.skipped_recheck == 1


@pytest.mark.asyncio
async def test_young_object_is_not_deleted() -> None:
    young = (
        datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(seconds=5)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    gc, custom, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone", creation_timestamp=young)],
        auto_cleanup_orphans=True,
        orphan_min_age_seconds=300,
    )
    await gc.run_once()
    custom.delete_namespaced_custom_object.assert_not_called()


@pytest.mark.asyncio
async def test_delete_not_found_counts_as_deleted() -> None:
    gc, _, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone")],
        delete_raises=ApiException(status=404),
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    assert gc.stats.total_orphans_deleted == 1
    assert gc.stats.delete_failures == 0


@pytest.mark.asyncio
async def test_delete_failure_is_counted() -> None:
    gc, _, _ = _make_gc(
        objects=[_obj(name="sb", request_id="req-gone")],
        delete_raises=ApiException(status=403),
        auto_cleanup_orphans=True,
    )
    await gc.run_once()
    assert gc.stats.delete_failures == 1
    assert gc.stats.total_orphans_deleted == 0
    assert gc.stats.last_error is not None
    assert gc.stats.last_error.startswith("delete sandboxes.sandbox.example.io/v1alpha1 orb/sb")


# ---------------------------------------------------------------------------
# The provider type supplies the kinds
# ---------------------------------------------------------------------------


class _SandboxStrategy(K8sProviderStrategy):
    _PROVIDER_TYPE = "sandboxes"
    _ORPHAN_GC_KINDS: ClassVar[tuple[OrphanKind, ...]] = (_SANDBOXES,)


def _strategy(cls: type[K8sProviderStrategy]) -> Any:
    config = K8sProviderConfig(  # type: ignore[call-arg]
        namespace="orb", orb_instance_id="orb-a", orphan_gc_enabled=True
    )
    return cls(
        config=config,
        logger=MagicMock(),
        kubernetes_client=MagicMock(),
        known_request_ids=lambda: ["req-live"],
    )


def test_the_kubernetes_provider_sweeps_pods() -> None:
    assert K8sProviderStrategy._ORPHAN_GC_KINDS == (PODS,)
    assert _strategy(K8sProviderStrategy)._reconciliation_lifecycle._orphan_gc_kinds == (PODS,)


@pytest.mark.parametrize(
    ("cls", "expected"),
    [(K8sProviderStrategy, ["pods"]), (_SandboxStrategy, [str(_SANDBOXES)])],
)
@pytest.mark.asyncio
async def test_the_gc_the_lifecycle_builds_takes_the_types_kinds(
    cls: type[K8sProviderStrategy], expected: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    lifecycle: K8sReconciliationLifecycle = _strategy(cls)._reconciliation_lifecycle
    monkeypatch.setattr(OrphanGarbageCollector, "start", lambda self: None)
    lifecycle.maybe_start_orphan_gc()
    assert lifecycle.orphan_gc is not None
    assert lifecycle.orphan_gc.stats.kinds_checked == expected
