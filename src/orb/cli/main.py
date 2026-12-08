"""
Main CLI entry point.

This module provides the main() entry point and re-exports parse_args
and execute_command for backward compatibility.

Argument parsing logic: cli.args
Command routing logic:   cli.router
"""

import asyncio
import logging
import sys
from typing import Any

# Re-export for backward compatibility
from orb.cli.args import parse_args
from orb.cli.console import print_error, print_success, print_warning
from orb.cli.router import execute_command
from orb.infrastructure.di.container import get_container, is_container_ready
from orb.infrastructure.logging.logger import get_logger

__all__ = ["main", "parse_args", "execute_command"]


def _flush_telemetry() -> None:
    """Flush OTel providers on CLI exit.

    Short-lived CLI commands exit before the PeriodicExportingMetricReader
    interval fires, silently discarding all recorded metrics.  Calling
    shutdown_telemetry() force-flushes all readers synchronously so that
    metrics survive the process exit.

    This is a no-op when telemetry is disabled or the SDK is absent.
    """
    try:
        from orb.bootstrap.telemetry import shutdown_telemetry

        shutdown_telemetry()
    except Exception:  # Telemetry flush must never abort the CLI exit path.
        get_logger(__name__).debug("Telemetry flush failed on exit", exc_info=True)


async def _drain_events() -> None:
    """Wait for in-flight domain event deliveries before the command returns.

    Event forwarding to the bus is scheduled on the running loop; without this
    the loop closes first and the last (usually terminal) events are cancelled.
    """
    try:
        from orb.domain.base.ports import EventPublisherPort

        publisher = get_container().get_optional(EventPublisherPort)
        drain = getattr(publisher, "drain", None)
        if drain is not None:
            await drain()
    except Exception as e:
        get_logger(__name__).debug("Event drain skipped: %s", e)


# How long a one-shot command waits for a machine release it started. A release
# that cannot finish keeps its mark and is retried by the next run.
_RELEASE_DRAIN_SECONDS = 60.0


async def _drain_releases() -> None:
    """Give releases started by this command a bounded time to finish before exit."""
    try:
        from orb.application.services.deadline_release_service import DeadlineReleaseService

        # Only a command that already built the service can have started releases.
        service = DeadlineReleaseService.active()
        if service is not None:
            await service.drain(_RELEASE_DRAIN_SECONDS)
    except Exception as e:
        get_logger(__name__).debug("Release drain skipped: %s", e)


async def _show_resource_help(resource):
    """Show help for a resource when no action is provided."""
    import subprocess

    subprocess.run([sys.executable, "-m", "orb", resource, "--help"], check=False)  # noqa: S603  # fixed argv, check=False
    return {"success": True, "message": f"Showed help for {resource}"}


def _apply_log_level_flag(args: Any) -> None:
    """Set the root log level only when --log-level was given explicitly.

    Without the flag the level from configuration or ORB_LOG_LEVEL applies.
    """
    level = getattr(args, "log_level", None)
    if level:
        logging.getLogger().setLevel(getattr(logging, level.upper()))


def _start_update_check(args: Any) -> Any:
    """Start the opt-in update lookup; never raises."""
    try:
        from orb import _package
        from orb.cli.update_check import start
        from orb.domain.base.ports import ConfigLifecyclePort
        from orb.domain.base.ports.logging_port import LoggingPort

        container = get_container()
        return start(
            args,
            container.get(ConfigLifecyclePort),
            _package.__version__,
            container.get(LoggingPort),
        )
    except Exception as e:
        get_logger(__name__).debug("Update check skipped: %s", type(e).__name__)
        return None


def _seed_config_manager(args: Any) -> Any:
    """Make the run's ConfigurationManager the container's source (see bootstrap)."""
    from orb.bootstrap import seed_config_manager

    if args.resource == "init":
        return seed_config_manager(empty=True)
    return seed_config_manager(args.config) if getattr(args, "config", None) else None


async def main() -> None:
    """Serve as main CLI entry point."""
    try:
        if len(sys.argv) == 1:
            sys.argv.append("--help")

        try:
            args, resource_parsers = parse_args()
        except SystemExit as e:
            if e.code == 2 and len(sys.argv) >= 2:
                resource_name = sys.argv[1]
                if resource_name in [
                    "templates",
                    "machines",
                    "requests",
                    "system",
                    "config",
                    "providers",
                    "storage",
                    "scheduler",
                ]:
                    original_argv = sys.argv[:]
                    sys.argv = [sys.argv[0], resource_name, "--help"]
                    try:
                        parse_args()
                    except SystemExit as help_exit:
                        sys.argv = original_argv
                        if help_exit.code == 0:
                            sys.exit(0)
                    sys.argv = original_argv
            raise

        # One manager for the whole run: seeded into the container before it is
        # built, handed to Application, and the one --scheduler overrides. `init`
        # gets an empty in-memory one so building the container never reads a
        # config file the command exists to replace.
        config_manager = _seed_config_manager(args)

        # Setup environment after arg parse — skip for init (it calls get_config_location() directly)
        # and skip for k8s-legacy (handled entirely by the legacy package itself)
        if args.resource not in ("init", "k8s-legacy"):
            from orb._environment import setup_environment

            setup_environment()

        # Handle completion generation
        if args.completion:
            from orb.cli.completion import generate_bash_completion, generate_zsh_completion

            if args.completion == "bash":
                print(generate_bash_completion())
            elif args.completion == "zsh":
                print(generate_zsh_completion())
            return

        _apply_log_level_flag(args)
        logger = get_logger(__name__)

        # Handle help display early - no need for app initialization
        if (
            hasattr(args, "action")
            and args.action is None
            and args.resource
            in [
                "templates",
                "template",
                "machines",
                "machine",
                "requests",
                "request",
                "providers",
                "provider",
                "infrastructure",
                "infra",
            ]
        ):
            resource_map = {
                "template": "templates",
                "machine": "machines",
                "request": "requests",
                "provider": "providers",
                "infra": "infrastructure",
            }
            help_resource = resource_map.get(args.resource, args.resource)
            if help_resource in resource_parsers:
                resource_parsers[help_resource].print_help()
                sys.exit(0)

        # Apply global overrides BEFORE any command execution
        scheduler_override_active = False
        if hasattr(args, "scheduler") and args.scheduler:
            try:
                from orb.domain.base.ports import ConfigLifecyclePort
                from orb.interface.format_selection import FormatSelector

                # With a seeded manager nothing is built yet, so a broken --config still
                # fails validation before any container exists; a container that is
                # already built needs its cached format selection dropped.
                container = (
                    get_container() if config_manager is None or is_container_ready() else None
                )
                if config_manager is not None:
                    config = config_manager
                elif container is not None:
                    config = container.get(ConfigLifecyclePort)
                else:
                    raise RuntimeError("DI container unavailable for --scheduler override")
                config.override_scheduler_strategy(args.scheduler)
                if container is not None:
                    container.get(FormatSelector).invalidate()
                scheduler_override_active = True
            except Exception as e:
                logger.warning("Failed to override scheduler strategy: %s", e, exc_info=True)

        # Provider filter (--provider-name / --provider-type) is NOT stashed on
        # container state.  It flows request-scoped through the query/command
        # DTOs: interface handlers read args.provider_name / args.provider_type
        # and pass them into the DTO, orchestrators forward them into
        # select_active_provider(provider_name=..., provider_type=...).  This is
        # the single, thread-safe conduit — see ConfigLifecyclePort (no override
        # methods) and the orchestration DTOs.

        # Skip application initialization for init command
        if args.resource == "init":
            from orb.cli.handler_wiring import register_init_handlers
            from orb.cli.registry import bind
            from orb.interface.init_command_handler import InitHandlers

            handle_init = bind(InitHandlers, "handle", group=register_init_handlers)
            # Build the container before dispatch so a container that cannot be built
            # surfaces here, as it always did.
            get_container()
            result = await handle_init(args)
            sys.exit(result)

        # mcp validate: offline catalog check — no config file or Application
        # bootstrap required, so it stays CI-friendly.
        if args.resource == "mcp" and args.action == "validate":
            from orb.cli.formatters import format_output
            from orb.interface.mcp.catalog_server import handle_mcp_validate

            response = await handle_mcp_validate(args)
            # The validation summary is a structured object, not tabular rows, so
            # render it as json/yaml; table/list have no meaningful shape here and
            # fall back to json rather than crashing on a non-row payload.
            output_format = getattr(args, "format", "json")
            if output_format not in ("json", "yaml"):
                output_format = "json"
            print(format_output(response.data, output_format))
            sys.exit(response.exit_code)

        # providers scaffold writes files only: no config file or Application bootstrap.
        if args.resource in ("providers", "provider") and args.action == "scaffold":
            from orb.cli.formatters import format_output
            from orb.interface.provider_scaffold_handler import handle_provider_scaffold

            result = await handle_provider_scaffold(args)
            sys.stdout.write(format_output(result, "json") + "\n")
            sys.exit(result.get("exit_code", 0))

        # k8s-legacy: bypass application init, delegate straight to legacy click groups.
        # handle_k8s_legacy() always calls sys.exit() and never returns.
        if args.resource == "k8s-legacy":
            from orb.interface.cli.k8s_legacy import handle_k8s_legacy

            handle_k8s_legacy(args)
            # unreachable — handle_k8s_legacy always exits
            sys.exit(0)  # pragma: no cover

        if args.resource in ["templates", "template"] and args.action == "generate":
            from orb.cli.handler_wiring import register_template_handlers
            from orb.cli.registry import bind
            from orb.interface.templates_generate_handler import TemplatesGenerateHandler

            handle_templates_generate = bind(
                TemplatesGenerateHandler, "handle", group=register_template_handlers
            )
            # Build the container before the guarded dispatch so a container that cannot
            # be built is reported once by the outer handler, as it always was.
            get_container()
            try:
                result = await handle_templates_generate(args)
                if result.get("status") == "success":
                    sys.exit(0)
                else:
                    print_error(f"Error: {result.get('message')}")
                    sys.exit(1)
            except Exception:
                import traceback

                traceback.print_exc()
                sys.exit(1)

        # All other commands need full Application initialization
        try:
            from orb.bootstrap import Application

            app = Application(args.config, skip_validation=False, config_manager=config_manager)
            dry_run = getattr(args, "dry_run", False)
            if not await app.initialize(dry_run=dry_run):
                raise RuntimeError("Failed to initialize application")
            # Application.initialize() re-applies logging configuration from
            # the config file (setup_logging), which would discard an
            # explicit --log-level. Reapply it so the flag wins.
            _apply_log_level_flag(args)
        except Exception as e:
            logger.error("Failed to initialize application: %s", e, exc_info=True)
            if args.verbose:
                import traceback

                traceback.print_exc()
            sys.exit(1)

        update_check = _start_update_check(args)
        try:
            from orb.infrastructure.mocking.dry_run_context import dry_run_context

            if args.dry_run:
                logger.info("DRY-RUN mode activated - using mocked operations")
                with dry_run_context(True):
                    result = await execute_command(args, app, resource_parsers)
            else:
                result = await execute_command(args, app, resource_parsers)

            if isinstance(result, tuple) and len(result) == 2:
                formatted_output, exit_code = result
            else:
                formatted_output = result
                exit_code = 0

            if args.output:
                with open(args.output, "w") as f:
                    f.write(formatted_output)
                if not args.quiet:
                    print_success(f"Output written to {args.output}")
            else:
                print(formatted_output)

            if update_check is not None:
                update_check.finish()

            if exit_code != 0:
                sys.exit(exit_code)

        except Exception as e:
            from orb.cli.response_formatter import create_cli_formatter
            from orb.domain.base.exceptions import DomainException

            if isinstance(e, DomainException):
                logger.exception("Domain error: %s", e, exc_info=True)
            else:
                logger.exception("Unexpected error: %s", e, exc_info=True)
                if args.verbose:
                    import traceback

                    traceback.print_exc()

            formatter = create_cli_formatter()
            output_format = getattr(args, "format", "json")
            error_output, exit_code = formatter.format_error(e, output_format)

            if not args.quiet:
                print_error(error_output)
            sys.exit(exit_code)
        finally:
            await _drain_releases()
            await _drain_events()
            if scheduler_override_active:
                try:
                    from orb.domain.base.ports import ConfigLifecyclePort

                    config = (
                        config_manager
                        if config_manager is not None
                        else get_container().get(ConfigLifecyclePort)
                    )
                    config.restore_scheduler_strategy()
                except Exception as e:
                    logger.warning("Failed to restore scheduler strategy: %s", e, exc_info=True)

    except KeyboardInterrupt:
        print_warning("\nOperation cancelled by user.")
        _flush_telemetry()
        sys.exit(130)
    except Exception as e:
        print_error(f"Fatal error: {e}")
        _flush_telemetry()
        sys.exit(1)
    finally:
        # Final flush — covers all normal-exit and sys.exit() paths that
        # propagate through this frame.  shutdown_telemetry() is idempotent
        # so the double-call from the except branches above is harmless.
        _flush_telemetry()


if __name__ == "__main__":
    asyncio.run(main())
