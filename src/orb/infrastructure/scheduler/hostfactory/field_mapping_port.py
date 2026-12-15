"""Protocol defining per-provider field-mapping behaviour for the HostFactory scheduler."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class FieldMappingPort(Protocol):
    """Per-provider HostFactory field-mapping extension point.

    Implementations live under ``providers/<name>/scheduler/`` and are
    registered via ``FieldMappingRegistry`` during provider bootstrap.
    """

    def get_mappings(self) -> dict[str, str]:  # type: ignore[return]  # protocol stub: body intentionally empty
        """Return the provider-specific HF-field → internal-field name dict.

        The shared ``HostFactoryFieldMappings.MAPPINGS["generic"]`` table is
        always applied first; this method returns only the *additional*
        provider-specific entries that should be merged on top.
        """
        pass

    def apply_defaults(self, mapped: dict) -> dict:  # type: ignore[return]  # protocol stub: body intentionally empty
        """Apply provider-specific ``setdefault`` logic after field mapping.

        Args:
            mapped: The partially-mapped template dict (mutated in-place and
                    returned for convenience).

        Returns:
            The same dict with provider defaults applied.
        """
        pass

    def derive_attributes(self, machine_type: str | None) -> dict[str, list[str]] | None:
        """Build the HF ``attributes`` object for a given machine / instance type.

        Args:
            machine_type: Provider-specific instance/machine type string
                          (e.g. ``"t3.medium"`` for AWS EC2).

        Returns:
            A dict suitable for the HF ``attributes`` field, or ``None`` when
            the provider does not support cpu/ram attribute derivation.
        """
        pass

    def get_output_mappings(self) -> dict[str, str]:
        """Return internal → HF-field names emitted on output only.

        Use this for native internal fields that have no input mapping because
        input resolves to the canonical names.  Entries from the input tables win
        on conflict.  Adapters with nothing to add return an empty dict.
        """
        return {}

    def derive_native_names(self, mapped: dict) -> dict:
        """Fill the provider's native fields from the canonical ones.

        Values already present are never overwritten.  Adapters with no native
        names to derive return *mapped* unchanged.
        """
        return mapped
