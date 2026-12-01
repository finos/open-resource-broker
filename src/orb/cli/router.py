"""
CLI command routing module.

Handles routing of parsed CLI arguments to the appropriate
command or query handlers via the flat registry.
"""

import json

from orb.domain.base.exceptions import DomainException


async def execute_command(args, app, resource_parsers) -> str | tuple[str, int]:
    """Execute command using flat registry dispatch."""
    from orb.application.ports.scheduler_port import SchedulerPort
    from orb.cli.registry import build_registry, lookup
    from orb.cli.response_formatter import create_cli_formatter
    from orb.infrastructure.di.container import get_container

    build_registry()

    # Resolve the container once at the dispatch boundary and attach it to
    # args so handler functions can use args._container instead of calling
    # get_container() inside their bodies (service-locator anti-pattern).
    args._container = get_container()

    # Parse -f/--file and -d/--data into args.input_data
    if not hasattr(args, "input_data") or args.input_data is None:
        file_path = getattr(args, "file", None) or getattr(args, "hf_file", None)
        data_str = getattr(args, "data", None) or getattr(args, "hf_data", None)
        if file_path:
            try:
                with open(file_path) as f:
                    args.input_data = json.load(f)
            except Exception as e:
                raise DomainException(f"Failed to load input file: {e}")
        elif data_str:
            try:
                args.input_data = json.loads(data_str)
            except Exception as e:
                raise DomainException(f"Failed to parse input data: {e}")
        else:
            args.input_data = None

    resource = getattr(args, "resource", "")
    action = getattr(args, "action", "")

    handler = lookup(resource, action)
    if handler is None:
        raise ValueError(f"Unknown command: {resource} {action}")

    result = await handler(args)

    if isinstance(result, int):  # the init handler returns a bare int exit code
        return "", result

    from orb.application.dto.interface_response import InterfaceResponse
    from orb.cli.formatters import format_output

    if isinstance(result, InterfaceResponse):
        output_format = getattr(args, "format", "json")
        return format_output(result.data, output_format), result.exit_code

    # Raw dict with error key → exit code 1
    if isinstance(result, dict) and result.get("error"):
        output_format = getattr(args, "format", "json")
        return format_output(result, output_format), 1

    scheduler_port = args._container.get(SchedulerPort)
    formatter = create_cli_formatter(scheduler_port)
    return formatter.format_response(result, args)
