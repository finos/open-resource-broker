"""FormatSelector resolves its collaborators lazily and matches select_formatter."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from orb.bootstrap.port_registrations import _build_format_selector
from orb.domain.base.exceptions import ApplicationError
from orb.domain.base.ports.configuration_port import ConfigurationPort
from orb.domain.request.exceptions import RequestValidationError
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.scheduler.factory import SchedulerStrategyFactory
from orb.infrastructure.scheduler.registry import get_scheduler_registry
from orb.interface.format_selection import FormatSelector, select_formatter
from orb.interface.response_formatting_service import ResponseFormattingService
from tests.utilities.reset_singletons import reset_all_singletons


def _strategy(name: str) -> MagicMock:
    strategy = MagicMock()
    strategy.get_scheduler_type.return_value = name
    return strategy


def _config(name: str) -> MagicMock:
    config = MagicMock()
    config.get_scheduler_strategy.return_value = name
    return config


class _Container:
    """Recording fake container; ``get`` logs the requested type."""

    def __init__(self, configured: str = "a", factory: SchedulerStrategyFactory | None = None):
        self.log: list[type] = []
        self.config = _config(configured)
        self.formatter = ResponseFormattingService(_strategy(configured))
        self.factory = factory or SchedulerStrategyFactory()
        self.services = {
            ConfigurationPort: self.config,
            ResponseFormattingService: self.formatter,
            SchedulerStrategyFactory: self.factory,
        }
        self.services[FormatSelector] = _build_format_selector(self)

    def get(self, key):
        self.log.append(key)
        return self.services[key]


@pytest.fixture
def registry():
    reg = get_scheduler_registry()
    yield reg
    reset_all_singletons()


def _register(registry, name: str, builds: list[str] | None = None) -> None:
    def build(_config):
        if builds is not None:
            builds.append(name)
        return _strategy(name)

    registry.register(name, build, lambda c: None, strategy_class=MagicMock)


def test_selector_resolves_nothing_at_construction():
    container = _Container()

    container.get(FormatSelector)
    FormatSelector(
        lambda: container.get(ResponseFormattingService),
        lambda: container.get(ConfigurationPort),
        lambda n: container.get(SchedulerStrategyFactory).create_strategy(n, container),
        lambda: container.get(SchedulerStrategyFactory).invalidate(),
    )

    assert container.log == [FormatSelector]


def test_bootstrap_selector_touches_the_factory_only_when_invalidated():
    container = _Container()
    container.factory.invalidate = MagicMock()  # type: ignore[method-assign]

    selector = container.get(FormatSelector)
    assert container.log == [FormatSelector]

    selector.invalidate()
    selector.invalidate()

    assert container.log == [FormatSelector, SchedulerStrategyFactory]
    assert container.factory.invalidate.call_count == 2


def test_invalidate_calls_the_injected_callable_once():
    calls: list[int] = []
    selector = FormatSelector(MagicMock(), MagicMock(), MagicMock(), lambda: calls.append(1))

    selector.invalidate()

    assert calls == [1]


def test_selector_reads_state_changed_after_construction(registry):
    counts = {ResponseFormattingService: 0, ConfigurationPort: 0, SchedulerStrategyFactory: 0}
    config = {"name": "a"}
    first = ResponseFormattingService(_strategy("a"))
    second = ResponseFormattingService(_strategy("b"))
    current = {"formatter": first}

    def counted(cls, produce):
        def factory(_c):
            counts[cls] += 1
            return produce()

        return factory

    def config_port():
        return _config(config["name"])

    container = DIContainer()
    container.register_singleton(
        ResponseFormattingService, counted(ResponseFormattingService, lambda: current["formatter"])
    )
    container.register_singleton(ConfigurationPort, counted(ConfigurationPort, config_port))
    container.register_singleton(
        SchedulerStrategyFactory, counted(SchedulerStrategyFactory, SchedulerStrategyFactory)
    )
    container.register_singleton(FormatSelector, _build_format_selector)
    _register(registry, "b")

    selector = container.get(FormatSelector)
    assert list(counts.values()) == [0, 0, 0]

    container.register_singleton(
        ResponseFormattingService, counted(ResponseFormattingService, lambda: second)
    )
    config["name"] = "b"

    assert selector.select(None) is second
    assert selector.select("b") is second
    assert counts == {
        ResponseFormattingService: 1,
        ConfigurationPort: 1,
        SchedulerStrategyFactory: 0,
    }


def _outcome(call):
    try:
        return ("ok", call())
    except Exception as exc:
        return (type(exc), str(exc), type(exc.__cause__))


def test_selector_matches_select_formatter(registry):
    _register(registry, "other")
    registry.register(
        "broken",
        lambda cfg: (_ for _ in ()).throw(RuntimeError("boom")),
        lambda c: None,
        strategy_class=MagicMock,
    )
    container = _Container()
    selector = container.get(FormatSelector)

    for name in (None, "", "a", "other", "nope", "broken"):
        a = _outcome(lambda: selector.select(name))
        b = _outcome(lambda: select_formatter(container, name))
        if a[0] == "ok":
            assert b[0] == "ok"
            assert (name in (None, "", "a")) == (a[1] is container.formatter)
            assert (a[1] is container.formatter) == (b[1] is container.formatter)
        else:
            assert a == b, name

    with pytest.raises(RequestValidationError, match="Unknown scheduler format 'nope'"):
        selector.select("nope")
    with pytest.raises(ApplicationError) as info:
        selector.select("broken")
    assert info.value.__cause__ is not None


def test_each_selector_builds_through_its_own_container(registry):
    _register(registry, "other")
    factory = MagicMock()
    factory.create_strategy.return_value = _strategy("other")
    one, two = _Container(factory=factory), _Container(factory=factory)

    one.get(FormatSelector).select("other")
    two.get(FormatSelector).select("other")

    assert [call.args[1] for call in factory.create_strategy.call_args_list] == [one, two]


def test_named_format_is_cached_until_invalidated(registry):
    builds: list[str] = []
    _register(registry, "other", builds)
    container = _Container()
    selector = container.get(FormatSelector)

    selector.select("other")
    selector.select("other")
    assert builds == ["other"]

    container.factory.invalidate()
    selector.select("other")
    assert builds == ["other", "other"]
