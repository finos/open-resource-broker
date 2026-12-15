"""Add the ``auth`` command and its actions."""

from __future__ import annotations

from orb.cli.parsers.parent_parsers import ParentParsers


def add_auth_actions(subparsers, pp: ParentParsers, resource_parsers: dict) -> None:
    """Add the ``auth`` command and its actions."""
    auth_parser = subparsers.add_parser(
        "auth",
        help="Manage local login credentials",
        description="Manage the local admin login credential.",
    )
    resource_parsers["auth"] = auth_parser
    auth_subparsers = auth_parser.add_subparsers(
        dest="action", metavar="<action>", help="Auth actions", required=True
    )

    set_password = auth_subparsers.add_parser(
        "set-password",
        help="Set the local admin password",
        description=(
            "Set the local admin password and end every existing login session. "
            "The password is read from the terminal, or generated with --generate "
            "and written to a private file."
        ),
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    set_password.add_argument(
        "--generate",
        action="store_true",
        help="Generate a random password, write it to a private file and show the path",
    )
