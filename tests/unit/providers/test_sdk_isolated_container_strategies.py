"""A strategy built for an isolated (SDK-style) container never builds the singleton container."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from orb.application.services.provider_registry_service import ProviderRegistryService
from orb.config.managers.configuration_manager import ConfigurationManager
from orb.infrastructure.di.container import create_container, is_container_ready

_AWS_SDK = {
    "provider": {
        "providers": [
            {
                "name": "aws-sdk",
                "type": "aws",
                "enabled": True,
                "config": {"region": "us-east-1", "profile": "default"},
            }
        ]
    }
}


@pytest.mark.unit
def test_aws_strategy_for_an_isolated_container_does_not_build_the_singleton():
    from orb.providers.aws.registration import create_aws_strategy

    container = create_container(config_manager=ConfigurationManager(config_dict=_AWS_SDK))
    container.get(ProviderRegistryService)  # wires the provider registry
    with patch(
        "orb.providers.aws.strategy.aws_provider_strategy.AWSProviderStrategy.initialize",
        return_value=True,
    ):
        strategy = create_aws_strategy({"region": "us-east-1", "profile": "default"})

    assert not is_container_ready()
    names = [p.name for p in strategy._config_port.get_provider_config().get_active_providers()]
    assert names == ["aws-sdk"]
