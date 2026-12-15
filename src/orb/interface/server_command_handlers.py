"""CLI handlers for the ``orb server`` lifecycle commands.

start    → daemonize (or ``--foreground``) the API + optional embedded UI
stop     → SIGTERM → wait → SIGKILL the running daemon's process group
status   → PID-file check plus a best-effort ``/health`` probe
restart  → stop + start
reload   → SIGHUP the daemon
logs     → tail the daemon's log file
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from orb.domain.base.exceptions import ConfigurationError, ValidationError
from orb.infrastructure.error.decorators import handle_interface_exceptions
from orb.infrastructure.logging.logger import get_logger
from orb.interface.server_loopback import _loopback_reload_request, _read_loopback_token
from orb.interface.server_urls import _announce_urls, _health_url, _server_urls

if TYPE_CHECKING:
    from orb.application.services.deadline_release_service import DeadlineReleaseService
    from orb.application.services.provisioning_orchestration_service import (
        ProvisioningOrchestrationService,
    )
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base.ports import ConfigLifecyclePort
    from orb.interface.format_selection import FormatSelector


def _resolve_lifecycle_paths(server_config: Any) -> tuple[str, str, str]:
    """Resolve (pid_file, log_file, working_dir) honouring config + platform_dirs.

    Config wins when set; otherwise we use ORB's platform_dirs helpers so
    PID and log files land under the same work/logs locations the rest of
    ORB writes to (e.g. respects ORB_WORK_DIR / ORB_LOG_DIR env vars).
    """
    from orb.config.platform_dirs import get_logs_location, get_work_location

    work_dir = server_config.working_dir or str(get_work_location())
    pid_file = server_config.pid_file or str(get_work_location() / "server" / "orb-server.pid")
    log_file = server_config.log_file or str(get_logs_location() / "orb-server.log")
    return pid_file, log_file, work_dir


def _ui_resolve_static_dir():
    """Thin wrapper around ``orb.ui.app._resolve_static_dir``.

    Importing lazily keeps the heavy Reflex/page graph out of the CLI process
    when the UI extras are not installed.  The wrapper lives in this module so
    tests can patch ``orb.interface.server_command_handlers._ui_resolve_static_dir``
    without having to import ``orb.ui.app`` (and its reflex/page side-effects).

    Raises:
        ValidationError: When the UI extras (reflex and the orb page graph) are
            not installed, giving the user an actionable install instruction
            rather than an opaque ``ModuleNotFoundError`` traceback.
    """
    try:
        from orb.ui.app import _resolve_static_dir
    except ImportError as exc:
        raise ValidationError(
            "UI extras are not installed — run: pip install 'orb-py[ui]'"
        ) from exc

    return _resolve_static_dir()


# Strong references to fire-and-forget background tasks so they are not
# garbage-collected mid-flight (asyncio only holds a weak reference to a Task).
_background_tasks: set[asyncio.Task[Any]] = set()


def _provision_admin_credential(server_config: Any) -> None:
    """Create the admin credential on first start and hand the password over in a file.

    The password goes to a mode 0600 file and only that file's path is shown, so it
    never reaches the terminal, the logs or the command result.
    """
    import sys

    from orb.infrastructure.auth.admin_credential import (
        ensure_admin_credential,
        password_handoff_path,
        write_password_handoff,
    )

    local_login = getattr(getattr(server_config, "auth", None), "local_login", None)
    generated = ensure_admin_credential(local_login) if local_login is not None else None
    if generated:
        write_password_handoff(generated)
        location = password_handoff_path()
        print(
            f"ORB local login: the generated admin password is in {location} (mode 0600).\n"
            "Read it, run `orb auth set-password`, then delete the file.",
            file=sys.stderr,
        )


class ServerHandlers:
    """The ``orb server`` lifecycle commands.

    Nothing is resolved at construction. Every collaborator arrives as a provider and is
    called where the command needs it: ``stop``, ``status`` and ``ui-export`` must not
    resolve what they never used, and a failure to resolve one must surface inside the
    command's own exception handling, in the same order as before.
    """

    def __init__(
        self,
        *,
        config_manager_provider: Callable[[], ConfigurationManager],
        config_provider: Callable[[], ConfigLifecyclePort],
        format_selector_provider: Callable[[], FormatSelector],
        recovery_provider: Callable[[], ProvisioningOrchestrationService],
        release_provider: Callable[[], DeadlineReleaseService | None],
        application_factory: Callable[[], Any],
    ) -> None:
        self._config_manager_provider = config_manager_provider
        self._config_provider = config_provider
        self._format_selector_provider = format_selector_provider
        self._recovery_provider = recovery_provider
        self._release_provider = release_provider
        self._application_factory = application_factory

    def _resolve_configs(self, args) -> tuple[Any, Any | None]:
        """Resolve ServerConfig + (optional) UIConfig, applying CLI overrides."""
        from orb.config.schemas.server_schema import ServerConfig

        logger = get_logger(__name__)

        # Resolve the concrete ConfigurationManager for typed config loads — its
        # get_typed_with_defaults(config_type) takes a single positional argument
        # (the type to hydrate), which is the correct call signature.
        # ConfigLifecyclePort.get_typed_with_defaults has a different signature
        # (key, expected_type, default) and must NOT be used for typed schema loads.
        cm = self._config_manager_provider()

        try:
            server_config = cm.get_typed_with_defaults(ServerConfig)
        except Exception as e:
            # Refuse to fall back to a default ServerConfig.  A silent fallback
            # would produce a server with no intentional auth posture (fail-open).
            # Surface the load failure so the operator can fix the configuration.
            raise ConfigurationError(
                f"ServerConfig could not be loaded: {e}. "
                "Fix the server configuration before starting the server."
            ) from e
        if server_config is None:
            raise ConfigurationError(
                "ServerConfig resolved to None from the configuration manager. "
                "Ensure the server section is present in the configuration file."
            )

        host = getattr(args, "host", None)
        port = getattr(args, "port", None)
        workers = getattr(args, "workers", None)
        log_level = getattr(args, "server_log_level", None)
        scheduler = getattr(args, "scheduler", None)

        if host:
            server_config.host = host
        if port:
            server_config.port = port
        if workers:
            server_config.workers = workers
        if log_level:
            server_config.log_level = log_level
        if scheduler:
            # override_scheduler_strategy lives on both ConfigurationManager and
            # ConfigLifecyclePort; use the port so the override propagates through the
            # same object the rest of the application resolves when it asks for
            # ConfigLifecyclePort. The selector is resolved after the override.
            self._config_provider().override_scheduler_strategy(scheduler)
            self._format_selector_provider().invalidate()

        ui_config = None
        try:
            from orb.config.schemas.ui_schema import UIConfig

            ui_config = cm.get_typed_with_defaults(UIConfig)
        except Exception as ui_e:
            logger.debug("UIConfig load failed, defaults used: %s", ui_e)

        return server_config, ui_config

    async def _initialize_application(self) -> None:
        """Initialise the DI container's providers — same as serve handler.

        Also starts provider daemon services (watch streams, startup reconcilers,
        orphan GC, etc). Only the REST/daemon path calls this — CLI commands
        explicitly skip it so they stay synchronous and don't issue per-command
        cluster sweeps.

        This runs on the awaited pre-serve path, so it is intentionally limited to
        genuine readiness dependencies (provider init + daemon services). The
        best-effort startup recovery sweep is NOT run here — it is scheduled as a
        post-serve background task by ``_build_runtime`` so it cannot gate API
        readiness. See ``_run_startup_recovery``.
        """
        logger = get_logger(__name__)
        orb_app = self._application_factory()
        if not await orb_app.initialize():
            logger.error("Failed to initialize application; providers may not be available")
            return
        if not await orb_app.start_daemon_services():
            logger.warning(
                "One or more provider daemon services failed to start; "
                "the REST API will continue with reduced functionality."
            )

    async def _run_startup_recovery(self) -> None:
        """Sweep active requests left stuck by a previous process, best-effort.

        Startup recovery: sweep active requests (acquiring / in_progress /
        partial_pending) that blew their deadline while a previous process was
        down or while their owning client stopped polling. Without this, such
        rows would stay active forever because the lazy per-poll deadline sweep
        never fires for an unpolled request.

        This is deliberately NOT awaited on the pre-serve init path: it is launched
        as a fire-and-forget background task *after* uvicorn is serving so the
        storage scan (which queries active requests and routes each through the
        state machine) cannot delay ``/health`` becoming ready. It is best-effort —
        any failure is logged, never fatal — and the actual sweep is offloaded to a
        worker thread so it never blocks the event loop.
        """
        logger = get_logger(__name__)
        try:
            recovery_service = self._recovery_provider()
            swept = await asyncio.to_thread(recovery_service.recover_stuck_acquiring_requests)
            if swept:
                logger.info("Startup recovery swept %d stuck active request(s) to terminal", swept)
        except Exception as recovery_exc:
            logger.warning("Startup active-request recovery scan failed: %s", recovery_exc)
        try:
            release_service = self._release_provider()
            if release_service is not None:
                started = await release_service.scan_and_enqueue()
                if started:
                    logger.info("Startup recovery started %d owed machine release(s)", started)
        except Exception as release_exc:
            logger.warning("Startup scan for owed machine releases failed: %s", release_exc)

    def _schedule_startup_recovery(self) -> asyncio.Task[Any]:
        """Schedule the best-effort startup recovery sweep as a background task.

        The task is created on the running loop but only executes once the serve
        coroutine below yields control (i.e. once uvicorn is actually serving), so
        the sweep runs *after* the server can answer ``/health`` rather than gating
        readiness on it. A strong reference is retained in ``_background_tasks`` so
        the task is not garbage-collected before it completes.
        """
        task = asyncio.create_task(self._run_startup_recovery())
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return task

    def _build_runtime(self, args):
        """Return a zero-arg coroutine factory that runs the server."""
        server_config, ui_config = self._resolve_configs(args)
        socket_path = getattr(args, "socket_path", None)
        reload_flag = getattr(args, "reload", False)
        log_level = getattr(args, "server_log_level", None)
        scheduler = getattr(args, "scheduler", None)
        api_only = getattr(args, "api_only", False)
        # Absolute and resolved now: the daemon chdir()s and the UI child runs in its
        # own directory, so a relative --config would no longer find its file.
        source_file = self._config_manager_provider().get_source_config_file()
        config_file = os.path.abspath(source_file) if source_file else None

        async def runtime() -> dict[str, Any]:
            from orb.interface.server_runtime import (
                run_api_foreground,
                run_embedded_foreground,
            )

            await self._initialize_application()

            # Schedule the best-effort startup recovery sweep as a fire-and-forget
            # background task. It is intentionally NOT awaited: creating the task
            # here means it only runs once the serve coroutine below yields control
            # (i.e. once uvicorn is actually serving), so the storage-scanning sweep
            # cannot delay ``/health`` becoming ready. A failure inside it is logged,
            # never fatal — see ``_run_startup_recovery``.
            self._schedule_startup_recovery()

            # --api-only forces split (API-only) mode regardless of config.
            if api_only:
                return await run_api_foreground(
                    server_config,
                    socket_path=socket_path,
                    reload=reload_flag,
                    log_level=log_level,
                    config_manager_provider=self._config_manager_provider,
                    format_selector_provider=self._format_selector_provider,
                )

            if ui_config and ui_config.enabled and ui_config.mode in ("embedded", "split", "dev"):
                return await run_embedded_foreground(
                    ui_config,
                    server_config=server_config,
                    scheduler=scheduler,
                    config_file=config_file,
                )

            return await run_api_foreground(
                server_config,
                socket_path=socket_path,
                reload=reload_flag,
                log_level=log_level,
                config_manager_provider=self._config_manager_provider,
                format_selector_provider=self._format_selector_provider,
            )

        return runtime, server_config, ui_config

    @handle_interface_exceptions(context="server_start", interface_type="cli")
    async def start(self, args) -> dict[str, Any]:
        """Start the server. Daemonized by default; ``--foreground`` to block."""
        import os

        from orb.interface import server_daemon as daemon_mod

        runtime, server_config, ui_config = self._build_runtime(args)
        pid_file, log_file, working_dir = _resolve_lifecycle_paths(server_config)
        _provision_admin_credential(server_config)
        foreground = getattr(args, "foreground", False)
        urls = _server_urls(
            server_config,
            ui_config,
            api_only=getattr(args, "api_only", False),
            socket_path=getattr(args, "socket_path", None),
        )

        if foreground:
            # Foreground mode runs inside the CLI's own event loop (orb.run.main
            # is dispatched via asyncio.run).  Routing through daemon_mod.start
            # in this path would nest a second asyncio.run, which RuntimeError's
            # and surfaces as exit_code=1 with no actual server having started.
            # Take the pid + token lock directly here and await the runtime.
            logger = get_logger(__name__)
            pid_path = daemon_mod._expand(str(pid_file))
            log_path = daemon_mod._expand(str(log_file))
            wd_path = daemon_mod._expand(str(working_dir))
            wd_path.mkdir(parents=True, exist_ok=True)
            lock_fd = daemon_mod._acquire_pid_lock(pid_path)
            try:
                daemon_mod._write_pid(lock_fd, os.getpid())
                try:
                    daemon_mod._write_token_file(pid_path)
                except OSError as exc:
                    logger.warning("loopback handshake file write failed: %s", exc)
                log_path.parent.mkdir(parents=True, exist_ok=True)
                _announce_urls(urls)
                result = await runtime()
                rc = int(result.get("exit_code", 0)) if isinstance(result, dict) else 0
            finally:
                pid_path.unlink(missing_ok=True)
                daemon_mod._cleanup_token_file(pid_path)
                os.close(lock_fd)
            return {"pid": os.getpid(), "status": "exited", "exit_code": rc, **urls}

        result = daemon_mod.start(
            pid_file=pid_file,
            log_file=log_file,
            working_dir=working_dir,
            runtime=runtime,
            foreground=foreground,
        )
        if result.get("status") == "started":
            _announce_urls(urls)
            return {**result, **urls}
        return result

    @handle_interface_exceptions(context="server_stop", interface_type="cli")
    async def stop(self, args) -> dict[str, Any]:
        """Stop the running daemon."""
        from orb.interface import server_daemon as daemon_mod

        server_config, _ = self._resolve_configs(args)
        pid_file, _log_file, _wd = _resolve_lifecycle_paths(server_config)
        timeout = getattr(args, "timeout", None) or server_config.stop_timeout_seconds
        return daemon_mod.stop(pid_file=pid_file, timeout=float(timeout))

    @handle_interface_exceptions(context="server_status", interface_type="cli")
    async def status(self, args) -> dict[str, Any]:
        """Show daemon status: pid, alive, /health probe."""
        from orb.interface import server_daemon as daemon_mod

        server_config, ui_config = self._resolve_configs(args)
        pid_file, _log_file, _wd = _resolve_lifecycle_paths(server_config)
        result = daemon_mod.status(
            pid_file=pid_file,
            health_url=_health_url(server_config, ui_config),
        )
        if result.get("running"):
            result.update(
                _server_urls(
                    server_config,
                    ui_config,
                    api_only=getattr(args, "api_only", False),
                    socket_path=getattr(args, "socket_path", None),
                )
            )
        return result

    @handle_interface_exceptions(context="server_restart", interface_type="cli")
    async def restart(self, args) -> dict[str, Any]:
        """Stop then start."""
        stop_res = await self.stop(args)
        start_res = await self.start(args)
        return {"stop": stop_res, "start": start_res}

    @handle_interface_exceptions(context="server_reload", interface_type="cli")
    async def reload(self, args) -> dict[str, Any]:
        """Reload server configuration without restarting the process.

        Embedded mode targets the Reflex backend (which owns the live DI
        container) over loopback IPC. API-only mode goes to the API
        process via the same loopback channel. SIGHUP is used as a
        fallback when the loopback peer is unreachable; the daemon's
        signal handler invokes ``ConfigurationManager.reload()``.

        The loopback IPC call is dispatched via ``asyncio.to_thread`` so the
        synchronous ``http.client`` socket I/O does not block the event loop.
        When a loopback-admin token file exists it is read and forwarded as the
        ``Authorization: Bearer`` header so the reload succeeds even when
        bearer-token auth is active on the server.
        """
        import asyncio as _asyncio

        from orb.interface import server_daemon as daemon_mod

        server_config, ui_config = self._resolve_configs(args)
        pid_file, _log_file, _wd = _resolve_lifecycle_paths(server_config)

        if ui_config and ui_config.enabled and ui_config.mode == "embedded":
            # Embedded mode: single uvicorn on server_config.port, API at /orb.
            host = server_config.host
            if host in ("0.0.0.0", "::"):  # noqa: S104  # translating the configured bind-all host into a loopback admin request target
                host = "127.0.0.1"
            port = server_config.port
            path = "/orb/api/v1/admin/reload-config"
        elif ui_config and ui_config.enabled and ui_config.mode == "dev":
            # Dev mode: Reflex backend process owns the DI container.
            host, port = "127.0.0.1", ui_config.backend_port
            path = "/orb/api/v1/admin/reload-config"
        else:
            host = server_config.host
            if host in ("0.0.0.0", "::"):  # noqa: S104  # translating the configured bind-all host into a loopback admin request target
                host = "127.0.0.1"
            port = server_config.port
            path = "/api/v1/admin/reload-config"

        # Read the loopback-admin token (if available) so the HTTP request carries
        # a valid Authorization header when bearer-token auth is enabled.
        token = _read_loopback_token(pid_file)

        try:
            return await _asyncio.to_thread(_loopback_reload_request, host, port, path, token)
        except (OSError, ValueError) as exc:
            return {
                "method": "sighup_fallback",
                "ipc_error": str(exc),
                **daemon_mod.reload(pid_file=pid_file),
            }

    @handle_interface_exceptions(context="server_logs", interface_type="cli")
    async def logs(self, args) -> dict[str, Any]:
        """Tail the daemon's log file (no follow yet)."""
        from orb.interface import server_daemon as daemon_mod

        server_config, _ = self._resolve_configs(args)
        _pid, log_file, _wd = _resolve_lifecycle_paths(server_config)
        lines = getattr(args, "lines", None) or 50
        return {
            "log_file": log_file,
            "tail": daemon_mod.tail_log(log_file=log_file, lines=int(lines)),
        }

    @handle_interface_exceptions(context="server_ui_export", interface_type="cli")
    async def ui_export(self, args) -> dict[str, Any]:
        """Copy the compiled SPA bundle to a local directory for CDN / static-host serving.

        Locates the bundle via ``orb.ui.app._resolve_static_dir()`` (single source
        of truth shared with the embedded server route) and copies it with
        ``shutil.copytree``.

        # ponytail: local dir only; users pipe to s3/gcs with their own tooling
        """
        import shutil
        from pathlib import Path

        dest_arg: str = getattr(args, "dest", None) or ""
        force: bool = getattr(args, "force", False)

        static_dir: Path | None = _ui_resolve_static_dir()
        if static_dir is None:
            raise ValidationError(
                "UI bundle not found — no compiled SPA is available. "
                "Install the UI extras and build the bundle: "
                "pip install 'orb-py[ui]' then run 'make ui-build'."
            )

        dest = Path(dest_arg).resolve()
        if dest.exists() and not dest.is_dir():
            raise ValidationError(
                f"Destination '{dest}' exists and is not a directory. "
                "Provide a path to a directory (existing or new)."
            )
        if dest.exists() and any(dest.iterdir()) and not force:
            raise ValidationError(
                f"Destination '{dest}' already exists and is not empty. Use --force to overwrite."
            )

        shutil.copytree(str(static_dir), str(dest), dirs_exist_ok=force)

        file_count = sum(1 for _ in dest.rglob("*") if _.is_file())
        return {
            "status": "ok",
            "dest": str(dest),
            "file_count": file_count,
            "message": f"SPA bundle exported to '{dest}' ({file_count} files).",
        }
