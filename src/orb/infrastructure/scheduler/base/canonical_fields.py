"""Neutral internal field names, one per machine concept.

Names follow the canonical machine field specification
(docs/root/architecture/canonical-machine-fields.md, "Canonical names").
"""

CANONICAL_FIELDS: dict[str, str] = {
    "machine_type": "machine_types",
    "image": "machine_image",
    "ssh_key": "machine_ssh_key",
    "boot_script": "machine_bootstrap",
    "disk_size": "machine_disk_size_gb",
    "subnets": "subnet_ids",
    "security_groups": "security_group_ids",
}


def machine_type_names(value: object) -> list[str]:
    """Return the machine type names held by a ``machine_types`` value.

    The canonical field arrives as a ``{name: weight}`` dict, a list of names or a
    single name; anything else, including an empty value, yields no names.
    """
    if isinstance(value, dict):
        return [str(name) for name in value]
    if isinstance(value, (list, tuple)):
        return [str(name) for name in value]
    if isinstance(value, str) and value:
        return [value]
    return []


def machine_types_from_hostfactory(hf_data: dict) -> dict:
    """Return ``{"machine_types": ...}`` for a HostFactory ``vmType``/``vmTypes`` row.

    A single ``vmType`` becomes ``{name: 1}``; ``vmTypes`` is passed through.
    """
    if "vmType" in hf_data:
        return {"machine_types": {hf_data["vmType"]: 1}}
    if "vmTypes" in hf_data:
        return {"machine_types": hf_data["vmTypes"]}
    return {}
