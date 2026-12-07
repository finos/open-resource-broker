"""Resolve the configuration ports the AWS strategy needs from the DI container."""

from typing import Any, NamedTuple


class AWSConfigPorts(NamedTuple):
    """Configuration ports resolved together; each is None when unavailable."""

    provider_config: Any = None
    sections: Any = None
    paths: Any = None
    value: Any = None


def resolve_aws_config_ports(logger: Any) -> AWSConfigPorts:
    """Resolve the config ports from the container, logging at debug on failure."""
    try:
        from orb.domain.base.ports import (
            ConfigPathsPort,
            ConfigSectionsPort,
            ConfigValuePort,
            ProviderConfigPort,
        )
        from orb.infrastructure.di.container import get_container

        container = get_container()
        return AWSConfigPorts(
            container.get(ProviderConfigPort),
            container.get(ConfigSectionsPort),
            container.get(ConfigPathsPort),
            container.get(ConfigValuePort),
        )
    except Exception as e:
        logger.debug("Could not get config port from DI container: %s", e)
        return AWSConfigPorts()
