"""Poll a container until it answers, stopping early if it exits."""

import subprocess
import time
from collections.abc import Callable


def container_running(container_id: str) -> bool:
    result = subprocess.run(
        ["docker", "ps", "-q", "-f", f"id={container_id}"],
        check=False,
        capture_output=True,
        text=True,
    )
    return bool(result.stdout.strip())


def wait_until_ready(container_id: str, probe: Callable[[], bool], timeout: float = 60) -> bool:
    """Return True once probe() succeeds; False if the container exits or time runs out."""
    delay = 0.2
    deadline = time.monotonic() + timeout
    while True:
        if probe():
            return True
        if not container_running(container_id) or time.monotonic() >= deadline:
            return False
        time.sleep(delay)
        delay = min(delay * 2, 2)
