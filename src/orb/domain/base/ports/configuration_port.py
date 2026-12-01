"""Configuration port for domain layer."""

import warnings
from typing import Any

from .config_lifecycle_port import ConfigLifecyclePort
from .config_paths_port import ConfigPathsPort
from .config_sections_port import ConfigSectionsPort
from .config_value_port import ConfigValuePort
from .provider_config_port import ProviderConfigPort


class ConfigurationPort(
    ProviderConfigPort,
    ConfigSectionsPort,
    ConfigPathsPort,
    ConfigValuePort,
    ConfigLifecyclePort,
):
    """Deprecated composite of the focused configuration ports.

    Depend on ProviderConfigPort, ConfigSectionsPort, ConfigPathsPort,
    ConfigValuePort or ConfigLifecyclePort instead. Subclassing this class from
    outside ORB emits a DeprecationWarning.
    """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.__module__.startswith("orb."):
            return
        warnings.warn(
            "ConfigurationPort is deprecated and will be removed in a future minor release. "
            "Subclass or depend on ProviderConfigPort, ConfigSectionsPort, ConfigPathsPort, "
            "ConfigValuePort and ConfigLifecyclePort instead.",
            DeprecationWarning,
            stacklevel=3,  # skip ABCMeta.__new__ so the warning points at the class statement
        )
