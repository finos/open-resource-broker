"""Shared fixtures for registry tests."""

from collections.abc import Callable, Iterator

import pytest

from orb.infrastructure.registry.base_registry import BaseRegistry


@pytest.fixture
def reset_registries() -> Iterator[Callable[[], None]]:
    """Drop every cached registry singleton before the test and again after it.

    Registries are process-wide singletons keyed by class name, so state from one
    test is otherwise visible to the next. The yielded callable clears them again
    mid-test, for tests that need a second construction with different arguments.
    """
    BaseRegistry._instances.clear()
    yield BaseRegistry._instances.clear
    BaseRegistry._instances.clear()
