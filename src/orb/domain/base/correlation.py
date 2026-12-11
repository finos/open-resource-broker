"""Correlation identifiers shared by logs, spans and metrics.

The identifiers an operation is known by (request id, machine id, provider type,
request type) are held in context variables so code that logs, starts a span or
records a metric can tag its output without every caller passing them down. This
module imports no telemetry library, so the domain, application and bootstrap
layers may all use it.

Which identifier may appear where is fixed here:

* logs and spans may carry all four;
* metrics may carry only ``provider_type`` and ``request_type``. Both are small
  enumerations; ``request_id`` and ``machine_id`` are unbounded and are never
  metric labels.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Optional

REQUEST_ID = "request_id"
MACHINE_ID = "machine_id"
PROVIDER_TYPE = "provider_type"
REQUEST_TYPE = "request_type"

LOG_FIELDS: frozenset[str] = frozenset({REQUEST_ID, MACHINE_ID, PROVIDER_TYPE, REQUEST_TYPE})
SPAN_ATTRS: frozenset[str] = frozenset({REQUEST_ID, MACHINE_ID, PROVIDER_TYPE, REQUEST_TYPE})
METRIC_ATTRS: frozenset[str] = frozenset({PROVIDER_TYPE, REQUEST_TYPE})

_VARS: dict[str, ContextVar[Optional[str]]] = {
    name: ContextVar(f"orb_correlation_{name}", default=None) for name in sorted(LOG_FIELDS)
}

# Callbacks told about each bind. Empty unless telemetry is enabled.
_listeners: list[Callable[[Mapping[str, str]], None]] = []


def add_listener(listener: Callable[[Mapping[str, str]], None]) -> None:
    """Call ``listener`` with the bound identifiers each time ``bind_correlation`` binds."""
    if listener not in _listeners:
        _listeners.append(listener)


def remove_listener(listener: Callable[[Mapping[str, str]], None]) -> None:
    """Stop calling ``listener``; unknown listeners are ignored."""
    with contextlib.suppress(ValueError):
        _listeners.remove(listener)


def current_correlation() -> dict[str, str]:
    """Return the identifiers bound in the current context."""
    return {name: value for name, var in _VARS.items() if (value := var.get()) is not None}


@contextmanager
def bind_correlation(**ids: Any) -> Iterator[None]:
    """Bind correlation identifiers for the duration of the block.

    Unknown names and empty values are ignored. Identifiers already bound by an
    outer block stay in place unless the inner block rebinds them. Listeners
    run once after binding; a listener that fails never affects the caller,
    so listeners report their own errors.
    """
    values = {name: str(v) for name, v in ids.items() if name in _VARS and v not in (None, "")}
    tokens = [(_VARS[name], _VARS[name].set(value)) for name, value in values.items()]
    if values:
        for listener in tuple(_listeners):
            with contextlib.suppress(Exception):
                listener(values)
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


def metric_attributes(**attrs: Any) -> dict[str, str]:
    """Return only the attributes a metric may carry, dropping unset values."""
    return {k: str(v) for k, v in attrs.items() if k in METRIC_ATTRS and v not in (None, "")}
