"""The log export handler resolves ``LoggingHandler`` from whichever OpenTelemetry package ships it."""

from __future__ import annotations

import logging
import sys
from types import ModuleType

import pytest

from orb.infrastructure.logging.log_filter import attach_log_export, detach_log_export

pytestmark = pytest.mark.unit

_INSTRUMENTATION = "opentelemetry.instrumentation.logging.handler"
_SDK = "opentelemetry.sdk._logs"


def _handler_module(name: str) -> ModuleType:
    class LoggingHandler(logging.Handler):
        origin = name

        def __init__(self, level: int = logging.NOTSET, logger_provider: object = None) -> None:
            super().__init__(level)

    module = ModuleType(name)
    module.LoggingHandler = LoggingHandler  # type: ignore[attr-defined]
    return module


def _attach(monkeypatch: pytest.MonkeyPatch, **modules: ModuleType | None) -> logging.Handler:
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)  # type: ignore[arg-type]
    handler = attach_log_export(object())
    try:
        return handler
    finally:
        detach_log_export(handler)


def test_prefers_instrumentation_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    handler = _attach(
        monkeypatch,
        **{_INSTRUMENTATION: _handler_module("instrumentation"), _SDK: _handler_module("sdk")},
    )
    assert handler.origin == "instrumentation"  # type: ignore[attr-defined]


def test_falls_back_to_sdk_handler_when_instrumentation_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A None entry in sys.modules makes the import raise ImportError.
    handler = _attach(monkeypatch, **{_INSTRUMENTATION: None, _SDK: _handler_module("sdk")})
    assert handler.origin == "sdk"  # type: ignore[attr-defined]
