"""Report-only benchmarks for the Request aggregate (in-memory, no network)."""

from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestType

MACHINE_IDS = [f"i-{n:017x}" for n in range(50)]


def test_create_acquire_request(benchmark):
    request = benchmark(Request.create_new_request, RequestType.ACQUIRE, "tmpl", 10, "aws")
    assert request.requested_count == 10


def test_create_return_request(benchmark):
    request = benchmark(
        Request.create_return_request,
        machine_ids=MACHINE_IDS,
        provider_type="aws",
        provider_name="aws-default",
        provider_api="RunInstances",
    )
    assert request.request_type == RequestType.RETURN


def test_provider_format_round_trip(benchmark):
    original = Request.create_new_request(RequestType.ACQUIRE, "tmpl", 10, "aws")

    def round_trip():
        return Request.from_provider_format(original.to_provider_format("aws"), "aws")

    restored = benchmark(round_trip)
    assert restored.request_id == original.request_id
