"""Kubernetes provider defaults loader."""

from __future__ import annotations

from orb.domain.base.ports.provider_defaults_loader_port import ProviderDefaultsLoaderPort
from orb.providers.base.bundled_defaults import load_bundled_defaults


class KubernetesDefaultsLoader:
    """Loads defaults from the bundled ``k8s_defaults.json`` config file.

    Satisfies :class:`~orb.domain.base.ports.provider_defaults_loader_port.ProviderDefaultsLoaderPort`.
    """

    def load_defaults(self) -> dict:
        """Return Kubernetes provider defaults from the bundled ``k8s_defaults.json``.

        Returns:
            Raw configuration dictionary contributed by the Kubernetes provider.
            Returns an empty dict if the file cannot be read.
        """
        return load_bundled_defaults("orb.providers.k8s.config", "k8s_defaults.json")


assert isinstance(  # noqa: S101  # module-level protocol-conformance smoke check, also enforced statically by pyright
    KubernetesDefaultsLoader(), ProviderDefaultsLoaderPort
)
