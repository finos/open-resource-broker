"""AWSProviderStrategy.register_handler: plugin handler extension point.

Uses the real strategy, handler factory and handler registry with a mocked
AWS client; only the plugin handler classes are stubs.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from orb.providers.aws.configuration.config import AWSProviderConfig
from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy
from orb.providers.base.strategy import ProviderOperation, ProviderOperationType
from tests.providers.aws.outcome_helpers import outcome_for_test

KEY = "PluginFleet"


class StubHandler:
    """Takes exactly the kwargs the factory passes to every handler."""

    def __init__(
        self,
        aws_client,
        logger,
        aws_ops,
        launch_template_manager,
        machine_adapter,
        config_port,
        provider_name,
        config_sections_port,
    ):
        self.provider_name = provider_name

    def check_hosts_status(self, request):
        return outcome_for_test(
            SimpleNamespace(instances=[{"instance_id": "i-plugin"}], fulfilment=MagicMock())
        )


class OtherHandler(StubHandler):
    pass


class RaisingHandler:
    def __init__(self, **kwargs):
        raise RuntimeError("boom")


def _strategy(**kw) -> AWSProviderStrategy:
    return AWSProviderStrategy(
        config=AWSProviderConfig(region="us-east-1"),  # type: ignore[call-arg]
        logger=MagicMock(),
        aws_client_resolver=MagicMock,
        provider_name="aws-test",
        **kw,
    )


def _describe(strategy, provider_api):
    op = ProviderOperation(
        operation_type=ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
        parameters={"resource_ids": ["r-1"], "provider_api": provider_api},
    )
    return asyncio.run(strategy._handle_describe_resource_instances(op))


def test_registered_key_is_served_by_get_handler():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    handler = s.get_handler(KEY)
    assert isinstance(handler, StubHandler)
    assert handler.provider_name == "aws-test"
    assert s.get_handler(KEY) is handler


def test_registration_after_registry_exists_is_served():
    s = _strategy()
    assert s.get_handler("RunInstances") is not None  # builds factory + registry
    s.register_handler(KEY, StubHandler)
    assert isinstance(s.get_handler(KEY), StubHandler)


def test_same_class_is_idempotent():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    s.register_handler(KEY, StubHandler)
    assert s._extra_handler_classes == {KEY: StubHandler}


def test_different_class_conflicts():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    with pytest.raises(ValueError, match="already registered"):
        s.register_handler(KEY, OtherHandler)
    assert s._extra_handler_classes == {KEY: StubHandler}


@pytest.mark.parametrize(
    "key", ["EC2Fleet", "SpotFleet", "ASG", "RunInstances", "MicroVM", "asg", "AutoScalingGroup"]
)
def test_built_in_keys_and_aliases_are_rejected(key):
    with pytest.raises(ValueError, match="built-in"):
        _strategy().register_handler(key, StubHandler)


@pytest.mark.parametrize("key", ["", None, 5])
def test_empty_or_non_string_key_is_rejected(key):
    with pytest.raises(ValueError, match="non-empty string"):
        _strategy().register_handler(key, StubHandler)  # type: ignore[arg-type]


def test_registrations_are_per_instance():
    a, b = _strategy(), _strategy()
    a.register_handler(KEY, StubHandler)
    assert b.get_handler(KEY) is None


def test_unregister_drops_cached_instance_so_reload_takes_effect():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    old = s.get_handler(KEY)
    s.unregister_handler(KEY)
    assert s.get_handler(KEY) is None
    s.register_handler(KEY, OtherHandler)
    new = s.get_handler(KEY)
    assert isinstance(new, OtherHandler) and new is not old
    s.unregister_handler("never-registered")  # no-op


def test_plugin_key_is_not_gated_but_disabled_built_in_still_is():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    registry = s._get_handler_registry()
    registry.get_effective_handler_configs = lambda: {"RunInstances": {"enabled": True}}  # type: ignore[method-assign]
    assert isinstance(s.get_handler(KEY), StubHandler)
    assert s.get_handler("EC2Fleet") is None


def test_plugin_key_is_not_advertised_or_provisioned():
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    assert KEY not in s.get_supported_apis()
    assert KEY not in s._get_handler_registry().get_available_handlers()


def test_describe_resource_instances_uses_plugin_handler():
    # Seam test: AWS templates cannot carry a plugin key (provider_api is a
    # ProviderApi enum); the key arrives via the raw operation parameter.
    s = _strategy()
    s.register_handler(KEY, StubHandler)
    result = _describe(s, KEY)
    assert result.success
    assert result.data["instances"] == [{"instance_id": "i-plugin"}]
    assert result.metadata["provider_api"] == KEY


def test_raising_plugin_constructor_falls_back_to_run_instances():
    s = _strategy()
    s.register_handler(KEY, RaisingHandler)
    assert s.get_handler(KEY) is None
    s._get_handler_registry()._handler_cache["RunInstances"] = StubHandler(
        *[None] * 6, provider_name="fallback", config_sections_port=None
    )
    result = _describe(s, KEY)
    assert result.success
    s._logger.warning.assert_any_call("Handler for %s not found, using RunInstances fallback", KEY)  # type: ignore[attr-defined]


def test_unknown_key_still_falls_back_and_invalid_type_still_errors():
    s = _strategy()
    assert s.get_handler("Nope") is None
    factory = s._get_handler_registry()._handler_factory
    from orb.providers.aws.exceptions.aws_exceptions import AWSValidationError

    with pytest.raises(AWSValidationError, match="Invalid AWS handler type: Nope"):
        factory.create_handler("Nope")
