"""Resolve the OCI template row carried by a provider operation."""

from __future__ import annotations

from typing import Any

from orb.providers.base.strategy import ProviderOperation


def template_row(operation: ProviderOperation, merge: bool) -> dict[str, Any]:
    """Return the template row for an OCI operation.

    The row comes from ``template_config`` or, for callers that still pass a
    free-form ``parameters`` dict, from its ``template_data`` / ``template`` /
    ``configuration`` entries. With ``merge`` (create) the remaining free-form
    entries and the typed ``template_id`` are laid over it. Without ``merge``
    (validate) a flat row with none of those entries is the row itself.
    """
    raw = operation.raw_template or {}
    chain = (
        operation.template_config
        or raw.get("template_data")
        or raw.get("template")
        or raw.get("configuration")
    )
    if not merge:
        row = chain or raw
        return row if isinstance(row, dict) else {}
    row = {**(chain if isinstance(chain, dict) else {}), **raw}
    if operation.template_id is not None:
        row["template_id"] = operation.template_id
    return row
