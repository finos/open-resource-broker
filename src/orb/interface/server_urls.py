"""URL helpers for the ``orb server`` lifecycle commands."""

from __future__ import annotations

from typing import Any


def _health_url(server_config: Any, ui_config: Any | None) -> str:
    """Build the URL to probe for ``status``.

    ``embedded`` mode: FastAPI is mounted at ``/orb`` on ``server_config.port``
    (single uvicorn, no Reflex), so the health endpoint is ``/orb/health``.

    ``dev`` mode (legacy Reflex path): FastAPI lives at ``/orb`` on the Reflex
    backend port, so the health endpoint is ``/orb/health`` on
    ``ui_config.backend_port``.

    All other cases (``split``, API-only, no UI config): the standard
    ``/health`` at the root on ``server_config.port``.
    """
    if ui_config and ui_config.enabled:
        if ui_config.mode == "embedded":
            host = server_config.host
            if host in ("0.0.0.0", "::"):  # noqa: S104  # translating the configured bind-all host into a loopback health-check URL
                host = "127.0.0.1"
            return f"http://{host}:{server_config.port}/orb/health"
        if ui_config.mode == "dev":
            return f"http://127.0.0.1:{ui_config.backend_port}/orb/health"
    host = server_config.host
    if host in ("0.0.0.0", "::"):  # noqa: S104  # translating the configured bind-all host into a loopback health-check URL
        host = "127.0.0.1"
    return f"http://{host}:{server_config.port}/health"


_WILDCARD_HOSTS = {"0.0.0.0": "127.0.0.1", "::": "localhost"}  # noqa: S104  # maps bind-all hosts to a connectable address for display


def _url_host(host: str) -> str:
    """Format *host* for a URL a user can open.

    Bind-all addresses are not connectable, so they are shown as loopback; IPv6
    literals are bracketed.
    """
    host = _WILDCARD_HOSTS.get(host, host)
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def _server_urls(
    server_config: Any,
    ui_config: Any | None,
    *,
    api_only: bool = False,
    socket_path: str | None = None,
) -> dict[str, str]:
    """Return the URLs the server listens on, keyed ``api_url`` and ``ui_url``.

    Mirrors the mode selection in ``_build_runtime``: ``--api-only`` and a
    disabled UI serve the API at the root of ``server_config.port``;
    ``embedded`` serves the API at ``/orb`` and the UI at the root of the same
    port; ``split`` serves the API on ``server_config.port`` and the UI on
    ``ui_config.backend_port``; ``dev`` serves the API at ``/orb`` on
    ``ui_config.backend_port`` and the UI on ``ui_config.frontend_port``.
    """
    host = _url_host(str(server_config.host))
    base = f"http://{host}:{server_config.port}"
    urls: dict[str, str] = {}
    if socket_path:
        urls["api_url"] = f"unix:{socket_path}"
        return urls
    if api_only or not (ui_config and ui_config.enabled):
        urls["api_url"] = base
    elif ui_config.mode == "embedded":
        urls["api_url"] = f"{base}/orb"
        urls["ui_url"] = f"{base}/"
    elif ui_config.mode == "split":
        urls["api_url"] = base
        urls["ui_url"] = f"http://{host}:{ui_config.backend_port}/"
    else:  # dev
        urls["api_url"] = f"http://{host}:{ui_config.backend_port}/orb"
        urls["ui_url"] = f"http://{host}:{ui_config.frontend_port}/"
    return urls


def _announce_urls(urls: dict[str, str]) -> None:
    """Print where the server is listening, on stderr so JSON output stays clean."""
    import sys

    print(f"ORB API listening on {urls['api_url']}", file=sys.stderr, flush=True)
    if "ui_url" in urls:
        print(f"ORB UI available at {urls['ui_url']}", file=sys.stderr, flush=True)
