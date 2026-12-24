"""Lookup of authored OCI launch options before template defaults are merged."""

from typing import Any


def authored_launch_option(row: dict[str, Any], *names: str) -> Any:
    """Use the mapper's source and alias precedence before defaults are merged."""
    provider_config = row.get("provider_config")
    configuration = row.get("configuration")
    metadata = row.get("metadata")
    combined = {
        **(provider_config if isinstance(provider_config, dict) else {}),
        **(configuration if isinstance(configuration, dict) else {}),
    }
    for source in (row, combined, metadata if isinstance(metadata, dict) else {}):
        for name in names:
            if source.get(name) is not None:
                return source[name]
    return None


def placement_options(row: dict[str, Any]) -> dict[str, str]:
    """Select authored placement fields, preserving the reservation opt-out."""
    selected = {}
    for key, alias in (
        ("fault_domain", "faultDomain"),
        ("capacity_reservation_id", "capacityReservationId"),
    ):
        value = authored_launch_option(row, key, alias)
        if value is None:
            continue
        if not isinstance(value, str) or (
            not value.strip() and not (key == "capacity_reservation_id" and value == "")
        ):
            raise ValueError(f"Invalid OCI {key}: expected a placement identifier")
        selected[key] = value
    return selected
