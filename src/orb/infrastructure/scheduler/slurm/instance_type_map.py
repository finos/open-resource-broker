"""Static CPU/memory to instance type lookup for slurm template generation."""

# CPU+Memory → instance type lookup (common t3/m5/c5 families)
INSTANCE_TYPE_MAP: list[tuple[int, int, str]] = [
    # (cpus, memory_mb, instance_type)
    (1, 512, "t3.nano"),
    (2, 1024, "t3.micro"),
    (2, 2048, "t3.small"),
    (2, 4096, "t3.medium"),
    (2, 8192, "t3.large"),
    (4, 16384, "t3.xlarge"),
    (8, 32768, "t3.2xlarge"),
    (2, 8192, "m5.large"),
    (4, 16384, "m5.xlarge"),
    (8, 32768, "m5.2xlarge"),
    (16, 65536, "m5.4xlarge"),
    (2, 4096, "c5.large"),
    (4, 8192, "c5.xlarge"),
    (8, 16384, "c5.2xlarge"),
    (16, 32768, "c5.4xlarge"),
]
