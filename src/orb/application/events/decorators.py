"""
Event Handler Decorators - CQRS-aligned event handler registration.

Following the same pattern as CommandHandler and QueryHandler decorators.
"""

import warnings
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from orb.application.events.base.event_handler import EventHandler


class EventHandlerRegistry:
    """Registry for automatic event handler discovery - CQRS pattern."""

    _handlers: dict[str, type["EventHandler"]] = {}

    @classmethod
    def register(cls, event_type: str):
        """
        Register event handlers.

        CQRS event handlers use ONLY this decorator - Handler Discovery System
        automatically registers them in the DI container. Do NOT use @injectable
        with CQRS event handlers.

        Usage:
            @event_handler("MachineCreatedEvent")  # ONLY decorator needed
            class MachineCreatedHandler(BaseLoggingEventHandler[DomainEvent]):
                # Handler Discovery System automatically registers this in DI
                def format_message(self, event: DomainEvent) -> str:
                    return f"Machine created: {event.aggregate_id}"

        For non-CQRS services, use @injectable:
            @injectable  # For regular services, NOT handlers
            class MyService:
                ...

        Args:
            event_type: The event type this handler processes
        """

        def decorator(handler_class: type["EventHandler"]):
            """Apply event handler registration to the class."""
            existing = cls._handlers.get(event_type)
            if existing is not None and (
                existing.__module__,
                existing.__qualname__,
            ) != (handler_class.__module__, handler_class.__qualname__):
                # The registry holds one handler class per event type, so the
                # earlier registration is replaced. A reload re-registers the
                # same qualified name and is not reported.
                warnings.warn(
                    f"Event handler for {event_type} replaced: "
                    f"{existing.__module__}.{existing.__qualname__} -> "
                    f"{handler_class.__module__}.{handler_class.__qualname__}",
                    RuntimeWarning,
                    stacklevel=3,
                )
            cls._handlers[event_type] = handler_class
            # Add event_type as class attribute for introspection
            handler_class._event_type = event_type  # type: ignore[attr-defined]  # _event_type is set on type[EventHandler] dynamically, outside its declared attributes
            return handler_class

        return decorator

    @classmethod
    def get_handlers(cls) -> dict[str, type["EventHandler"]]:
        """Get all registered handlers."""
        return cls._handlers.copy()

    @classmethod
    def get_handler_for_event(cls, event_type: str) -> type["EventHandler"]:
        """Get handler class for specific event type."""
        result = cls._handlers.get(event_type)
        if result is None:
            raise KeyError(f"No handler registered for event type: {event_type}")
        return result

    @classmethod
    def clear(cls) -> None:
        """Clear all registered handlers (for testing)."""
        cls._handlers.clear()


# Convenient decorator alias following CQRS naming convention
def event_handler(event_type: str):
    """
    Register event handlers - CQRS style.

    This follows the same pattern as @command_handler and @query_handler
    decorators used elsewhere in the CQRS architecture.

    Args:
        event_type: The event type this handler processes

    Example:
        @event_handler("MachineCreatedEvent")
        class MachineCreatedHandler(LoggingEventHandler):
            def format_message(self, event: DomainEvent) -> str:
                return f"Machine created: {event.aggregate_id}"
    """
    return EventHandlerRegistry.register(event_type)


# Export for easy imports
__all__: list[str] = ["EventHandlerRegistry", "event_handler"]
