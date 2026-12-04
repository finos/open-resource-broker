"""The readiness helper tells a dead server apart from a slow one."""

import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "dev-tools" / "ci" / "wait_for_http.sh"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, timeout=30)


def test_exits_2_at_once_when_the_watched_process_died() -> None:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    start = time.monotonic()
    result = _run(f"http://127.0.0.1:{_free_port()}/", "20", str(proc.pid))
    assert result.returncode == 2
    assert "exited" in result.stderr
    assert time.monotonic() - start < 10


def test_exits_1_on_timeout_when_nothing_listens() -> None:
    result = _run(f"http://127.0.0.1:{_free_port()}/", "2")
    assert result.returncode == 1
    assert "not ready" in result.stderr


def test_exits_0_when_the_server_answers(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("ok")
    port = _free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        result = _run(f"http://127.0.0.1:{port}/", "15", str(server.pid))
        assert result.returncode == 0
    finally:
        server.terminate()
        server.wait()


def test_extra_curl_args_are_passed_through() -> None:
    result = _run("http://localhost/", "1", "", "--unix-socket", "/nonexistent.sock")
    assert result.returncode == 1


def test_usage_error_without_arguments() -> None:
    assert _run().returncode == 64


@pytest.mark.parametrize("script", ["export_openapi_spec.sh"])
def test_exporter_uses_the_helper(script: str) -> None:
    text = (SCRIPT.parents[1] / "release" / script).read_text()
    assert "wait_for_http.sh" in text
