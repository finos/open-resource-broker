"""
Application Layer Decorators for CQRS.

This module provides decorators that belong to the application layer,
following Clean Architecture and DDD principles.

Layer Responsibilities:
- Application: CQRS patterns, handler registration abstractions
- Domain: Business logic, dependency injection abstractions
- Infrastructure: Concrete implementations, discovery mechanisms

DECORATOR USAGE PATTERNS:
========================

CQRS HANDLERS (Commands, Queries, Events):
   Use ONLY the specific CQRS decorator - Handler Discovery System automatically
   handles DI registration. Do NOT use @injectable with CQRS handlers.

   CORRECT:
   @command_handler(MyCommand)
   class MyCommandHandler(BaseCommandHandler[MyCommand, MyResponse]):
       pass

   @query_handler(MyQuery)
   class MyQueryHandler(BaseQueryHandler[MyQuery, MyResponse]):
       pass

   @event_handler("MyEvent")
   class MyEventHandler(BaseEventHandler[MyEvent]):
       pass

NON-CQRS SERVICES (Application Services, Utilities, etc.):
   Use @injectable for regular services that need DI but are not CQRS handlers.

   CORRECT:
   @injectable
   class ApplicationService:
       pass

   @injectable
   class UtilityService:
       pass

INCORRECT PATTERNS:
   @command_handler(MyCommand)
   @injectable  # WRONG - Don't use both!
   class MyHandler:
       pass

The Handler Discovery System automatically registers CQRS handlers in the DI container
when it finds the appropriate CQRS decorators. Using @injectable on CQRS handlers
creates duplicate registrations and architectural confusion.
"""

from __future__ import annotations

from typing import TypeVar

from orb.application.interfaces.command_query import (
    Command,
    CommandHandler,
    Query,
    QueryHandler,
)

# Type variables
TQuery = TypeVar("TQuery", bound=Query)
TCommand = TypeVar("TCommand", bound=Command)
TQueryHandler = TypeVar("TQueryHandler", bound=QueryHandler)
TCommandHandler = TypeVar("TCommandHandler", bound=CommandHandler)

# Handler registries (application-level abstractions)
_query_handler_registry: dict[type[Query], type[QueryHandler]] = {}
_command_handler_registry: dict[type[Command], type[CommandHandler]] = {}


def query_handler(query_type: type[TQuery]):
    """
    Application-layer decorator to mark query handlers.

    This decorator belongs in the application layer because it represents
    a CQRS application pattern, not an infrastructure implementation detail.

    CQRS handlers use ONLY this decorator - Handler Discovery System automatically
    registers them in the DI container. Do NOT use @injectable with CQRS handlers.

    Usage:
        @query_handler(ListTemplatesQuery)  # ONLY decorator needed
        class ListTemplatesHandler(BaseQueryHandler[ListTemplatesQuery, List[TemplateDTO]]):
            # Handler Discovery System automatically registers this in DI
            ...

    For non-CQRS services, use @injectable:
        @injectable  # For regular services, NOT handlers
        class MyService:
            ...

    Args:
        query_type: The query type this handler processes

    Returns:
        Decorated handler class
    """

    def decorator(handler_class: type[TQueryHandler]) -> type[TQueryHandler]:
        """Apply query handler registration to the class."""
        # Register in application-layer registry
        _query_handler_registry[query_type] = handler_class

        # Mark the handler class with metadata for infrastructure discovery
        handler_class._query_type = query_type  # type: ignore[attr-defined]  # _query_type is set on type[QueryHandler[Unknown, Unknown]] dynamically, outside its declared attributes
        handler_class._is_query_handler = True  # type: ignore[attr-defined]  # _is_query_handler is set on type[QueryHandler[Unknown, Unknown]] dynamically, outside its declared attributes

        return handler_class

    return decorator


def command_handler(command_type: type[TCommand]):
    """
    Application-layer decorator to mark command handlers.

    This decorator belongs in the application layer because it represents
    a CQRS application pattern, not an infrastructure implementation detail.

    CQRS handlers use ONLY this decorator - Handler Discovery System automatically
    registers them in the DI container. Do NOT use @injectable with CQRS handlers.

    Usage:
        @command_handler(CreateMachineCommand)  # ONLY decorator needed
        class CreateMachineHandler(BaseCommandHandler[CreateMachineCommand, None]):
            # Handler Discovery System automatically registers this in DI
            ...

    For non-CQRS services, use @injectable:
        @injectable  # For regular services, NOT handlers
        class MyService:
            ...

    Args:
        command_type: The command type this handler processes

    Returns:
        Decorated handler class
    """

    def decorator(handler_class: type[TCommandHandler]) -> type[TCommandHandler]:
        """Apply command handler registration to the class."""
        # Register in application-layer registry
        _command_handler_registry[command_type] = handler_class

        # Mark the handler class with metadata for infrastructure discovery
        handler_class._command_type = command_type  # type: ignore[attr-defined]  # _command_type is set on type[CommandHandler[Unknown, Unknown]] dynamically, outside its declared attributes
        handler_class._is_command_handler = True  # type: ignore[attr-defined]  # _is_command_handler is set on type[CommandHandler[Unknown, Unknown]] dynamically, outside its declared attributes

        return handler_class

    return decorator


# Application-layer registry access (for infrastructure to consume)
def get_registered_query_handlers() -> dict[type[Query], type[QueryHandler]]:
    """Get all registered query handlers (for infrastructure consumption)."""
    return _query_handler_registry.copy()


def get_registered_command_handlers() -> dict[type[Command], type[CommandHandler]]:
    """Get all registered command handlers (for infrastructure consumption)."""
    return _command_handler_registry.copy()


def get_query_handler_for_type(query_type: type[Query]) -> type[QueryHandler]:
    """Get handler for specific query type."""
    if query_type not in _query_handler_registry:
        raise KeyError(f"No handler registered for query type: {query_type.__name__}")
    return _query_handler_registry[query_type]


def get_command_handler_for_type(command_type: type[Command]) -> type[CommandHandler]:
    """Get handler for specific command type."""
    if command_type not in _command_handler_registry:
        raise KeyError(f"No handler registered for command type: {command_type.__name__}")
    return _command_handler_registry[command_type]


def get_handler_registry_stats() -> dict[str, int]:
    """Get statistics about registered handlers."""
    return {
        "query_handlers": len(_query_handler_registry),
        "command_handlers": len(_command_handler_registry),
        "total_handlers": len(_query_handler_registry) + len(_command_handler_registry),
    }
