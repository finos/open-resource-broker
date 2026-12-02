"""CLI handlers that export the stored data to a file and import it back."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from orb.application.dto.interface_response import InterfaceResponse
from orb.infrastructure.error.decorators import handle_interface_exceptions
from orb.infrastructure.storage.transfer import (
    TransferError,
    apply_import,
    build_export,
    plan_import,
    read_envelope,
)

if TYPE_CHECKING:
    import argparse

    from orb.domain.base import UnitOfWorkFactory
    from orb.domain.base.event_log import EventLogRepository
    from orb.interface.response_formatting_service import ResponseFormattingService

# A conflict or a refused record is reported, not hidden behind a success exit code
EXIT_CONFLICTS = 2


class StorageTransferHandlers:
    """``orb storage export`` and ``orb storage import``."""

    def __init__(
        self,
        uow_factory_provider: Callable[[], UnitOfWorkFactory],
        event_log_provider: Callable[[], EventLogRepository],
        formatter: ResponseFormattingService,
    ) -> None:
        self._uow_factory_provider = uow_factory_provider
        self._event_log_provider = event_log_provider
        self._formatter = formatter

    @handle_interface_exceptions(context="storage_export", interface_type="cli")
    async def storage_export(self, args: argparse.Namespace) -> dict[str, Any] | InterfaceResponse:
        """Write everything stored to ``--output``; ``-`` writes to stdout."""
        output = getattr(args, "output", None)
        if not output:
            return self._formatter.format_error(
                "Say where to write the export: --output FILE, or --output - for stdout."
            )
        document = build_export(self._uow_factory_provider(), self._event_log_provider())
        templates_with_user_data = sum(
            1 for t in document["collections"]["templates"] if t.get("user_data")
        )
        if templates_with_user_data:
            sys.stderr.write(
                f"Warning: {templates_with_user_data} template(s) carry user_data, which may hold "
                "credentials. The export is not redacted; keep the file private.\n"
            )
        text = json.dumps(document, indent=2, default=str) + "\n"
        counts = {name: len(records) for name, records in document["collections"].items()}
        if output == "-":
            sys.stdout.write(text)
            return self._formatter.format_success({"exported": counts, "output": "-"})
        # Owner-only from the first byte: the file can hold template user_data
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(output, 0o600)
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
