"""Command handlers orchestrator for the interface layer.

This module provides a integrated interface to all command handlers organized by responsibility:
- Template operations (TemplateReadHandlers, TemplateWriteHandlers)
- Request operations (RequestReadHandlers, RequestWriteHandlers)
- Machine operations (MachineHandlers)
- Config, storage and scheduler operations (ConfigHandlers, StorageHandlers,
  SchedulerHandlers)
- System operations (SystemCommandHandlers)
"""

# Import base handler
from orb.application.base.command_handler import CLICommandHandler
from orb.interface.config_command_handlers import ConfigHandlers
from orb.interface.machine_command_handlers import MachineHandlers
from orb.interface.request_command_handlers import RequestWriteHandlers
from orb.interface.request_query_handlers import RequestReadHandlers
from orb.interface.scheduler_command_handlers import SchedulerHandlers
from orb.interface.storage_command_handlers import StorageHandlers
from orb.interface.system_command_handlers import SystemCommandHandlers

# Import specialized handlers by category
from orb.interface.template_command_handlers import (
    TemplateReadHandlers,
    TemplateWriteHandlers,
)

__all__: list[str] = [
    # Base handler
    "CLICommandHandler",
    # Machine handlers (class-based)
    "MachineHandlers",
    # Request handlers (class-based)
    "RequestWriteHandlers",
    "RequestReadHandlers",
    # Config handlers (class-based)
    "ConfigHandlers",
    # Scheduler handlers (class-based)
    "SchedulerHandlers",
    # Storage handlers (class-based)
    "StorageHandlers",
    # Template handlers (class-based)
    "TemplateWriteHandlers",
    "TemplateReadHandlers",
    # System handlers (class-based)
    "SystemCommandHandlers",
]
