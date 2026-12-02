"""AWS provider defaults loader."""

from __future__ import annotations

from orb.domain.base.ports.provider_defaults_loader_port import ProviderDefaultsLoaderPort
from orb.providers.base.bundled_defaults import load_bundled_defaults


class AWSDefaultsLoader:
    """Loads defaults from the bundled ``aws_defaults.json`` config file.

    Satisfies :class:`~orb.domain.base.ports.provider_defaults_loader_port.ProviderDefaultsLoaderPort`.
    """

    def load_defaults(self) -> dict:
        """Return AWS provider defaults from the bundled ``aws_defaults.json``.

        Returns:
            Raw configuration dictionary contributed by the AWS provider.
            Returns an empty dict if the file cannot be read.
        """
        return load_bundled_defaults("orb.providers.aws.config", "aws_defaults.json")


# Runtime check that AWSDefaultsLoader satisfies the protocol
assert isinstance(  # noqa: S101  # module-level protocol-conformance smoke check, also enforced statically by pyright
    AWSDefaultsLoader(), ProviderDefaultsLoaderPort
)
