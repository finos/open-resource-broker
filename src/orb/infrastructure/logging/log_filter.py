"""Stamp log records with the correlation identifiers bound when they were created.

A log record factory runs for every record whatever logger created it, so records
from ``orb.x.y`` are tagged as well as root-logger records. A filter would be
skipped for child-logger records. The factory wraps the factory already in place,
so it composes with other wrappers such as OpenTelemetry's ``LoggingInstrumentor``.

The identifiers are kept in one underscore-prefixed record attribute rather than as
top-level attributes: a caller passing ``extra={"request_id": ...}`` would otherwise
fail with ``KeyError`` because the logging module refuses to overwrite an existing
record attribute. Formatters that want the identifiers read ``CORRELATION_ATTR``.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any, Callable

from orb.domain.base.correlation import LOG_FIELDS, current_correlation

CORRELATION_ATTR = "_orb_correlation"

RecordFactory = Callable[..., logging.LogRecord]


def install_correlation_record_factory() -> RecordFactory:
    """Install the factory and return the previous one so it can be restored."""
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        bound = {k: v for k, v in current_correlation().items() if k in LOG_FIELDS}
        if bound:
            setattr(record, CORRELATION_ATTR, bound)
        return record

    factory.__orb_correlation__ = True  # type: ignore[attr-defined]  # marker read by restore_record_factory
    logging.setLogRecordFactory(factory)
    return previous


def restore_record_factory(previous: RecordFactory) -> None:
    """Put ``previous`` back, but only while our factory is still the current one.

    If another component wrapped ours after install, replacing the factory would
    drop that component, so it is left in place.
    """
    if getattr(logging.getLogRecordFactory(), "__orb_correlation__", False):
        logging.setLogRecordFactory(previous)


_AUDIT_LOGGER = "orb.audit"
_STANDARD_ATTRS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
    | {"message", "asctime", "taskName"}
)


def _logging_handler_class() -> Any:
    """Return OpenTelemetry's ``LoggingHandler`` from whichever package ships it.

    Current releases ship it with the logging instrumentation; older SDK releases
    only have it in ``opentelemetry.sdk._logs``, and newer ones removed it there.
    """
    for module_name in (
        "opentelemetry.instrumentation.logging.handler",
        "opentelemetry.sdk._logs",
    ):
        try:
            return importlib.import_module(module_name).LoggingHandler
        except (ImportError, AttributeError):
            continue
    raise ImportError("OpenTelemetry LoggingHandler is not available")


def attach_log_export(logger_provider: Any) -> logging.Handler:
    """Send root-logger records to ``logger_provider`` and return the handler added.

    Only the correlation fields leave the process as attributes: extra record
    attributes (``extra=``) are dropped from the exported copy, and the
    ``orb.audit`` logger, whose records carry user ids and client addresses, is not
    exported at all. The record other handlers receive is never modified.
    """
    import copy

    LoggingHandler = _logging_handler_class()

    class _AllowlistedLoggingHandler(LoggingHandler):
        def emit(self, record: logging.LogRecord) -> None:
            if record.name == _AUDIT_LOGGER or record.name.startswith(_AUDIT_LOGGER + "."):
                return
            exported = copy.copy(record)
            bound = getattr(record, CORRELATION_ATTR, None) or {}
            for key in list(vars(exported)):
                if key not in _STANDARD_ATTRS:
                    delattr(exported, key)
            for key, value in bound.items():
                if key in LOG_FIELDS:
                    setattr(exported, key, value)
            super().emit(exported)

    handler = _AllowlistedLoggingHandler(level=logging.NOTSET, logger_provider=logger_provider)
    logging.getLogger().addHandler(handler)
    return handler


def detach_log_export(handler: logging.Handler) -> None:
    """Remove a handler returned by ``attach_log_export`` from the root logger."""
    logging.getLogger().removeHandler(handler)
