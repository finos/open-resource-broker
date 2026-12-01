"""CLI handler for ``orb mcp serve``.

The MCP SDK is imported only inside :meth:`McpServeHandlers.serve`, so building the
handler (and registering it) never loads the optional ``mcp`` extra.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from orb.infrastructure.logging.logger import get_logger

if TYPE_CHECKING:
    from orb.bootstrap import Application
    from orb.domain.base.ports.configuration_port import ConfigurationPort
    from orb.interface.format_selection import FormatSelector


class McpServeHandlers:
    """Serves the catalog MCP server over stdio or Streamable HTTP.

    Nothing is resolved at construction: the application, configuration and format
    selector arrive as providers, and ``orchestrators`` maps each MCP-exposed catalog
    key to a thunk, so a failure to resolve one surfaces where it always did.
    """

    def __init__(
        self,
        *,
        application_factory: Callable[[], Application],
        config_provider: Callable[[], ConfigurationPort],
        format_selector_provider: Callable[[], FormatSelector],
        orchestrators: Mapping[str, Callable[[], Any]],
    ) -> None:
        self._application_factory = application_factory
        self._config_provider = config_provider
        self._format_selector_provider = format_selector_provider
        self._orchestrators = orchestrators

    async def serve(self, args: Any) -> dict[str, Any]:
        """Start the MCP server over the requested transport.

        Bootstraps the application so every provider, handler and configuration is
        registered, then serves the catalog tools. The ``http`` transport blocks in a
        worker thread (uvicorn manages its own event loop) so it does not collide with
        the CLI's loop.
        """
        import asyncio

        from orb.interface.mcp import catalog_server

        logger = get_logger(__name__)

        transport = getattr(args, "transport", "stdio")
        if transport == "streamable-http":
            transport = "http"
        host = getattr(args, "host", "127.0.0.1")
        port = getattr(args, "port", 8000)
        path = getattr(args, "path", "/mcp")

        app = self._application_factory()
        if not await app.initialize():
            raise RuntimeError("Failed to initialize ORB application for MCP server")

        try:
            if transport == "http":
                # Reuse the REST server's auth configuration (server.auth) so the
                # Streamable HTTP transport is authenticated with the same strategy an
                # operator already configured for the REST API. Falls back to None
                # (treated as auth-disabled) if the configuration cannot be read.
                server_config = None
                try:
                    from orb.config.schemas.server_schema import ServerConfig

                    server_config = self._config_provider().get_typed(ServerConfig)  # pyright: ignore[reportCallIssue]  # the configuration adapter takes the config type alone
                except Exception as exc:  # noqa: BLE001 — fall back to auth-disabled semantics
                    logger.debug("MCP server config lookup skipped: %s", exc)

                logger.info("Starting MCP server over Streamable HTTP on %s:%s%s", host, port, path)
                await asyncio.get_running_loop().run_in_executor(
                    None,
                    catalog_server.run_streamable_http,
                    self._orchestrators,
                    self._format_selector_provider,
                    host,
                    port,
                    path,
                    server_config,
                )
                return {"message": f"MCP server stopped ({host}:{port}{path})"}
            logger.info("Starting MCP server over stdio")
            await catalog_server.run_stdio(self._orchestrators, self._format_selector_provider)
            return {"message": "MCP server stopped (stdio)"}
        finally:
            catalog_server._flush_telemetry()
