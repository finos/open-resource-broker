"""RBAC roles and the permissions each role grants."""

from __future__ import annotations

from typing import Callable, Optional

# Role rank used for "at least" comparisons.  Higher number = more privilege.
ROLE_RANK: dict[str, int] = {"viewer": 1, "operator": 2, "admin": 3}

# Permissions granted to each role (cumulative).
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "viewer": ["read"],
    "operator": ["read", "request_machines", "return_machines", "cancel_request"],
    "admin": [
        "read",
        "request_machines",
        "return_machines",
        "cancel_request",
        "create_template",
        "update_template",
        "delete_template",
    ],
}

_ADMIN_CLAIMS = frozenset({"admin", "orb-admin"})
_OPERATOR_CLAIMS = frozenset({"operator", "orb-operator"})
# Set by NoAuthStrategy; it is not an authenticated claim and never resolves to a role.
_ANONYMOUS = "anonymous"


def resolve_role(user_roles: list[str], on_unknown: Optional[Callable[[str], None]] = None) -> str:
    """Resolve the highest RBAC role from raw role/group claims.

    Priority order (highest wins): admin > operator > viewer.  Recognised values
    (case-insensitive) are ``admin``/``orb-admin`` and ``operator``/``orb-operator``;
    anything else resolves to viewer (least privilege).

    Args:
        user_roles: Raw roles/groups from the token or ``AuthResult``.
        on_unknown: Called with each claim value that is not a recognised role.

    Returns:
        One of "viewer", "operator", "admin".
    """
    best = "viewer"
    for raw in user_roles:
        lower = raw.lower()
        if lower in _ADMIN_CLAIMS:
            return "admin"  # Can't do better; short-circuit.
        if lower in _OPERATOR_CLAIMS:
            best = "operator"
        elif on_unknown is not None:
            on_unknown(raw)
    return best


def expand_permissions(roles: list[str], token_permissions: list[str]) -> list[str]:
    """Return the role's permissions followed by the token's, without duplicates.

    Role resolution is quiet here; the unknown-role warning is raised once per
    request where the caller's role is resolved.
    """
    meaningful = [r for r in roles if r.lower() != _ANONYMOUS]
    role = resolve_role(meaningful) if meaningful else "viewer"
    return list(dict.fromkeys([*ROLE_PERMISSIONS[role], *token_permissions]))
