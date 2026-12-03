"""A fake ``SwiftSandbox`` API: custom objects only; any pod, apps or batch call fails the test."""

from __future__ import annotations

import uuid
from typing import Any

from kubernetes.client.exceptions import ApiException


class _Forbidden:
    """Records and refuses every attribute access (``core_v1``, ``apps_v1``, ``batch_v1``)."""

    def __init__(self, name: str, calls: list[str]) -> None:
        self._name = name
        self._calls = calls

    def __getattr__(self, attr: str) -> Any:
        self._calls.append(f"{self._name}.{attr}")
        raise AttributeError(f"{self._name}.{attr} must not be used by the KubeSwift provider")


class FakeCustomObjectsApi:
    """In-memory ``SwiftSandbox`` and ``SwiftSandboxPool`` objects keyed by (plural, ns, name)."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str, str], dict[str, Any]] = {}
        # When True, delete only sets deletionTimestamp (the object lingers).
        self.slow_delete = False
        self.fail_list = False
        # Sandbox name -> HTTP status its create fails with.
        self.create_errors: dict[str, int] = {}

    def sandboxes(self) -> dict[str, dict[str, Any]]:
        return {n: o for (p, _ns, n), o in self.objects.items() if p == "swiftsandboxes"}

    def create_namespaced_custom_object(
        self, group: str, version: str, namespace: str, plural: str, body: dict[str, Any], **_: Any
    ) -> dict[str, Any]:
        name = body["metadata"]["name"]
        if name in self.create_errors:
            raise ApiException(status=self.create_errors[name], reason="refused")
        if (plural, namespace, name) in self.objects:
            raise ApiException(status=409, reason="AlreadyExists")
        obj = {**body, "metadata": {**body["metadata"], "namespace": namespace}}
        obj["metadata"].setdefault("creationTimestamp", "2030-01-01T00:00:00Z")
        obj["metadata"]["uid"] = uuid.uuid4().hex
        self.objects[(plural, namespace, name)] = obj
        return obj

    def get_namespaced_custom_object(
        self, group: str, version: str, namespace: str, plural: str, name: str, **_: Any
    ) -> dict[str, Any]:
        try:
            return self.objects[(plural, namespace, name)]
        except KeyError:
            raise ApiException(status=404, reason="Not Found") from None

    def list_namespaced_custom_object(
        self,
        group: str,
        version: str,
        namespace: str,
        plural: str,
        label_selector: str = "",
        **_: Any,
    ) -> dict[str, Any]:
        if self.fail_list:
            raise ApiException(status=500, reason="boom")
        wanted = dict(part.split("=", 1) for part in label_selector.split(",") if "=" in part)
        items = [
            obj
            for (p, ns, _name), obj in self.objects.items()
            if p == plural
            and ns == namespace
            and all(obj["metadata"].get("labels", {}).get(k) == v for k, v in wanted.items())
        ]
        return {"items": items}

    def delete_namespaced_custom_object(
        self,
        group: str,
        version: str,
        namespace: str,
        plural: str,
        name: str,
        body: Any = None,
        **_: Any,
    ) -> dict[str, Any]:
        key = (plural, namespace, name)
        if key not in self.objects:
            raise ApiException(status=404, reason="Not Found")
        uid = getattr(getattr(body, "preconditions", None), "uid", None)  # getattr: V1DeleteOptions
        if uid is not None and uid != self.objects[key]["metadata"]["uid"]:
            raise ApiException(status=409, reason="Conflict")
        if self.slow_delete:
            self.objects[key]["metadata"]["deletionTimestamp"] = "2030-01-01T00:01:00Z"
        else:
            del self.objects[key]
        return {}


class FakeK8sClient:
    """Stands in for ``K8sClient``: a fake ``custom_objects_api`` and guarded built-in APIs."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.custom_objects_api = FakeCustomObjectsApi()
        self.core_v1 = _Forbidden("core_v1", self.calls)
        self.apps_v1 = _Forbidden("apps_v1", self.calls)
        self.batch_v1 = _Forbidden("batch_v1", self.calls)

    def cleanup(self) -> None:
        return None
