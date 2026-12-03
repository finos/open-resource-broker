"""Add the ``storage`` command and its actions."""

from __future__ import annotations

from orb.cli.parsers.parent_parsers import ParentParsers


def add_storage_actions(subparsers, pp: ParentParsers, resource_parsers: dict) -> None:
    """Add the ``storage`` command and its actions."""
    storage_parser = subparsers.add_parser(
        "storage",
        help="Manage storage backends",
        description="Manage storage backends — list, inspect, validate, test, and migrate strategies.",
    )
    resource_parsers["storage"] = storage_parser
    storage_subparsers = storage_parser.add_subparsers(
        dest="action", metavar="<action>", help="Storage actions", required=True
    )

    storage_subparsers.add_parser(
        "list",
        help="List storage strategies",
        description="List the available storage strategies.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )

    storage_show = storage_subparsers.add_parser(
        "show",
        help="Show storage configuration",
        description="Show the configuration of the active or selected storage strategy.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_show.add_argument("--strategy", help="Show specific storage strategy details")

    storage_validate = storage_subparsers.add_parser(
        "validate",
        help="Validate storage",
        description="Validate the configuration of a storage strategy.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_validate.add_argument("--strategy", help="Validate specific storage strategy")

    storage_test = storage_subparsers.add_parser(
        "test",
        help="Test storage connectivity",
        description="Test connectivity to a storage strategy backend.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_test.add_argument("--strategy", help="Test specific storage strategy")
    storage_test.add_argument("--timeout", type=int, default=30, help="Test timeout in seconds")

    storage_subparsers.add_parser(
        "health",
        help="Check storage health",
        description="Check the health of the active storage backend.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_metrics = storage_subparsers.add_parser(
        "metrics",
        help="Show storage metrics",
        description="Show operational metrics for a storage strategy.",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_metrics.add_argument("--strategy", help="Show metrics for specific storage strategy")

    storage_migrate = storage_subparsers.add_parser(
        "migrate",
        help="Run SQL storage migrations (Alembic). No-op for JSON backend.",
        description="Run SQL storage migrations via Alembic (no-op for the JSON backend).",
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_migrate.add_argument(
        "migrate_subcommand",
        choices=["up", "down", "current", "history"],
        help="Alembic action: up (upgrade head), down (downgrade -1), current (show), history (list)",
    )

    storage_export = storage_subparsers.add_parser(
        "export",
        help="Export stored data to a file",
        description=(
            "Write the stored requests, machines, templates and event log to one JSON file. "
            "The file is not redacted: templates can carry user_data that holds credentials, "
            "so it is created readable by its owner only."
        ),
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_export.add_argument(
        "--output",
        metavar="FILE",
        help="File to write; pass - to write to stdout. There is no default.",
    )

    storage_import = storage_subparsers.add_parser(
        "import",
        help="Import stored data from an export file",
        description=(
            "Read an export file. Without --yes this only checks the file and lists the ids "
            "that already exist (exit 2 when there are any). With --yes the records are "
            "written; a stored request or machine that is newer than the one in the file is "
            "refused. Event log entries already stored are skipped. (storage restore and "
            "storage wipe dry runs always exit 0.)"
        ),
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_import.add_argument("file", help="Export file to read")
    storage_import.add_argument(
        "--yes", action="store_true", help="Write the records instead of only checking the file"
    )

    storage_backup = storage_subparsers.add_parser(
        "backup",
        help="Back up stored data to a file",
        description=(
            "Write the stored requests, machines, templates and event log to a file that "
            "'storage restore' reads. The file uses the export format, is not redacted "
            "(templates can carry user_data) and is created readable by its owner only."
        ),
        parents=[pp.common, pp.list, pp.provider_scope],
    )
    storage_backup.add_argument(
        "--output", metavar="FILE", required=True, help="File to write; stdout is not accepted"
    )

    storage_restore = storage_subparsers.add_parser(
        "restore",
        help="Replace stored data with a backup file",
        description=(
            "Replace everything stored (machines, requests, templates and event log) with the "
            "contents of a backup or export file. Refused unless allow_destructive_admin is "
            "true and the environment is not production. Without --yes it is a dry run that "
            "reports current and file counts and exits 0. With --yes the current store is first "
            "written to <file>.pre-restore-<UTC time>.json. Exit 1 when refused."
        ),
        parents=[pp.common, pp.list, pp.provider_scope, pp.write],
    )
    storage_restore.add_argument("file", help="Backup or export file to restore")

    storage_subparsers.add_parser(
        "wipe",
        help="Delete all machines, requests and templates",
        description=(
            "Delete every machine, request and template. The event log is not deleted. Refused "
            "unless allow_destructive_admin is true and the environment is not production. "
            "Without --yes it is a dry run that reports counts and exits 0. Exit 1 when refused."
        ),
        parents=[pp.common, pp.list, pp.provider_scope, pp.write],
    )

    storage_subparsers.add_parser(
        "compact",
        help="Reclaim unused storage space",
        description=(
            "Reclaim unused space (VACUUM) on SQLite and PostgreSQL. Other backends report "
            "that compact is not supported; this exits 0."
        ),
        parents=[pp.common, pp.list, pp.provider_scope],
    )
