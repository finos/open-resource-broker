"""Guard for handlers whose sections port is injected after construction."""

from typing import Optional

from orb.domain.base.ports.config_sections_port import ConfigSectionsPort
from orb.providers.aws.exceptions.aws_exceptions import AWSConfigurationError


def require_config_sections(port: Optional[ConfigSectionsPort], caller: str) -> ConfigSectionsPort:
    """Return the sections port, raising when it was not injected before *caller* ran."""
    if port is None:
        raise AWSConfigurationError(
            f"config_sections_port must be injected before calling {caller}"
        )
    return port
