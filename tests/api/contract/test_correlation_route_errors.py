"""An unknown request on the correlation route answers with the standard error envelope."""

from __future__ import annotations

from orb.api.dependencies import get_request_correlation_orchestrator
from orb.domain.base.exceptions import EntityNotFoundError
from tests.api.contract.harness import Fault


def test_unknown_request_is_a_404_in_the_standard_envelope(app, client):
    fault = Fault(EntityNotFoundError("Request", "req-missing"))
    app.dependency_overrides[get_request_correlation_orchestrator] = lambda: fault
    try:
        response = client.get("/api/v1/requests/req-missing/correlation")
    finally:
        app.dependency_overrides.pop(get_request_correlation_orchestrator, None)

    body = response.json()
    assert response.status_code == 404
    assert "detail" not in body
    assert body["success"] is False
    assert body["error"]["code"]
