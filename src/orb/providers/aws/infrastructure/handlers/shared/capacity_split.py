"""The one on-demand / spot capacity split rule used by every AWS fleet builder.

Rule, for ``requested`` instances:

* ``ondemand``: everything is on-demand; ``percent_on_demand`` is ignored.
* ``spot`` and ``heterogeneous``: on-demand is ``floor(requested * percent / 100)``
  and the rest is spot. ``None`` and ``0`` both mean all spot.

One deliberate difference: Spot Fleet passes ``min_on_demand=1``, so a
percentage above zero always keeps at least one on-demand instance there.

For Auto Scaling groups the counts are the numbers ORB renders into the template
context. AWS applies ``OnDemandPercentageAboveBaseCapacity`` and rounds the real
split itself.
"""

from __future__ import annotations

SPLIT_PRICE_TYPES = ("spot", "heterogeneous")


def split_capacity(
    price_type: str,
    percent_on_demand: int | None,
    requested: int,
    min_on_demand: int = 0,
) -> tuple[int, int]:
    """Return ``(on_demand, spot)`` counts that add up to ``requested``."""
    if price_type not in SPLIT_PRICE_TYPES:
        return requested, 0
    percent = percent_on_demand or 0
    if percent <= 0:
        return 0, requested
    on_demand = min(requested, max(min_on_demand, requested * percent // 100))
    return on_demand, requested - on_demand
