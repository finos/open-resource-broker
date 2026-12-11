"""An in-memory admin credential must reach the processes that serve login.

Run against real child processes: a unit test of the holder would pass even when
the child could never see it.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from orb.config.schemas.server_schema import LocalLoginConfig
from orb.infrastructure.auth import admin_credential as cred
from orb.interface.server_runtime import _child_env

pytestmark = pytest.mark.integration

CHILD = textwrap.dedent(
    """
    import sys
    from orb.infrastructure.auth import admin_credential as c

    credential = c.load_credential()
    password = sys.stdin.read()
    print("ok" if credential and c.verify_password(password, credential.password_hash) else "no")
    """
)

SPAWNING_CHILD = textwrap.dedent(
    """
    import multiprocessing
    import sys


    def check(password, queue):
        from orb.infrastructure.auth import admin_credential as c

        credential = c.load_credential()
        queue.put(bool(credential and c.verify_password(password, credential.password_hash)))


    if __name__ == "__main__":
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        worker = context.Process(target=check, args=(sys.stdin.read(), queue))
        worker.start()
        print("ok" if queue.get(timeout=60) else "no")
        worker.join()
    """
)


LOGIN_CHILD = textwrap.dedent(
    """
    import sys
    from fastapi.testclient import TestClient
    from orb.api.server import create_fastapi_app
    from orb.config.schemas.server_schema import AuthConfig, ServerConfig

    auth = AuthConfig.model_validate(
        {
            "enabled": True,
            "strategy": "api_key",
            "api_key": {"keys": []},
            "local_login": {"enabled": True, "persist_credential": False},
        }
    )
    config = ServerConfig.model_validate(
        {"enabled": True, "auth": auth, "rate_limiting": {"enabled": False}}
    )
    try:
        app = create_fastapi_app(config)
    except Exception:
        print("no")
        raise SystemExit(0)
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={"password": sys.stdin.read()})
    print("ok" if response.status_code == 200 else "no")
    """
)


@pytest.fixture
def parent(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.setenv("ORB_CONFIG_DIR", str(config_dir))
    monkeypatch.delenv(cred.HANDOFF_ENV, raising=False)
    cred._holder = None
    yield config_dir
    cred._holder = None


def _run(script: str, env: dict[str, str], password: str, directory: Path) -> str:
    script_path = directory / "child_script.py"
    script_path.write_text(script)
    completed = subprocess.run(  # noqa: S603
        [sys.executable, str(script_path)],
        env=env,
        input=password,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=directory,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout.strip()


def _without_handoff(env: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in env.items() if k != cred.HANDOFF_ENV}


def test_child_process_can_use_a_credential_that_was_never_written(parent, tmp_path):
    login = LocalLoginConfig.model_validate({"enabled": True, "persist_credential": False})
    password = cred.ensure_admin_credential(login)
    assert password
    env = _child_env(None, None)
    work = tmp_path / "work"
    work.mkdir()

    assert password not in "".join(f"{k}={v}" for k, v in env.items())
    assert _run(CHILD, env, password, work) == "ok"
    assert _run(CHILD, _without_handoff(env), password, work) == "no"
    assert list(parent.iterdir()) == []


def test_spawned_worker_inherits_the_handoff(parent, tmp_path):
    login = LocalLoginConfig.model_validate({"enabled": True, "persist_credential": False})
    password = cred.ensure_admin_credential(login)
    work = tmp_path / "work"
    work.mkdir()

    assert _run(SPAWNING_CHILD, _child_env(None, None), password or "", work) == "ok"


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_read_only_config_directory_behaves_the_same(parent, tmp_path):
    parent.chmod(0o500)
    try:
        password = cred.ensure_admin_credential(LocalLoginConfig.model_validate({"enabled": True}))
        env = _child_env(None, None)
        work = tmp_path / "work"
        work.mkdir()

        assert _run(CHILD, env, password or "", work) == "ok"
        assert _run(CHILD, _without_handoff(env), password or "", work) == "no"
    finally:
        parent.chmod(0o700)


def test_server_process_logs_in_with_an_in_memory_credential(parent, tmp_path):
    login = LocalLoginConfig.model_validate({"enabled": True, "persist_credential": False})
    password = cred.ensure_admin_credential(login)
    env = _child_env(None, None)
    work = tmp_path / "work"
    work.mkdir()

    assert _run(LOGIN_CHILD, env, password or "", work) == "ok"
    assert _run(LOGIN_CHILD, _without_handoff(env), password or "", work) == "no"
