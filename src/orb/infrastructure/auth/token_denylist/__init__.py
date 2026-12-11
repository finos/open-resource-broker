"""Token denylist implementation for JWT revocation."""

from .denylist_port import TokenDenylistPort
from .in_memory_denylist import InMemoryTokenDenylist
from .redis_denylist import RedisTokenDenylist


def resolve_denylist() -> TokenDenylistPort:
    """Return the application's denylist, or a process-local one when none is registered.

    Strategies share the instance registered with the DI container so that a
    token revoked through one strategy is rejected by every other.
    """
    try:
        from orb.infrastructure.di.container import get_container

        return get_container().get(TokenDenylistPort)
    except Exception:
        return InMemoryTokenDenylist()


__all__ = [
    "TokenDenylistPort",
    "InMemoryTokenDenylist",
    "RedisTokenDenylist",
    "resolve_denylist",
]
