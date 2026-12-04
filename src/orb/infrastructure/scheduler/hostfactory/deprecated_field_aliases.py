"""Canonical to deprecated template field aliases for the HostFactory seam."""

# Canonical internal name -> deprecated alias kept on the loaded-template
# seam dict for backward compatibility.
CANONICAL_TO_DEPRECATED_FIELDS: dict[str, str] = {
    "machine_image": "image_id",
    "max_machines": "max_instances",
    "machine_ssh_key": "key_name",
    "machine_bootstrap": "user_data",
    "machine_disk_size_gb": "root_device_volume_size",
    "machine_disk_type": "volume_type",
    "machine_role": "instance_profile",
    "machine_type": "instance_type",
}
