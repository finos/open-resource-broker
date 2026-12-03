"""Asyncio-driven Kubernetes pod watcher.

Wraps the synchronous ``kubernetes.watch.Watch().stream(...)`` generator
in :func:`asyncio.to_thread` so the watch loop coexists with the rest
of the asyncio runtime.  Translates each pod event into a
:class:`~orb.providers.k8s.watch.pod_state_cache.PodState` and
upserts it into the supplied cache.

Resilience contract:

* **410 Gone**          -- drop the in-flight ``resource_version`` and
  restart the stream from ``None`` (the apiserver picks the latest).
  The retry budget is reset because a 410 is expected and not a fault.
* **Other ApiException** -- exponential backoff (1s, 2s, 4s ... capped
  at ``max_backoff_seconds``) and retry.
* **Generic exceptions** -- same exponential backoff.
* **Cancellation**       -- :meth:`stop` flips a flag and cancels the
  worker task; the inner stream is closed via :meth:`Watch.stop` so
  the blocking ``readline()`` returns promptly.
* **Periodic resync**    -- when ``periodic_resync_interval_seconds > 0``
  a second asyncio task fires every N seconds and performs a full LIST
  to reconcile cache drift independent of 410-Gone.  Mirrors the legacy
  ``RefreshPodsTask`` (``hfcron.py``) which ran every ~180 s as a
  correctness backstop against slow-drift apiservers.  Default 0
  (disabled) -- opt in to avoid extra apiserver load.

The watcher is single-namespace; the multi-namespace fan-out lives in
:mod:`~orb.providers.k8s.watch.multi_namespace`.
"""

from __future__ import annotations

import asyncio
import threading
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Callable, Generator, Optional

from orb.domain.base.ports import LoggingPort
from orb.infrastructure.di.injectable import injectable
from orb.providers.k8s.infrastructure.k8s_client import K8sClient
from orb.providers.k8s.utilities.pod_state import (
    extract_status_reason,
    is_crash_loop_or_repeated_failure,
    is_fatal_waiting_reason,
    is_pod_ready,
    pod_status_string,
)
from orb.providers.k8s.watch.pod_state_cache import PodState, PodStateCache

if TYPE_CHECKING:
    from kubernetes.client import V1Pod
    from kubernetes.watch import Watch


# Re-LIST timeout we hand to the apiserver per watch session.  Without
# this the stream can stall behind a dead TCP connection forever.  The
# kubernetes client treats a clean ``timeout_seconds`` expiry as a
# normal end-of-stream and the outer loop simply re-enters.
_DEFAULT_WATCH_TIMEOUT_SECONDS = 300


def _classify_reconnect_reason(exc: BaseException) -> str:
    """Bucket a watch-loop exception into an allowed metric reason.

    Falls back to ``"unknown"`` for anything the classifier does not
    recognise; the metrics module further coerces unknown values to
    ``"unknown"`` so cardinality stays bounded.
    """
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "timeout"
    if isinstance(exc, (ConnectionError, OSError)):
        return "network"
    return "unknown"


# Initial / cap on the exponential-backoff schedule for non-410 errors.
_DEFAULT_BASE_BACKOFF_SECONDS = 1.0
_DEFAULT_MAX_BACKOFF_SECONDS = 60.0


# Factory for ``kubernetes.watch.Watch``.  Wrapped behind a callable so
# tests can inject a stub without monkey-patching the SDK.
WatchFactory = Callable[[], "Watch"]


def _default_watch_factory() -> Watch:
    """Default factory: returns a fresh ``kubernetes.watch.Watch``."""
    from kubernetes.watch import Watch as _Watch

    return _Watch()


@injectable
class K8sWatcher:
    """Watch pods in a single namespace and populate a :class:`PodStateCache`.

    Use one watcher per namespace; the :class:`MultiNamespaceWatcher`
    fans this class out across the configured namespace list.

    Args:
        kubernetes_client: The provider's API facade.  The watcher uses
            ``core_v1.list_namespaced_pod`` (or
            ``core_v1.list_pod_for_all_namespaces`` when ``namespace``
            is ``None``) as the underlying watch target.
        cache: The shared :class:`PodStateCache` to upsert into.
        logger: Logging port.
        namespace: Namespace to watch.  ``None`` runs a cluster-scoped
            watch (used when the provider config is
            ``namespaces=["*"]``).
        label_selector: Selector applied to the watch request; defaults
            to ``"orb.io/managed=true"``.
        request_id_label: Label key carrying the ORB request id; reads
            from the pod's metadata to key the cache.
        provider_api_label: Label key carrying the provider-API type
            (e.g. ``"orb.io/provider-api"``).  Used to apply context-aware
            ``Succeeded`` phase semantics — controller-managed workloads
            (Deployment, StatefulSet) are kept ``"running"`` while bare pods
            and Jobs are mapped to ``"terminated"``.
        watch_timeout_seconds: ``timeout_seconds`` parameter forwarded
            to the apiserver.  The kubernetes client treats expiry as
            a clean end-of-stream and the outer loop reconnects.
        base_backoff_seconds: Initial backoff after a non-410 failure.
        max_backoff_seconds: Cap on the backoff schedule.
        watch_factory: Factory returning a new ``kubernetes.watch.Watch``
            instance.  Tests inject a stub; production uses the default
            which constructs ``kubernetes.watch.Watch()``.
    """

    def __init__(
        self,
        kubernetes_client: K8sClient,
        cache: PodStateCache,
        logger: LoggingPort,
        *,
        namespace: Optional[str],
        label_selector: str = "orb.io/managed=true",
        request_id_label: str = "orb.io/request-id",
        provider_api_label: str = "orb.io/provider-api",
        watch_timeout_seconds: int = _DEFAULT_WATCH_TIMEOUT_SECONDS,
        base_backoff_seconds: float = _DEFAULT_BASE_BACKOFF_SECONDS,
        max_backoff_seconds: float = _DEFAULT_MAX_BACKOFF_SECONDS,
        watch_factory: WatchFactory = _default_watch_factory,
        metrics: Any = None,
        periodic_resync_interval_seconds: int = 0,
    ) -> None:
        self._client = kubernetes_client
        self._cache = cache
        self._logger = logger
        self._namespace = namespace
        self._label_selector = label_selector
        self._request_id_label = request_id_label
        self._provider_api_label = provider_api_label
        self._watch_timeout_seconds = watch_timeout_seconds
        self._base_backoff_seconds = base_backoff_seconds
        self._max_backoff_seconds = max_backoff_seconds
        self._watch_factory = watch_factory
        self._metrics = metrics
        # Periodic full-LIST backstop (0 = disabled).
        self._periodic_resync_interval_seconds = periodic_resync_interval_seconds

        self._task: Optional[asyncio.Task[None]] = None
        self._resync_task: Optional[asyncio.Task[None]] = None
        self._stop_event = asyncio.Event()
        # threading.Event mirrors _stop_event and is safe to read from the
        # worker thread spawned by asyncio.to_thread.  asyncio.Event is bound
        # to the event loop and must only be accessed from the event loop
        # thread; using it from a worker thread is an asyncio contract
        # violation (works under CPython via GIL accident but is not safe in
        # the general case).  _stop_thread_event is set whenever _stop_event
        # is set so both surfaces stay in sync.
        self._stop_thread_event = threading.Event()
        # Guards reads and writes of _active_watch.  Under CPython the GIL
        # makes plain attribute assignment effectively atomic, but using an
        # explicit lock documents the intent and is correct under all
        # implementations.
        self._active_watch_lock = threading.Lock()
        self._active_watch: Optional[Watch] = None
        # Tracked for diagnostics / liveness checks.  Updated each time
        # a watch session ends (cleanly or with error) so external
        # callers can tell "stream produced at least one event" from
        # "stream never connected".
        self._last_event_at: float = 0.0
        self._last_error: Optional[str] = None
        self._consecutive_failures: int = 0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @property
    def namespace(self) -> Optional[str]:
        return self._namespace

    @property
    def last_event_at(self) -> float:
        """Monotonic timestamp of the last event observed (0.0 if none)."""
        return self._last_event_at

    @property
    def last_error(self) -> Optional[str]:
        """Last failure message recorded by the watch loop (None on success)."""
        return self._last_error

    def is_running(self) -> bool:
        """Return ``True`` while the watch task is alive and not cancelled."""
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        """Spawn the watch task on the current event loop.

        Idempotent -- subsequent calls while the task is running are
        ignored.  After :meth:`stop` the watcher can be re-started.

        When ``periodic_resync_interval_seconds > 0``, a second asyncio
        task is also started that performs a full LIST every N seconds
        as a correctness backstop against slow-drift apiservers.
        """
        if self.is_running():
            return
        self._stop_event = asyncio.Event()
        self._stop_thread_event = threading.Event()
        self._consecutive_failures = 0
        self._task = asyncio.create_task(
            self._run(),
            name=(
                f"k8s-watcher[{self._namespace}]"
                if self._namespace is not None
                else "k8s-watcher[cluster]"
            ),
        )
        if self._periodic_resync_interval_seconds > 0:
            self._resync_task = asyncio.create_task(
                self._run_periodic_resync(),
                name=(
                    f"k8s-resync[{self._namespace}]"
                    if self._namespace is not None
                    else "k8s-resync[cluster]"
                ),
            )
            self._logger.info(
                "Kubernetes pod watcher: periodic resync enabled (namespace=%s, interval=%ss)",
                self._namespace,
                self._periodic_resync_interval_seconds,
            )

    async def stop(self) -> None:
        """Stop the watch task (and resync task) and wait for them to settle.

        Safe to call multiple times.  Closes the inner ``Watch`` so the
        blocking stream returns promptly, then awaits the tasks.
        """
        self._stop_event.set()
        self._stop_thread_event.set()
        with self._active_watch_lock:
            watch = self._active_watch
        if watch is not None:
            try:
                # ``Watch.stop`` does its own socket shutdown -- protect
                # against the unlikely case where the SDK raises.
                stop_fn = getattr(watch, "stop", None)  # getattr: watch may lack stop()
                if callable(stop_fn):
                    stop_fn()
            except Exception as exc:  # pragma: no cover -- defensive
                self._logger.debug("Watch.stop raised (ignored): %s", exc, exc_info=True)

        # Stop the periodic resync task first (it waits on _stop_event too).
        resync_task = self._resync_task
        if resync_task is not None and not resync_task.done():
            try:
                await asyncio.wait_for(resync_task, timeout=5.0)
            except asyncio.TimeoutError:
                resync_task.cancel()
                try:
                    await resync_task
                except (asyncio.CancelledError, Exception) as exc:  # pragma: no cover
                    self._logger.debug("Resync task raised during cancellation: %s", exc)
        self._resync_task = None

        task = self._task
        if task is None:
            return
        if not task.done():
            try:
                await asyncio.wait_for(task, timeout=5.0)
            except asyncio.TimeoutError:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception) as exc:  # pragma: no cover
                    self._logger.debug("Watch task raised during cancellation: %s", exc)
        self._task = None

    # ------------------------------------------------------------------
    # Inner loop
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        """Main watch loop — reconnect with backoff until :meth:`stop` is called."""
        resource_version: Optional[str] = None
        while not self._stop_event.is_set():
            try:
                resource_version = await asyncio.to_thread(
                    self._run_one_session,
                    resource_version,
                )
                # Clean end-of-stream (e.g. ``timeout_seconds`` expiry).
                # Loop straight back into a fresh session.
                self._consecutive_failures = 0
                self._last_error = None
                continue
            except _ResourceTooOld:
                # 410 Gone — the resource_version is too old for the
                # apiserver's watch cache.  Correct recovery is a fresh
                # LIST to obtain a consistent snapshot, then resume the
                # watch from the resourceVersion returned by that LIST.
                # Continuing with the stale rv (or rv="0") would allow
                # the apiserver to serve events from any point in its
                # cache and silently skip mutations that occurred in
                # the gap between the last observed rv and the cache
                # start — leaving our cache out of sync.
                self._logger.info(
                    "Kubernetes watch returned 410 Gone (namespace=%s); "
                    "re-listing for a consistent snapshot",
                    self._namespace,
                )
                self._record_reconnect("resource_too_old")
                try:
                    new_rv = await asyncio.to_thread(self._relist_snapshot)
                    resource_version = new_rv or None
                except Exception as exc:
                    self._consecutive_failures += 1
                    self._last_error = str(exc)
                    backoff = self._backoff_for_attempt(self._consecutive_failures)
                    self._logger.warning(
                        "Re-list after 410 failed (namespace=%s, attempt=%s); backing off %ss: %s",
                        self._namespace,
                        self._consecutive_failures,
                        f"{backoff:.1f}",
                        exc,
                    )
                    if await self._sleep_or_stop(backoff):
                        break
                    continue
                self._consecutive_failures = 0
                self._last_error = None
                continue
            except asyncio.CancelledError:  # pragma: no cover — propagated by stop()
                raise
            except Exception as exc:
                self._consecutive_failures += 1
                self._last_error = str(exc)
                self._record_reconnect(_classify_reconnect_reason(exc))
                backoff = self._backoff_for_attempt(self._consecutive_failures)
                self._logger.warning(
                    "Kubernetes watch failed (namespace=%s, attempt=%s); backing off %ss: %s",
                    self._namespace,
                    self._consecutive_failures,
                    f"{backoff:.1f}",
                    exc,
                )
                if await self._sleep_or_stop(backoff):
                    break
                continue
        self._logger.debug("Kubernetes watch loop exited (namespace=%s)", self._namespace)

    async def _run_periodic_resync(self) -> None:
        """Periodically perform a full LIST and reconcile the pod cache.

        Runs as a sibling asyncio task to the main watch loop.  Fires
        every ``periodic_resync_interval_seconds`` seconds (measured
        from the previous resync completion, not the start time) and
        calls :meth:`_relist_snapshot` -- the same full-LIST path used
        on 410-Gone recovery -- to reconcile any cache drift that
        accumulated while the watch was healthy.

        This mirrors the legacy ``RefreshPodsTask`` (``hfcron.py``)
        which ran every ~180 s as a backstop against slow-drift
        apiservers past ``stale_cache_timeout_seconds``.

        Errors during resync are logged as warnings and do not propagate
        -- the watch task continues serving from the existing cache.
        The task exits cleanly when :attr:`_stop_event` is set.
        """
        interval = self._periodic_resync_interval_seconds
        if interval <= 0:
            return  # Disabled -- should not be spawned, but guard defensively.
        self._logger.debug(
            "Kubernetes pod watcher periodic resync task started (namespace=%s, interval=%ss)",
            self._namespace,
            interval,
        )
        while not self._stop_event.is_set():
            # Wait the full interval (or until stop is requested).
            if await self._sleep_or_stop(float(interval)):
                break  # Stop requested.
            if self._stop_event.is_set():
                break
            try:
                self._logger.debug(
                    "Kubernetes pod watcher: starting periodic resync (namespace=%s)",
                    self._namespace,
                )
                await asyncio.to_thread(self._relist_snapshot, evict_absent=True)
                self._logger.debug(
                    "Kubernetes pod watcher: periodic resync complete (namespace=%s)",
                    self._namespace,
                )
            except asyncio.CancelledError:  # pragma: no cover
                raise
            except Exception as exc:
                self._logger.warning(
                    "Kubernetes pod watcher periodic resync failed (namespace=%s): %s",
                    self._namespace,
                    exc,
                )
        self._logger.debug(
            "Kubernetes pod watcher periodic resync task exited (namespace=%s)",
            self._namespace,
        )

    def _record_reconnect(self, reason: str) -> None:
        """Increment ``orb_k8s_watch_reconnects_total`` when metrics are wired."""
        if self._metrics is not None:
            self._metrics.record_watch_reconnect(
                namespace=self._namespace or "*",
                reason=reason,
            )

    def _record_event(self, event_type: str) -> None:
        """Increment ``orb_k8s_watch_events_total`` when metrics are wired."""
        if self._metrics is not None:
            self._metrics.record_watch_event(
                namespace=self._namespace or "*",
                event_type=event_type,
            )

    @contextmanager
    def _timed_list(self, operation: str) -> Generator[None, None, None]:
        """Context manager that observes apiserver LIST latency when metrics are wired."""
        if self._metrics is None:
            yield
            return
        t0 = time.monotonic()
        try:
            yield
        finally:
            elapsed = time.monotonic() - t0
            self._metrics.record_apiserver_latency(operation=operation, seconds=elapsed)

    def _update_cache_gauges(self) -> None:
        """Refresh active_pods / active_requests gauges from the current cache contents."""
        if self._metrics is None:
            return
        ns = self._namespace or "*"
        states = self._cache.all_states()
        pod_count = sum(1 for s in states if not s.deleted)
        request_ids = {s.request_id for s in states if not s.deleted}
        self._metrics.set_active_pods(namespace=ns, count=pod_count)
        self._metrics.set_active_requests(namespace=ns, count=len(request_ids))

    async def _sleep_or_stop(self, seconds: float) -> bool:
        """Sleep for ``seconds`` but wake up early if :meth:`stop` was called.

        Returns ``True`` if the watcher was asked to stop, ``False``
        otherwise.
        """
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=seconds)
            return True
        except asyncio.TimeoutError:
            return False

    def _backoff_for_attempt(self, attempt: int) -> float:
        """Compute the backoff delay for the n-th consecutive failure.

        Doubles each time, capped at :attr:`_max_backoff_seconds`.
        ``attempt`` is 1-based.
        """
        attempt = max(attempt, 1)
        delay = self._base_backoff_seconds * (2 ** (attempt - 1))
        return min(delay, self._max_backoff_seconds)

    # ------------------------------------------------------------------
    # Single watch session (runs in worker thread)
    # ------------------------------------------------------------------

    def _run_one_session(self, resource_version: Optional[str]) -> Optional[str]:
        """Open a single watch session and consume events until it ends.

        Returns the resource_version observed at the end of the session
        so the outer loop can resume; raises :class:`_ResourceTooOld` on
        410 so the outer loop knows to drop the rv.

        Executed via :func:`asyncio.to_thread` from :meth:`_run`.
        """
        watch = self._watch_factory()
        with self._active_watch_lock:
            self._active_watch = watch
        try:
            api_func, kwargs = self._build_list_call(resource_version)
            kwargs.setdefault("label_selector", self._label_selector)
            kwargs.setdefault("timeout_seconds", self._watch_timeout_seconds)
            stream = watch.stream(api_func, **kwargs)
            for event in stream:
                if self._stop_thread_event.is_set():
                    break
                # ``stream`` is typed to potentially yield log strings
                # for non-pod APIs; for pod watches it always yields
                # dicts.  Guard defensively to keep pyright honest.
                if not isinstance(event, dict):
                    continue
                try:
                    self._handle_event(event)
                except Exception as exc:  # pragma: no cover — defensive
                    self._logger.warning(
                        "Failed to handle pod watch event (namespace=%s): %s",
                        self._namespace,
                        exc,
                        exc_info=True,
                    )
            # Stream ended cleanly (timeout / stop).  Return the
            # resource_version the SDK recorded so the next session
            # resumes correctly.
            # getattr: 'resource_version' is optional here and absent when the object omits it
            return getattr(watch, "resource_version", resource_version)
        except Exception as exc:
            if self._is_resource_version_too_old(exc):
                raise _ResourceTooOld() from exc
            raise
        finally:
            with self._active_watch_lock:
                self._active_watch = None

    def _build_list_call(
        self,
        resource_version: Optional[str],
    ) -> tuple[Callable[..., Any], dict[str, Any]]:
        """Pick the list function + kwargs for the current namespace mode."""
        core_v1 = self._client.core_v1
        kwargs: dict[str, Any] = {}
        if resource_version is not None:
            kwargs["resource_version"] = resource_version
        if self._namespace is None:
            return core_v1.list_pod_for_all_namespaces, kwargs
        return core_v1.list_namespaced_pod, {"namespace": self._namespace, **kwargs}

    def _relist_snapshot(self, *, evict_absent: bool = False) -> Optional[str]:
        """Perform a full LIST and reconcile the cache from the response.

        Called after a 410-Gone response (or by the periodic resync task)
        to obtain a consistent snapshot of pods matching the label
        selector.  Returns the ``resourceVersion`` of the LIST so the
        next watch session resumes from a known-good point.

        Reconciliation semantics
        ------------------------
        After upserting every pod from the LIST, pods that were in the
        cache for the scoped namespace/request but are absent from the
        LIST can optionally be evicted (controlled by ``evict_absent``).
        The scope of eviction matches the scope of the LIST:

        * namespace-scoped LIST  → only evict entries in that namespace.
        * cluster-scoped LIST    → evict all entries absent from the LIST.

        This prevents deleted pods from persisting in the cache when the
        watch stream has drifted (periodic resync path).

        **Why eviction is opt-in (``evict_absent=False`` by default)**:

        On 410-Gone recovery the watch stream was disrupted, but the
        second watch session (resumed from the LIST's ``resourceVersion``)
        will deliver DELETE events for any pods that were genuinely
        removed during the gap.  Evicting eagerly here would discard pods
        whose ADDED event arrived via the first watch session but whose
        DELETE event has not been seen yet — pods that are still running
        in the cluster.  Callers that *are* authoritative about absent
        pods (the periodic resync task, where the watch stream is healthy
        and has been running long enough to catch drift) must pass
        ``evict_absent=True`` explicitly.

        Eviction safety: two guards combine to prevent over-eviction:

        (a) Only pods whose cache key existed **before the LIST started**
            are candidates.  The pre-LIST key set is snapshotted while
            holding the cache lock so pods added to the cache by the
            concurrent watch stream during the LIST call are never
            considered for eviction.

        (b) Among those candidates, any pod whose ``last_updated``
            timestamp is strictly greater than ``captured_before`` was
            refreshed by a watch event that arrived after the snapshot was
            taken — that newer event is authoritative and the pod is left
            in place.

        To avoid overwriting a live watch-stream update that arrived
        *after* the LIST snapshot was taken, upserts use
        :meth:`PodStateCache.upsert_if_not_newer` with the monotonic
        timestamp recorded just before the LIST call.  Watch events that
        landed after that timestamp are left in place.

        Runs in a worker thread via :func:`asyncio.to_thread`.
        """
        core_v1 = self._client.core_v1
        kwargs: dict[str, Any] = {"label_selector": self._label_selector}
        # Record the snapshot capture start time before the LIST so we
        # can compare against existing cache entry timestamps and avoid
        # overwriting watch events that arrived after this LIST began.
        captured_before = time.monotonic()

        # (a) Snapshot the set of keys currently in the cache BEFORE the
        # LIST call.  Only pods present in this snapshot are candidates for
        # eviction — pods added to the cache by the concurrent watch stream
        # during the LIST are never considered.
        pre_list_keys: set[tuple[str, str]] = set()
        if evict_absent:
            pre_list_keys = {(s.request_id, s.pod_name) for s in self._cache.all_states()}

        with self._timed_list("list_pods"):
            if self._namespace is None:
                pod_list = core_v1.list_pod_for_all_namespaces(**kwargs)
            else:
                pod_list = core_v1.list_namespaced_pod(namespace=self._namespace, **kwargs)

        # Collect the (request_id, pod_name) pairs returned by the LIST.
        # These are the pods that should remain in the cache after reconcile.
        seen_keys: set[tuple[str, str]] = set()
        for pod in getattr(pod_list, "items", []) or []:  # getattr: 'items' may be absent
            metadata = getattr(pod, "metadata", None)  # getattr: 'metadata' may be absent
            if metadata is None:
                continue
            pod_name = getattr(metadata, "name", None)  # getattr: 'name' is optional on this object
            if not pod_name:
                continue
            labels = dict(getattr(metadata, "labels", None) or {})  # getattr: 'labels' is optional
            request_id = labels.get(self._request_id_label)
            if not request_id:
                continue
            # getattr: 'namespace', 'resource_version' are optional here and absent when the object
            # omits it
            namespace = getattr(metadata, "namespace", None) or self._namespace or ""
            state = self._pod_to_state(pod, request_id, namespace, deleted=False)
            self._cache.upsert_if_not_newer(state, captured_before)
            seen_keys.add((request_id, pod_name))

        # Evict cache entries that are within the LIST scope but absent
        # from the results — these pods were deleted between the last
        # watch event and this LIST.
        #
        # Only runs when evict_absent=True (periodic resync).  See the
        # docstring for why eviction is suppressed on 410-recovery.
        if evict_absent:
            # Scope: for a namespace-scoped LIST, only evict entries in the
            # same namespace; for a cluster-scoped LIST evict all absent
            # entries.  We never evict a pod that was written after
            # ``captured_before`` (i.e. a pod created between the LIST start
            # and now) because we only compare entries whose last_updated is
            # at most ``captured_before``.
            all_current = self._cache.all_states()
            for cached_state in all_current:
                if cached_state.deleted:
                    # Already being torn down by a concurrent watch DELETE.
                    continue
                if (cached_state.request_id, cached_state.pod_name) in seen_keys:
                    continue
                # Only evict within the scope the LIST covered.
                if self._namespace is not None and cached_state.namespace != self._namespace:
                    continue
                # (a) Only evict pods that were in the cache when the LIST
                # started — pods added by the watch stream during the LIST
                # are not authoritative from this snapshot's perspective.
                if (cached_state.request_id, cached_state.pod_name) not in pre_list_keys:
                    continue
                # (b) Guard against evicting a pod that was refreshed by a
                # watch event after the LIST started.
                if cached_state.last_updated > captured_before:
                    continue
                # Pod was present before the LIST, absent from the LIST, within
                # scope, and not refreshed mid-flight — evict as deleted.
                self._logger.debug(
                    "Resync evicting pod absent from LIST (namespace=%s, pod=%s, request_id=%s)",
                    cached_state.namespace,
                    cached_state.pod_name,
                    cached_state.request_id,
                )
                self._cache.delete(cached_state.request_id, cached_state.pod_name)

        list_metadata = getattr(pod_list, "metadata", None)  # getattr: 'metadata' may be absent
        resource_version = getattr(list_metadata, "resource_version", None)
        if not resource_version:
            # Fallback: an empty rv would drop us straight back into a 410
            # loop.  Return ``None`` so the next session starts a fresh
            # watch and observes whatever the apiserver offers.
            return None
        return resource_version

    @staticmethod
    def _is_resource_version_too_old(exc: BaseException) -> bool:
        """Return ``True`` when ``exc`` is a 410 ``ApiException``.

        We avoid an unconditional top-level kubernetes import so the
        architecture test stays happy; this method only runs in the
        worker thread where the SDK is already required.
        """
        try:
            from kubernetes.client.exceptions import ApiException
        except ImportError:
            return False
        if not isinstance(exc, ApiException):
            return False
        return getattr(exc, "status", None) == 410  # getattr: exc.status: only ApiException has it

    # ------------------------------------------------------------------
    # Event translation
    # ------------------------------------------------------------------

    def _handle_event(self, event: dict[str, Any]) -> None:
        """Translate a single watch event into a cache mutation."""
        self._last_event_at = time.monotonic()
        event_type = event.get("type")
        if isinstance(event_type, str):
            self._record_event(event_type)
        pod = event.get("object")
        if pod is None:
            return
        metadata = getattr(pod, "metadata", None)  # getattr: 'metadata' is optional on this object
        if metadata is None:
            return
        pod_name = getattr(metadata, "name", None)  # getattr: 'name' is optional on this object
        if not pod_name:
            return
        labels = dict(getattr(metadata, "labels", None) or {})  # getattr: 'labels' may be absent
        request_id = labels.get(self._request_id_label)
        if not request_id:
            # Pod is managed by ORB (label_selector filter passed) but
            # is missing the request-id label — log once and skip.
            self._logger.debug(
                "Pod %s lacks %s label; skipping cache update",
                pod_name,
                self._request_id_label,
            )
            return

        # getattr: 'namespace' is optional here and absent when the object omits it
        namespace = getattr(metadata, "namespace", None) or self._namespace or ""

        if event_type == "DELETED":
            # Surface the terminal state before evicting so any read
            # racing the delete sees a final snapshot.
            state = self._pod_to_state(pod, request_id, namespace, deleted=True)
            self._cache.upsert(state)
            self._cache.delete(request_id, pod_name)
            self._update_cache_gauges()
            return

        state = self._pod_to_state(pod, request_id, namespace, deleted=False)
        self._cache.upsert(state)
        self._update_cache_gauges()

    def _pod_to_state(
        self,
        pod: V1Pod,
        request_id: str,
        namespace: str,
        *,
        deleted: bool,
    ) -> PodState:
        """Convert a ``V1Pod`` event payload into a :class:`PodState`.

        Mirrors :meth:`K8sPodHandler._instance_dict_for_pod` so
        the cache-fed and list-fed code paths produce identical
        per-instance dicts downstream.
        """
        # getattr: metadata: None on a partial event
        metadata = getattr(pod, "metadata", None)
        # getattr: status: None on a partial event
        status = getattr(pod, "status", None)
        # getattr: spec: None on a partial event
        spec = getattr(pod, "spec", None)

        # getattr: name: absent on a partial event
        name = getattr(metadata, "name", "")
        # getattr: labels: None when unset
        labels = dict(getattr(metadata, "labels", None) or {})
        # getattr: phase: None before scheduling
        phase = getattr(status, "phase", None)
        # getattr: pod_ip: None until assigned
        pod_ip = getattr(status, "pod_ip", None)
        # getattr: host_ip: None until scheduled
        host_ip = getattr(status, "host_ip", None)
        # getattr: node_name: None until scheduled
        node_name = getattr(spec, "node_name", None)
        # getattr: start_time: None until started
        start_time = getattr(status, "start_time", None)
        # getattr: conditions: None when unset
        conditions = list(getattr(status, "conditions", None) or [])
        # getattr: container_statuses: None when unset
        container_statuses = list(getattr(status, "container_statuses", None) or [])

        # Capture the primary container's image so the cache-fed code path
        # can populate image_id on the instance dict (mirrors instance_dict_for_pod).
        # getattr: containers: None on a partial event
        containers = list(getattr(spec, "containers", None) or [])
        # getattr: image: None when unset
        raw_image = getattr(containers[0], "image", None) if containers else None
        image_id: Optional[str] = str(raw_image) if raw_image else None

        # The pod's restartPolicy governs whether repeated restarts are a crash
        # loop (Always/Never) or intended retry semantics (OnFailure).
        # getattr: restart_policy: None when unset
        restart_policy = getattr(spec, "restart_policy", None)

        # Read the provider-API type from the pod label so the Succeeded
        # phase mapping can apply the correct semantics per workload kind.
        pod_provider_api: Optional[str] = labels.get(self._provider_api_label)

        ready = is_pod_ready(conditions)
        status_str = pod_status_string(phase, ready, provider_api=pod_provider_api)
        reason = extract_status_reason(container_statuses, conditions)

        # Controller-managed pods (Deployment, StatefulSet) that reach
        # Succeeded are in a transient state — the controller will respawn
        # them.  Log a warning so operators can investigate.
        if phase == "Succeeded" and status_str == "running":
            self._logger.warning(
                "Pod %s reached Succeeded under %s/%s — controller will respawn; "
                "treating as running until the new pod is ready",
                name,
                pod_provider_api or "unknown",
                name,
            )

        # Escalate a fatal waiting reason (ImagePullBackOff, ErrImagePull, ...)
        # to "failed" so a pod that can never start is not reported as pending
        # forever.  Mirrors pod_state_translator.instance_dict_for_pod so the
        # watcher cache and the on-demand list paths agree.
        if status_str in ("pending", "starting") and is_fatal_waiting_reason(reason):
            status_str = "failed"

        # Escalate crash-looping containers to "failed" regardless of their
        # current oscillation phase.  Mirrors the same logic in
        # pod_state_translator.instance_dict_for_pod so the watcher cache
        # and the on-demand list paths agree.
        if status_str in ("running", "starting", "pending") and is_crash_loop_or_repeated_failure(
            container_statuses, restart_policy=restart_policy
        ):
            status_str = "failed"
            if reason is None:
                reason = "CrashLoopBackOff"

        # DisruptionTarget condition — Karpenter preemption signal.
        disrupted_reason: Optional[str] = None
        disrupted_message: Optional[str] = None
        for cond in conditions:
            # getattr: type: absent on malformed conditions
            cond_type = getattr(cond, "type", None)
            # getattr: status: absent on malformed conditions
            cond_status = getattr(cond, "status", None)
            if cond_type == "DisruptionTarget" and cond_status == "True":
                # getattr: reason: None when unset
                disrupted_reason = str(getattr(cond, "reason", None) or "")
                # getattr: message: None when unset
                disrupted_message = str(getattr(cond, "message", None) or "")
                break

        # Sum restart_count across all containers.
        restart_count: int = sum(
            # getattr: restart_count: None when unset
            int(getattr(cs, "restart_count", 0) or 0)
            for cs in container_statuses
        )

        return PodState(
            request_id=request_id,
            pod_name=name,
            namespace=namespace,
            status=status_str,
            phase=phase,
            ready=ready,
            pod_ip=pod_ip,
            host_ip=host_ip,
            node_name=node_name,
            status_reason=reason,
            start_time=str(start_time) if start_time is not None else None,
            labels=labels,
            deleted=deleted,
            disrupted_reason=disrupted_reason,
            disrupted_message=disrupted_message,
            restart_count=restart_count,
            image_id=image_id,
        )


class _ResourceTooOld(Exception):
    """Internal sentinel for ``ApiException(status=410)`` — never escapes the module."""


__all__ = ["K8sWatcher", "WatchFactory"]
