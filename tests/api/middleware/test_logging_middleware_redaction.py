"""Query-parameter redaction still applies while records carry correlation fields."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock

import pytest

from orb.api.middleware.logging_middleware import LoggingMiddleware
from orb.domain.base.correlation import bind_correlation
from orb.infrastructure.logging.log_filter import (
    CORRELATION_ATTR,
    install_correlation_record_factory,
    restore_record_factory,
)

pytestmark = pytest.mark.unit


def test_sensitive_query_params_stay_redacted_on_correlated_records(caplog):
    previous = install_correlation_record_factory()
    try:
        middleware = LoggingMiddleware(MagicMock())
        request = MagicMock()
        request.state = MagicMock(spec=[])
        request.client.host = "127.0.0.1"
        request.method = "GET"
        request.url.path = "/api/v1/requests"
        request.query_params = {"token": "s3cret-value", "status": "pending"}

        with caplog.at_level(logging.DEBUG, logger=middleware.logger.name):
            with bind_correlation(request_id="req-1"):
                middleware._log_request(request, "rid-1")
    finally:
        restore_record_factory(previous)

    messages = [r.getMessage() for r in caplog.records]
    assert any("[REDACTED]" in m and "pending" in m for m in messages)
    assert not any("s3cret-value" in m for m in messages)
    assert all(r.__dict__[CORRELATION_ATTR]["request_id"] == "req-1" for r in caplog.records)
