"""Replacing the handler registered for an event type is reported as a warning."""

import warnings

import pytest

from orb.application.events.decorators import EventHandlerRegistry


def _handler(name: str, module: str) -> type:
    return type(name, (), {"__module__": module})


@pytest.fixture(autouse=True)
def _restore_registry():
    saved = dict(EventHandlerRegistry._handlers)
    yield
    EventHandlerRegistry._handlers.clear()
    EventHandlerRegistry._handlers.update(saved)


@pytest.mark.unit
def test_different_class_for_same_event_type_warns() -> None:
    EventHandlerRegistry.register("demo.event")(_handler("First", "mod.a"))
    with pytest.warns(RuntimeWarning, match="demo.event replaced"):
        EventHandlerRegistry.register("demo.event")(_handler("Second", "mod.b"))


@pytest.mark.unit
def test_same_qualified_name_on_reload_does_not_warn() -> None:
    EventHandlerRegistry.register("demo.reload")(_handler("Same", "mod.a"))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        EventHandlerRegistry.register("demo.reload")(_handler("Same", "mod.a"))
    assert not caught
