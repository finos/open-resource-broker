"""Build CLI handler classes in tests the way the CLI wiring does."""

from __future__ import annotations

import inspect
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, TypeVar
from unittest.mock import MagicMock, patch

T = TypeVar("T")


class _RecordingContainer:
    """Collects the factories that the group registrars would register."""

    def __init__(self) -> None:
        self.factories: dict[type, Any] = {}

    def is_registered(self, cls: type) -> bool:
        return cls in self.factories

    def register_singleton(self, cls: type, factory: Any) -> None:
        self.factories[cls] = factory


_factories: dict[type, Any] | None = None


def _wiring_factories() -> dict[type, Any]:
    global _factories
    if _factories is None:
        from orb.cli import handler_wiring

        recorder = _RecordingContainer()
        for name, fn in inspect.getmembers(handler_wiring, inspect.isfunction):
            if name.startswith("register_") and name.endswith("_handlers"):
                fn(recorder)
        _factories = recorder.factories
    return _factories


def build_handler(cls: type[T], container: Any) -> T:
    """Build ``cls`` with the real wiring factory, resolving collaborators from ``container``."""
    return _wiring_factories()[cls](container)


def make_handler(cls: type[T], **collaborators: Any) -> T:
    """Build ``cls`` from keyword collaborators; unspecified parameters get a ``MagicMock``."""
    params = [p for p in inspect.signature(cls.__init__).parameters if p != "self"]
    unknown = set(collaborators) - set(params)
    assert not unknown, f"{cls.__name__} has no parameters {sorted(unknown)}"
    return cls(**{p: collaborators.get(p, MagicMock()) for p in params})  # type: ignore[call-arg]


def handler_method(cls: type, method: str) -> Any:
    """Return ``async def (args, container)`` that runs ``cls.method`` on a handler built from ``container``.

    The handler is built by the real wiring factory, so the test exercises the same
    constructor wiring as the CLI while supplying its own container. A test whose
    handler needs no collaborators passes ``MagicMock()``.
    """

    async def call(args: Any, container: Any) -> Any:
        return await getattr(build_handler(cls, container), method)(args)

    call.__name__ = f"{cls.__name__}.{method}"
    return call


def bind_container(handle: Any, container: Any) -> Any:
    """Return ``async def (args)`` running ``handle`` over ``container``, for a router lookup."""

    async def call(args: Any) -> Any:
        return await handle(args, container)

    return call


@contextmanager
def config_dir(handler_cls: type, directory: Path) -> Iterator[None]:
    """Make ``handler_cls`` read and write ``<directory>/config.json`` as its configuration file.

    The handler sees no configuration file when that path does not exist, as it does
    when the run loaded none.
    """
    target = Path(directory) / "config.json"
    with patch.object(
        handler_cls,
        "_config_file",
        autospec=True,
        side_effect=lambda _self: target if target.exists() else None,
    ):
        yield
