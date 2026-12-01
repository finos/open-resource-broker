"""Benchmarks for the Request aggregate (in-memory, no network).

CI compares these against the base commit and fails the job on a regression.
Each body runs BATCH operations so its median stays well above the comparison
floor in dev-tools/ci/compare_benchmarks.py (see the guard test in
tests/unit/dev_tools/test_compare_benchmarks.py).
"""

from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestStatus, RequestType

BATCH = 200
MACHINE_IDS = [f"i-{n:017x}" for n in range(50)]


def test_create_acquire_request(benchmark):
    def create_many():
        for _ in range(BATCH):
            request = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 10, "aws")
        return request

    request = benchmark(create_many)
    assert request.requested_count == 10


def test_create_return_request(benchmark):
    def create_many():
        for _ in range(BATCH):
            request = _new_return_request()
        return request

    request = benchmark(create_many)
    assert request.request_type == RequestType.RETURN


def test_provider_format_round_trip(benchmark):
    original = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 10, "aws")

    def round_trip():
        for _ in range(BATCH):
            restored = Request.from_provider_format(original.to_provider_format("aws"), "aws")
        return restored

    restored = benchmark(round_trip)
    assert restored.request_id == original.request_id


def _new_return_request() -> Request:
    return Request.create_return_request(
        machine_ids=MACHINE_IDS,
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
    )


def test_return_request_status_transition(benchmark):
    def transition():
        for _ in range(BATCH):
            request = _new_return_request().start_processing().complete()
        return request

    request = benchmark(transition)
    assert request.status == RequestStatus.COMPLETED


def test_return_request_machine_ids(benchmark):
    request = _new_return_request()
    extra = [f"i-{n:017x}" for n in range(50, 100)]

    def add_many():
        for _ in range(BATCH):
            updated = request.add_machine_ids(extra)
        return updated

    updated = benchmark(add_many)
    assert len(updated.machine_ids) == 100
