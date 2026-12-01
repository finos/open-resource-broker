"""Lease leader election against an in-memory Lease API that enforces the wire format."""

from __future__ import annotations

import asyncio
import copy
import re
import threading
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

from orb.infrastructure.coordination import lease_election
from orb.infrastructure.coordination.lease_election import LeaseApi, LeaseElector

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

MICRO_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z$")

# Shapes recorded from coordination.k8s.io/v1 responses (fixtures, not a live cluster).
NOT_FOUND = {
    "kind": "Status",
    "apiVersion": "v1",
    "metadata": {},
    "status": "Failure",
    "message": 'leases.coordination.k8s.io "orb-reconciler" not found',
    "reason": "NotFound",
    "details": {"name": "orb-reconciler", "group": "coordination.k8s.io", "kind": "leases"},
    "code": 404,
}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeLeaseApi:
    """Stores one Lease; rejects bodies the real API server would reject."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.lease: Optional[dict[str, Any]] = None
        self.version = 0
        self.calls: list[str] = []
        self.fail_with: Optional[int] = None
        self.raise_error: Optional[Exception] = None
        self.delay = 0.0  # seconds the clock advances while a write is in flight
        self.closed = False

    def _check(self, body: dict[str, Any]) -> Optional[Response]:
        spec = body.get("spec", {})
        for field in ("renewTime", "acquireTime"):
            if field in spec and not MICRO_TIME.match(str(spec[field])):
                return 422, {"kind": "Status", "reason": "Invalid", "code": 422}
        for field in ("leaseDurationSeconds", "leaseTransitions"):
            if field in spec and (type(spec[field]) is not int):
                return 422, {"kind": "Status", "reason": "Invalid", "code": 422}
        return None

    def _inject(self) -> Optional[Response]:
        if self.raise_error is not None:
            raise self.raise_error
        if self.fail_with is not None:
            return self.fail_with, {"kind": "Status", "code": self.fail_with}
        return None

    async def get(self) -> Response:
        self.calls.append("GET")
        if (failure := self._inject()) is not None:
            return failure
        if self.lease is None:
            return 404, copy.deepcopy(NOT_FOUND)
        return 200, copy.deepcopy(self.lease)

    async def create(self, body: dict[str, Any]) -> Response:
        self.calls.append("POST")
        if (failure := self._inject()) is not None:
            return failure
        if (bad := self._check(body)) is not None:
            return bad
        if self.lease is not None:
            return 409, {"kind": "Status", "reason": "AlreadyExists", "code": 409}
        return 201, self._store(body)

    async def update(self, body: dict[str, Any], timeout: Optional[float] = None) -> Response:
        self.calls.append("PUT")
        if (failure := self._inject()) is not None:
            return failure
        if (bad := self._check(body)) is not None:
            return bad
        self.clock.now += self.delay
        if self.lease is None:
            return 404, copy.deepcopy(NOT_FOUND)
        if body["metadata"].get("resourceVersion") != self.lease["metadata"]["resourceVersion"]:
            return 409, {"kind": "Status", "reason": "Conflict", "code": 409}
        return 200, self._store(body)

    def _store(self, body: dict[str, Any]) -> dict[str, Any]:
        self.version += 1
        stored = copy.deepcopy(body)
        stored["metadata"]["resourceVersion"] = str(self.version)
        self.lease = stored
        return copy.deepcopy(stored)

    def close(self) -> None:
        self.closed = True


Response = tuple[int, dict[str, Any]]


class Owner:
    """Records what the elector tells its owner."""

    def __init__(self, api: FakeLeaseApi, start_result: Any = True) -> None:
        self.api = api
        self.started = 0
        self.stopped: list[bool] = []
        self.start_result = start_result
        self.stop_gate: Optional[asyncio.Event] = None
        self.log: list[str] = []

    def on_started(self) -> Any:
        self.started += 1
        return self.start_result

    async def on_stopped(self, graceful: bool) -> None:
        self.stopped.append(graceful)
        if self.stop_gate is not None:
            await self.stop_gate.wait()
        self.log.append("stopped")


def make(
    api: FakeLeaseApi,
    clock: Clock,
    identity: str = "a",
    owner: Optional[Owner] = None,
    **overrides: Any,
) -> tuple[LeaseElector, Owner]:
    owner = owner or Owner(api)
    params: dict[str, Any] = dict(
        identity=identity,
        namespace="ns",
        lease_name="orb-reconciler",
        lease_duration=15,
        renew_deadline=10,
        retry_period=2,
        on_started=owner.on_started,
        on_stopped=owner.on_stopped,
        clock=clock,
    )
    params.update(overrides)
    return LeaseElector(api, **params), owner


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def api(clock: Clock) -> FakeLeaseApi:
    return FakeLeaseApi(clock)


class TestAcquire:
    async def test_missing_lease_is_created_and_leads(self, api, clock):
        elector, owner = make(api, clock)
        await elector.step()
        assert elector.is_leader and owner.started == 1
        spec = api.lease["spec"]
        assert spec["holderIdentity"] == "a" and spec["leaseTransitions"] == 0
        assert MICRO_TIME.match(spec["renewTime"]) and MICRO_TIME.match(spec["acquireTime"])

    async def test_lost_create_race_does_not_lead(self, api, clock):
        elector, owner = make(api, clock)

        async def lose(body):
            api.calls.append("POST")
            api.lease = None
            return 409, {"reason": "AlreadyExists"}

        api.create = lose
        await elector.step()
        assert not elector.is_leader and owner.started == 0

    async def test_fake_rejects_other_time_formats_and_float_durations(self, api, clock):
        base = {"metadata": {}, "spec": {"renewTime": "2026-12-01T10:00:00Z"}}
        assert (await api.create(base))[0] == 422
        base["spec"]["renewTime"] = "2026-12-01T10:00:00.123Z"
        assert (await api.create(base))[0] == 422
        base["spec"]["renewTime"] = "2026-12-01T10:00:00.123456Z"
        base["spec"]["leaseDurationSeconds"] = 15.0
        assert (await api.create(base))[0] == 422
        base["spec"]["leaseDurationSeconds"] = 15
        assert (await api.create(base))[0] == 201

    async def test_one_leader_at_every_step_and_follower_never_takes_over(self, api, clock):
        first, _ = make(api, clock, "a")
        second, _ = make(api, clock, "b")
        for _ in range(40):
            await first.step()
            await second.step()
            assert [first.is_leader, second.is_leader].count(True) == 1
            clock.now += 2
        assert first.is_leader

    async def test_takeover_only_after_lease_duration_on_the_observers_clock(self, api, clock):
        leader, _ = make(api, clock, "a")
        follower, owner = make(api, clock, "b")
        await leader.step()
        # Timestamps far from the observer's wall clock must not matter.
        api.lease["spec"]["renewTime"] = "1999-01-01T00:00:00.000000Z"
        await follower.step()
        clock.now += 14.9
        await follower.step()
        assert not follower.is_leader
        clock.now += 0.2
        await follower.step()
        assert follower.is_leader and owner.started == 1
        assert api.lease["spec"]["holderIdentity"] == "b"
        assert api.lease["spec"]["leaseTransitions"] == 1

    @pytest.mark.parametrize("recorded", [None, 0, 5])
    async def test_short_or_missing_record_duration_gives_no_instant_takeover(
        self, api, clock, recorded
    ):
        leader, _ = make(api, clock, "a")
        follower, _ = make(api, clock, "b")
        await leader.step()
        if recorded is None:
            del api.lease["spec"]["leaseDurationSeconds"]
        else:
            api.lease["spec"]["leaseDurationSeconds"] = recorded
        await follower.step()
        clock.now += 14
        await follower.step()
        assert not follower.is_leader
        clock.now += 1.5
        await follower.step()
        assert follower.is_leader

    async def test_longer_record_duration_is_respected(self, api, clock):
        leader, _ = make(api, clock, "a")
        follower, _ = make(api, clock, "b")
        await leader.step()
        api.lease["spec"]["leaseDurationSeconds"] = 60
        await follower.step()
        clock.now += 30
        await follower.step()
        assert not follower.is_leader
        clock.now += 31
        await follower.step()
        assert follower.is_leader

    async def test_released_lease_is_taken_at_once(self, api, clock):
        leader, _ = make(api, clock, "a")
        follower, _ = make(api, clock, "b")
        await leader.step()
        api.lease["spec"]["holderIdentity"] = None
        await follower.step()
        assert follower.is_leader

    async def test_start_returning_false_is_tolerated(self, api, clock):
        elector, owner = make(api, clock, owner=Owner(api, start_result=False))
        await elector.step()
        await elector.step()
        assert elector.is_leader and owner.started == 1

    async def test_start_raising_does_not_break_the_loop(self, api, clock):
        elector, owner = make(api, clock)
        owner_start = MagicMock(side_effect=RuntimeError("boom"))
        elector._on_started = owner_start
        await elector.step()
        assert elector.is_leader


class TestRenew:
    async def test_conflict_steps_down_without_graceful_stop_and_stops_renewing(self, api, clock):
        elector, owner = make(api, clock)
        await elector.step()
        api.lease["metadata"]["resourceVersion"] = "other"
        await elector.step()
        await asyncio.sleep(0)
        assert not elector.is_leader
        assert owner.stopped == [False]

    async def test_slow_stop_does_not_hold_up_the_step(self, api, clock):
        owner = Owner(api)
        owner.stop_gate = asyncio.Event()
        elector, _ = make(api, clock, owner=owner)
        await elector.step()
        api.lease["metadata"]["resourceVersion"] = "other"
        await asyncio.wait_for(elector.step(), 1)
        owner.stop_gate.set()

    async def test_restart_waits_for_the_pending_stop(self, api, clock):
        owner = Owner(api)
        owner.stop_gate = asyncio.Event()
        elector, _ = make(api, clock, owner=owner)
        await elector.step()
        api.lease["metadata"]["resourceVersion"] = "other"
        await elector.step()
        api.lease["spec"]["holderIdentity"] = None
        order: list[str] = []
        owner.on_started = lambda: order.append("start") or True
        elector._on_started = owner.on_started
        task = asyncio.create_task(elector.step())
        await asyncio.sleep(0.01)
        assert order == []
        owner.stop_gate.set()
        await task
        assert order == ["start"] and owner.log == ["stopped"]

    async def test_failures_past_the_renew_deadline_step_down(self, api, clock):
        elector, owner = make(api, clock)
        await elector.step()
        api.fail_with = 503
        clock.now += 9
        await elector.step()
        assert elector.is_leader
        clock.now += 2
        await elector.step()
        await asyncio.sleep(0)
        assert not elector.is_leader and owner.stopped == [False]

    async def test_timeouts_count_as_failures(self, api, clock):
        elector, owner = make(api, clock)
        await elector.step()
        api.raise_error = asyncio.TimeoutError()
        clock.now += 11
        await elector.step()
        await asyncio.sleep(0)
        assert owner.stopped == [False]

    async def test_deadline_runs_from_before_the_successful_put(self, api, clock):
        elector, owner = make(api, clock)
        await elector.step()
        clock.now += 5
        api.delay = 3  # the PUT is accepted at t+5 and answered at t+8
        await elector.step()
        api.delay = 0
        api.fail_with = 503
        clock.now = 1000 + 15.5  # 10.5s after the PUT was sent, 7.5s after it returned
        await elector.step()
        await asyncio.sleep(0)
        assert owner.stopped == [False]

    async def test_denied_is_logged_loudly_then_at_a_bounded_rate(self, api, clock):
        elector, _ = make(api, clock)
        elector._log = log = MagicMock()
        api.fail_with = 403
        for _ in range(5):
            await elector.step()
            clock.now += 2
        assert log.error.call_count == 1
        message = log.error.call_args.args[0] % log.error.call_args.args[1:]
        assert "403" in message and "leases.coordination.k8s.io/orb-reconciler" in message
        clock.now += 60
        await elector.step()
        assert log.error.call_count == 2


class TestShutdown:
    async def test_in_flight_pass_finishes_before_the_lease_is_released(self, api, clock):
        owner = Owner(api)
        owner.stop_gate = asyncio.Event()
        elector, _ = make(api, clock, owner=owner, retry_period=0.01)
        task = asyncio.create_task(elector.run())
        while not elector.is_leader:
            await asyncio.sleep(0.01)
        puts_before = api.calls.count("PUT")
        task.cancel()
        await asyncio.sleep(0.05)
        assert owner.stopped == [True]
        assert api.calls.count("PUT") <= puts_before + 1  # no release while the pass runs
        assert api.lease["spec"]["holderIdentity"] == "a"
        owner.stop_gate.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert api.lease["spec"]["holderIdentity"] is None
        assert owner.log == ["stopped"] and api.closed

    async def test_release_error_is_logged_not_raised(self, api, clock):
        elector, owner = make(api, clock, retry_period=0.01)
        elector._log = log = MagicMock()
        task = asyncio.create_task(elector.run())
        while not elector.is_leader:
            await asyncio.sleep(0.01)
        api.raise_error = RuntimeError("api down")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert owner.stopped == [True] and log.warning.called and api.closed

    async def test_follower_cancel_only_closes_the_api(self, api, clock):
        elector, owner = make(api, clock, "b", retry_period=0.01)
        await make(api, clock, "a")[0].step()
        task = asyncio.create_task(elector.run())
        await asyncio.sleep(0.03)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert owner.stopped == [] and api.closed


@pytest.fixture
def sa_dir(tmp_path, monkeypatch):
    (tmp_path / "token").write_text("t1\n")
    (tmp_path / "ca.crt").write_text("ca")
    monkeypatch.setattr(lease_election, "SA_DIR", tmp_path)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    monkeypatch.setenv("KUBERNETES_SERVICE_PORT", "443")
    return tmp_path


def _response(status: int = 200, data: Any = None) -> MagicMock:
    response = MagicMock(status_code=status)
    response.json.return_value = {} if data is None else data
    return response


class TestLeaseApi:
    async def test_token_is_reread_and_ca_is_used_for_verification(self, sa_dir, monkeypatch):
        request = MagicMock(return_value=_response())
        monkeypatch.setattr(lease_election.requests.Session, "request", request)
        api = LeaseApi("ns", "orb-reconciler", 2.0)
        try:
            await api.get()
            (sa_dir / "token").write_text("t2\n")
            await api.update({"spec": {}})
        finally:
            api.close()
        first, second = request.call_args_list
        assert first.kwargs["headers"] == {"Authorization": "Bearer t1"}
        assert second.kwargs["headers"] == {"Authorization": "Bearer t2"}
        assert first.kwargs["verify"] == str(sa_dir / "ca.crt")
        assert first.args == (
            "GET",
            "https://10.0.0.1:443/apis/coordination.k8s.io/v1/namespaces/ns/leases/orb-reconciler",
        )
        assert second.args[0] == "PUT"

    async def test_proxy_and_netrc_environment_is_ignored(self, sa_dir, monkeypatch):
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
        monkeypatch.setenv("https_proxy", "http://proxy.invalid:3128")
        monkeypatch.setenv("NO_PROXY", "")
        api = LeaseApi("ns", "n", 2.0)
        try:
            session = api._session
            settings = session.merge_environment_settings(
                "https://10.0.0.1:443/x", {}, None, None, None
            )
            assert session.trust_env is False
            assert settings["proxies"] == {}
        finally:
            api.close()

    async def test_non_json_body_is_tolerated(self, sa_dir, monkeypatch):
        response = _response(502)
        response.json.side_effect = ValueError
        monkeypatch.setattr(
            lease_election.requests.Session, "request", MagicMock(return_value=response)
        )
        api = LeaseApi("ns", "n", 2.0)
        try:
            assert await api.get() == (502, {})
        finally:
            api.close()

    async def test_renewal_lands_while_the_default_executor_is_saturated(self, sa_dir, monkeypatch):
        from concurrent.futures import ThreadPoolExecutor

        release = threading.Event()
        default = ThreadPoolExecutor(max_workers=1)
        asyncio.get_running_loop().set_default_executor(default)
        blocker = asyncio.get_running_loop().run_in_executor(None, release.wait)
        monkeypatch.setattr(
            lease_election.requests.Session,
            "request",
            MagicMock(return_value=_response(200, {"a": 1})),
        )
        api = LeaseApi("ns", "n", 2.0)
        try:
            assert await asyncio.wait_for(api.update({}), 1) == (200, {"a": 1})
        finally:
            release.set()
            await blocker
            api.close()
            default.shutdown()

    async def test_a_hung_call_is_bounded_by_the_total_timeout(self, sa_dir, monkeypatch):
        release = threading.Event()
        monkeypatch.setattr(
            lease_election.requests.Session,
            "request",
            lambda *a, **k: release.wait() or _response(),
        )
        api = LeaseApi("ns", "n", 0.05)
        try:
            with pytest.raises(asyncio.TimeoutError):
                await api.get()
        finally:
            release.set()
            api.close()
