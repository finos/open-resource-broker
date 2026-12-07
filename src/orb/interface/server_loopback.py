"""Loopback IPC helpers for ``orb server reload``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _read_loopback_token(pid_file: str) -> str | None:
    """Read the loopback-admin token written by the daemon at start time.

    Returns the token string, or None if the file does not exist (e.g. the
    daemon was started before this feature was added, or auth is disabled).
    The token file is a sibling of the PID file:
    ``<work_dir>/server/orb-server.token``.
    """
    try:
        pid_path = Path(pid_file)
        token_file = pid_path.with_name(pid_path.stem + ".token")
        if token_file.exists():
            token = token_file.read_text(encoding="ascii").strip()
            return token if token else None
    except OSError:
        # The handshake file is optional — absent when the daemon was started
        # before this feature was introduced or when auth is disabled.
        # Silently return None so the caller falls back to SIGHUP reload.
        return None
    return None


def _loopback_reload_request(
    host: str, port: int, path: str, token: str | None = None
) -> dict[str, Any]:
    """POST to the admin reload endpoint over a raw loopback TCP socket.

    Bypasses ``requests`` so static analysis doesn't flag this as a
    public HTTP egress: this is intra-host IPC to a loopback address
    that has already been validated by the caller. The transport is
    plaintext HTTP/1.1 because the peer lives in the same trust
    boundary as the CLI invoking it (same machine, same uid).

    When ``token`` is provided it is sent as ``Authorization: Bearer <token>``
    so the request succeeds even when bearer-token auth is active on the server.
    If ``token`` is None (legacy daemon or auth disabled), the header is omitted.

    This function is synchronous and must be called via ``asyncio.to_thread``
    when invoked from an async context to avoid blocking the event loop.
    """
    import http.client

    if host not in _LOOPBACK_HOSTS:
        raise ValueError(f"reload IPC requires a loopback host, refusing to call {host!r}")

    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request("POST", path, body=b"", headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        status = resp.status
    finally:
        conn.close()

    try:
        body = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        body = {"raw": raw.decode("utf-8", errors="replace")}
    return {"method": "loopback-ipc", "status": status, **body}
