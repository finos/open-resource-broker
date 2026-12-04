"""fleet_role lookup reads the declared config attributes of the provider config models."""

from types import SimpleNamespace

from orb.config.schemas.provider_strategy_schema import ProviderConfig, ProviderInstanceConfig
from orb.providers.aws.infrastructure.handlers.spot_fleet.handler import SpotFleetHandler


def _lookup(config_port, provider_name):
    stub = SimpleNamespace(config_port=config_port, _provider_name=provider_name)
    return SpotFleetHandler._fleet_role_from_provider_config(stub)  # type: ignore[arg-type]


def _instance(name, role):
    return ProviderInstanceConfig(name=name, type="aws", config={"fleet_role": role})


def test_role_from_named_instance():
    port = SimpleNamespace(get_provider_instance_config=lambda n: _instance(n, "role-a"))
    assert _lookup(port, "p1") == "role-a"


def test_role_from_lone_provider():
    cfg = ProviderConfig(providers=[_instance("p1", "role-b")])
    port = SimpleNamespace(get_provider_config=lambda: cfg)
    assert _lookup(port, None) == "role-b"


def test_no_role_when_several_providers():
    cfg = ProviderConfig(providers=[_instance("p1", "r1"), _instance("p2", "r2")])
    port = SimpleNamespace(get_provider_config=lambda: cfg)
    assert _lookup(port, None) is None


def test_no_role_when_provider_config_lacks_providers():
    port = SimpleNamespace(get_provider_config=lambda: SimpleNamespace())
    assert _lookup(port, None) is None


def test_no_role_when_instance_lacks_config():
    port = SimpleNamespace(get_provider_instance_config=lambda n: SimpleNamespace())
    assert _lookup(port, "p1") is None
