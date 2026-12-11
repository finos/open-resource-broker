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
