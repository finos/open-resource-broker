"""CLI handlers that export, import, back up, restore, wipe and compact the stored data."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from orb.application.dto.interface_response import InterfaceResponse
from orb.application.services.admin.destructive_guard import destructive_admin_denial
from orb.application.services.admin.wipe_database import WipeDatabaseService
from orb.infrastructure.error.decorators import handle_interface_exceptions
from orb.infrastructure.storage.transfer import (
    TransferError,
    apply_import,
    build_export,
    plan_import,
    read_envelope,
    stored_counts,
    warn_user_data,
    write_private,
)

if TYPE_CHECKING:
    import argparse

    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.event_log import EventLogRepository
    from orb.domain.base.ports import ConfigValuePort, LoggingPort
    from orb.interface.response_formatting_service import ResponseFormattingService

# A conflict or a refused record is reported, not hidden behind a success exit code
EXIT_CONFLICTS = 2


class StorageTransferHandlers:
    """``orb storage`` export, import, backup, restore, wipe and compact."""

    def __init__(
        self,
        uow_factory_provider: Callable[[], UnitOfWorkFactory],
        event_log_provider: Callable[[], EventLogRepository],
        formatter: ResponseFormattingService,
        logger_provider: Callable[[], LoggingPort],
        config_provider: Callable[[], ConfigValuePort],
    ) -> None:
        self._uow_factory_provider = uow_factory_provider
        self._event_log_provider = event_log_provider
        self._formatter = formatter
        self._logger_provider = logger_provider
        self._config_provider = config_provider

    @handle_interface_exceptions(context="storage_export", interface_type="cli")
    async def storage_export(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Write everything stored to ``--output``; ``-`` writes to stdout."""
        output = getattr(args, "output", None)
        if not output:
            return self._formatter.format_error(
                "Say where to write the export: --output FILE, or --output - for stdout."
            )
        document = build_export(self._uow_factory_provider(), self._event_log_provider())
        warn_user_data(document, "export")
        text = json.dumps(document, indent=2, default=str) + "\n"
        counts = {name: len(records) for name, records in document["collections"].items()}
        if output == "-":
            sys.stdout.write(text)
            return self._formatter.format_success({"exported": counts, "output": "-"})
        write_private(output, text)
        return self._formatter.format_success({"exported": counts, "output": output})

    @handle_interface_exceptions(context="storage_import", interface_type="cli")
    async def storage_import(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Check an export file and, with ``--yes``, write it into the active storage."""
        try:
            collections = read_envelope(Path(args.file).read_text(encoding="utf-8"))
            uow_factory, event_log = self._uow_factory_provider(), self._event_log_provider()
            plan = plan_import(collections, uow_factory, event_log)
        except (TransferError, OSError) as e:
            return self._formatter.format_error(f"Import refused, nothing was written: {e}")

        report: dict[str, Any] = {
            "records": plan.counts,
            "conflicting_ids": plan.conflicts,
            "stored_newer_ids": plan.stale,
        }
        if not getattr(args, "yes", False):
            response = self._formatter.format_success(
                {
                    **report,
                    "applied": False,
                    "message": "Dry run. Nothing was written; add --yes to apply.",
                }
            )
            return InterfaceResponse(
                data=response.data, exit_code=EXIT_CONFLICTS if plan.conflicts else 0
            )

        result = apply_import(plan, uow_factory, event_log)
        response = self._formatter.format_success({**report, **result, "applied": True})
        return InterfaceResponse(data=response.data, exit_code=EXIT_CONFLICTS if plan.stale else 0)

    def _guard_denial(self) -> InterfaceResponse | dict[str, Any] | None:
        """An error response when destructive actions are not allowed, else ``None``."""
        try:
            config = self._config_provider()
        except Exception:
            config = None
        denial = destructive_admin_denial(config)
        return self._formatter.format_error(denial[1]) if denial else None

    @staticmethod
    def _confirmed(args: argparse.Namespace) -> bool:
        return bool(getattr(args, "yes", False) or getattr(args, "force", False))

    @handle_interface_exceptions(context="storage_backup", interface_type="cli")
    async def storage_backup(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Write a restorable copy of everything stored to ``--output``."""
        output = getattr(args, "output", None)
        if not output or output == "-":
            return self._formatter.format_error(
                "A backup must be a file: pass --output FILE (stdout is not accepted)."
            )
        document = build_export(self._uow_factory_provider(), self._event_log_provider())
        warn_user_data(document, "backup")
        write_private(output, json.dumps(document, indent=2, default=str) + "\n")
        counts = {name: len(records) for name, records in document["collections"].items()}
        return self._formatter.format_success({"backed_up": counts, "output": output})

    @handle_interface_exceptions(context="storage_wipe", interface_type="cli")
    async def storage_wipe(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Delete every machine, request and template; the event log is kept."""
        if (denied := self._guard_denial()) is not None:
            return denied
        uow_factory = self._uow_factory_provider()
        if not self._confirmed(args):
            counts = stored_counts(uow_factory, self._event_log_provider())
            counts.pop("event_logs")
            return self._formatter.format_success(
                {
                    "would_delete": counts,
                    "applied": False,
                    "message": "Dry run. Nothing was deleted; add --yes to wipe.",
                }
            )
        result = WipeDatabaseService(uow_factory, self._logger_provider()).execute()
        return self._formatter.format_success(
            {
                "applied": True,
                "tables_truncated": result.tables_truncated,
                "rows_deleted": result.rows_deleted,
            }
        )

    @handle_interface_exceptions(context="storage_restore", interface_type="cli")
    async def storage_restore(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Replace everything stored with the contents of a backup or export file."""
        if (denied := self._guard_denial()) is not None:
            return denied
        uow_factory, event_log = self._uow_factory_provider(), self._event_log_provider()
        try:
            collections = read_envelope(Path(args.file).read_text(encoding="utf-8"))
            plan_import(collections, uow_factory, event_log)  # validation only
        except (TransferError, OSError) as e:
            return self._formatter.format_error(f"Restore refused, nothing was changed: {e}")

        if not self._confirmed(args):
            return self._formatter.format_success(
                {
                    "will_replace": {
                        "current": stored_counts(uow_factory, event_log),
                        "file": {name: len(r) for name, r in collections.items()},
                    },
                    "applied": False,
                    "message": "Dry run. Nothing was changed; add --yes to replace the store.",
                }
            )

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety = f"{args.file}.pre-restore-{stamp}.json"
        try:
            current = build_export(uow_factory, event_log)
            write_private(safety, json.dumps(current, indent=2, default=str) + "\n")
        except OSError as e:
            return self._formatter.format_error(
                f"Restore refused, nothing was changed: cannot write the safety backup {safety}: {e}"
            )
        sys.stderr.write(f"Safety backup of the current store: {safety}\n")
        try:
            WipeDatabaseService(uow_factory, self._logger_provider()).execute()
            event_log.prune(datetime(9999, 12, 31, tzinfo=timezone.utc))
            # Plan again against the emptied store so no record is skipped as "stored newer"
            result = apply_import(
                plan_import(collections, uow_factory, event_log), uow_factory, event_log
            )
        except Exception as e:
            return self._formatter.format_error(
                f"Restore failed after the store was cleared, so it may be partial: {e}. "
                f"Re-run: orb storage restore {safety} --yes"
            )
        return self._formatter.format_success(
            {"applied": True, "written": result["written"], "safety_backup": safety}
        )

    @handle_interface_exceptions(context="storage_compact", interface_type="cli")
    async def storage_compact(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Reclaim unused space where the backend can; say so where it cannot."""
        with self._uow_factory_provider().create_unit_of_work() as uow:
            strategy = getattr(uow.requests, "storage_strategy", None)
        # Outside the unit of work: VACUUM cannot run inside its transaction
        if strategy is None:
            return self._formatter.format_success(
                {"supported": False, "reason": "storage strategy not reachable"}
            )
        result = strategy.compact()
        if result is None:
            return self._formatter.format_success(
                {"supported": False, "reason": strategy.compact_unsupported_reason}
            )
        return self._formatter.format_success({"supported": True, **result})
