"""KubeSwift provider defaults loader."""

from __future__ import annotations

import json

from orb.domain.base.ports.provider_defaults_loader_port import ProviderDefaultsLoaderPort


class KubeSwiftDefaultsLoader:
    """Loads the bundled ``kubeswift_defaults.json`` (``ProviderDefaultsLoaderPort``)."""

    def load_defaults(self) -> dict:
        """Return the KubeSwift provider defaults, or ``{}`` if the file cannot be read."""
        try:
            from importlib.resources import files

            text = (
                files("orb.providers.kubeswift.config")
                .joinpath("kubeswift_defaults.json")
                .read_text(encoding="utf-8")
            )
            return json.loads(text)
        except Exception:
            # The defaults file is optional; callers proceed without it.
            return {}


assert isinstance(  # noqa: S101  # module-level protocol-conformance smoke check, also enforced statically by pyright
    KubeSwiftDefaultsLoader(), ProviderDefaultsLoaderPort
)
