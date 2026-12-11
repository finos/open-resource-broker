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
