"""Provisioning duration statistics DTO."""

from typing import Any

from orb.application.dto.base import BaseDTO


class ProvisioningStatsDTO(BaseDTO):
    """Duration statistics for completed requests, grouped by provider and template.

    Durations are whole seconds (processing start to completion). ``groups`` is
    empty when no completed request falls in the window.
    """

    window: str
    groups: list[dict[str, Any]]
    total_count: int = 0
    skipped: int = 0
    truncated: bool = False
