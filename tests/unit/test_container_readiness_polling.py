"""Container readiness checks poll; they do not sleep a fixed time first."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = [
    "dev-tools/container/container_build.sh",
    "dev-tools/testing/test-docker.sh",
    "tests/docker/test_container_integration.py",
    "tests/docker/test_dockerfile.py",
]
FIXED_SLEEP = re.compile(r"^\s*(?:time\.)?sleep[ (]\s*\d+", re.MULTILINE)


def test_no_fixed_sleep_before_a_health_probe():
    offenders = [f for f in FILES if FIXED_SLEEP.search((ROOT / f).read_text(encoding="utf-8"))]
    assert not offenders, f"poll for readiness instead of sleeping a fixed time: {offenders}"
