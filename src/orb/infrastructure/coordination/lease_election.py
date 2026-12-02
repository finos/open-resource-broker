"""Leader election on a Kubernetes Lease, using the REST API directly.

The ``kubernetes`` SDK is confined to ``providers/k8s``, so this talks to
``coordination.k8s.io/v1`` with ``requests``. Timing decisions use only the local
monotonic clock: the Lease timestamps are written for humans and never compared.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any, Optional

import requests

from orb.infrastructure.logging.logger import get_logger

SA_DIR = Path("/var/run/secrets/kubernetes.io/serviceaccount")
RELEASE_TIMEOUT = 2.0
DENIED_LOG_INTERVAL = 60.0

Response = tuple[int, dict[str, Any]]


def micro_time() -> str:
    """Kubernetes MicroTime: UTC, exactly six fractional digits."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def in_cluster() -> bool:
    """True when the pod has a Kubernetes service account."""
    return bool(
        os.environ.get("KUBERNETES_SERVICE_HOST")
        and (SA_DIR / "token").is_file()
        and (SA_DIR / "ca.crt").is_file()
    )


def service_account_namespace() -> str:
    """Return the namespace of the pod service account."""
    return (SA_DIR / "namespace").read_text().strip()


class LeaseApi:
    """Lease calls on a private single-thread pool, each bounded by a total timeout.

    A pool of its own keeps renewals from queuing behind provider calls that fill the
    event loop's default executor; ``requests`` only bounds each socket read, so
    ``wait_for`` bounds the whole call.
    """

    def __init__(self, namespace: str, lease_name: str, timeout: float) -> None:
        """Store the Lease location and the request timeout."""
        host = os.environ["KUBERNETES_SERVICE_HOST"]
        port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        host = f"[{host}]" if ":" in host else host
        self._collection = (
            f"https://{host}:{port}/apis/coordination.k8s.io/v1/namespaces/{namespace}/leases"
        )
        self._name = lease_name
        self._timeout = timeout
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="orb-lease")
        # The API server is reached directly: HTTPS_PROXY, NO_PROXY and ~/.netrc must not apply.
        self._session = requests.Session()
        self._session.trust_env = False

    async def get(self) -> Response:
        return await self._call("GET", f"{self._collection}/{self._name}", None, None)

    async def create(self, body: dict[str, Any]) -> Response:
        return await self._call("POST", self._collection, body, None)

    async def update(self, body: dict[str, Any], timeout: Optional[float] = None) -> Response:
        return await self._call("PUT", f"{self._collection}/{self._name}", body, timeout)

    def close(self) -> None:
        """Release the HTTP session."""
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._session.close()

    async def _call(
        self, method: str, url: str, body: Optional[dict[str, Any]], timeout: Optional[float]
    ) -> Response:
        limit = timeout or self._timeout
        future = asyncio.get_running_loop().run_in_executor(
            self._pool, partial(self._request, method, url, body, limit)
        )
        return await asyncio.wait_for(future, limit)

    def _request(
        self, method: str, url: str, body: Optional[dict[str, Any]], limit: float
    ) -> Response:
        # Projected tokens rotate, so the token is read on every call.
        token = (SA_DIR / "token").read_text().strip()
        response = self._session.request(
            method,
            url,
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            verify=str(SA_DIR / "ca.crt"),
            timeout=(limit, limit),
        )
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data if isinstance(data, dict) else {}


class LeaseElector:
    """Holds a Lease while this replica is leader and tells the owner when that changes.

    ``on_started`` is sync and non-blocking. ``on_stopped(graceful)`` is async: on
    step-down it runs as a task with ``graceful=False`` so renewal never stalls; on
    shutdown it is awaited with ``graceful=True`` before the Lease is released, so a
    new leader never starts beside a pass this replica is still finishing.
    """

    def __init__(
        self,
        api: Any,
        *,
        identity: str,
        namespace: str,
        lease_name: str,
        lease_duration: int,
        renew_deadline: int,
        retry_period: float,
        on_started: Callable[[], Any],
        on_stopped: Callable[[bool], Awaitable[None]],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Store the Lease settings and the leadership callbacks."""
        self._api = api
        self._identity = identity
        self._namespace = namespace
        self._name = lease_name
        self._duration = lease_duration
        self._renew_deadline = renew_deadline
        self._retry = retry_period
        self._on_started = on_started
        self._on_stopped = on_stopped
        self._clock = clock
        self._log = get_logger(__name__)
        self._leader = False
        self._lease: dict[str, Any] = {}
        self._last_renew = 0.0
        self._observed: Optional[tuple[Any, Any, Any]] = None
        self._observed_at = 0.0
        self._stop_task: Optional[asyncio.Task[None]] = None
        self._denied_logged_at: Optional[float] = None

    @property
    def is_leader(self) -> bool:
        """True while this replica holds the Lease."""
        return self._leader

    async def run(self) -> None:
        try:
            while True:
                await self.step()
                await asyncio.sleep(self._retry)
        finally:
            await self._shutdown()

    async def step(self) -> None:
        try:
            if self._leader:
                await self._renew()
            else:
                await self._acquire()
        except Exception as exc:
            self._log.warning("Lease %s call failed: %s", self._name, exc)
            self._check_deadline()

    async def _acquire(self) -> None:
        started = self._clock()
        status, data = await self._api.get()
        if status == 404:
            body = self._body({"metadata": {"name": self._name, "namespace": self._namespace}}, 0)
            body["spec"]["acquireTime"] = micro_time()
            status, data = await self._api.create(body)
            if status == 201:
                await self._become_leader(data, started)
            elif status != 409:
                self._failed(status)
            return
        if status != 200:
            self._failed(status)
            return
        spec = data.get("spec") or {}
        key = (spec.get("holderIdentity"), spec.get("renewTime"), spec.get("leaseTransitions"))
        if key != self._observed:
            self._observed, self._observed_at = key, self._clock()
        holder = spec.get("holderIdentity") or ""
        # A record from a replica with other settings must not allow an instant takeover.
        wait = max(int(spec.get("leaseDurationSeconds") or 0), self._duration)
        if holder and self._clock() - self._observed_at < wait:
            return
        transitions = int(spec.get("leaseTransitions") or 0)
        if holder != self._identity:
            transitions += 1
        started = self._clock()
        body = self._body(data, transitions)
        body["spec"]["acquireTime"] = micro_time()
        status, data = await self._api.update(body)
        if status == 200:
            await self._become_leader(data, started)
        elif status != 409:
            self._failed(status)

    async def _renew(self) -> None:
        started = self._clock()
        status, data = await self._api.update(
            self._body(
                self._lease, int((self._lease.get("spec") or {}).get("leaseTransitions") or 0)
            )
        )
        if status == 200:
            self._lease, self._last_renew = data, started
        elif status == 409:
            self._log.warning("Lease %s was taken by another replica; stepping down", self._name)
            self._step_down()
        else:
            self._failed(status)

    def _body(self, base: dict[str, Any], transitions: int) -> dict[str, Any]:
        spec = dict(base.get("spec") or {})
        spec.update(
            holderIdentity=self._identity,
            leaseDurationSeconds=self._duration,
            renewTime=micro_time(),
            leaseTransitions=transitions,
        )
        return {
            "apiVersion": "coordination.k8s.io/v1",
            "kind": "Lease",
            "metadata": dict(base.get("metadata") or {}),
            "spec": spec,
        }

    async def _become_leader(self, data: dict[str, Any], started: float) -> None:
        self._lease, self._last_renew, self._leader = data, started, True
        self._denied_logged_at = None
        if self._stop_task is not None:
            await self._stop_task
            self._stop_task = None
        self._log.info("Acquired Lease %s/%s as %s", self._namespace, self._name, self._identity)
        try:
            if self._on_started() is False:
                self._log.info("Leader work is disabled on this replica; holding the Lease anyway")
        except Exception as exc:
            self._log.error("Starting leader work failed: %s", exc)

    def _failed(self, status: int) -> None:
        if status in (401, 403):
            now = self._clock()
            last = self._denied_logged_at
            if last is None or now - last >= DENIED_LOG_INTERVAL:
                self._denied_logged_at = now
                self._log.error(
                    "Lease API returned %d: the request reconciler will not run. Grant the ORB "
                    "service account get and update on leases.coordination.k8s.io/%s and create "
                    "on leases.coordination.k8s.io in namespace %s.",
                    status,
                    self._name,
                    self._namespace,
                )
        else:
            self._log.warning("Lease %s call returned status %d", self._name, status)
        self._check_deadline()

    def _check_deadline(self) -> None:
        if self._leader and self._clock() - self._last_renew > self._renew_deadline:
            self._log.warning("Lease %s was not renewed in time; stepping down", self._name)
            self._step_down()

    def _step_down(self) -> None:
        self._leader = False
        self._observed = None
        task = asyncio.ensure_future(self._on_stopped(False))
        task.add_done_callback(self._stop_done)
        self._stop_task = task

    def _stop_done(self, task: asyncio.Future[None]) -> None:
        if not task.cancelled() and task.exception() is not None:
            self._log.error("Stopping leader work failed: %s", task.exception())

    async def _shutdown(self) -> None:
        try:
            if self._leader:
                self._leader = False
                try:
                    await self._on_stopped(True)
                except Exception as exc:
                    self._log.error("Stopping leader work failed: %s", exc)
                await self._release()
            elif self._stop_task is not None:
                await asyncio.gather(self._stop_task, return_exceptions=True)
        finally:
            self._api.close()

    async def _release(self) -> None:
        try:
            body = self._body(
                self._lease, int((self._lease.get("spec") or {}).get("leaseTransitions") or 0)
            )
            body["spec"]["holderIdentity"] = None
            await asyncio.wait_for(self._api.update(body, RELEASE_TIMEOUT), RELEASE_TIMEOUT)
        except Exception as exc:
            self._log.warning("Releasing Lease %s failed: %s", self._name, exc)
