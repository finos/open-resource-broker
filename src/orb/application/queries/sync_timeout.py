"""Sync-timeout resolution for the sync-and-list query handlers."""

from __future__ import annotations

from orb.domain.base.ports.config_value_port import ConfigValuePort


def resolve_sync_timeout(config: ConfigValuePort | None, default: float) -> float:
    """Read sync_timeout_seconds from performance config, falling back to default."""
    if config is None:
        return default
    try:
        app_cfg = config.app_config
        if app_cfg is not None and hasattr(app_cfg, "performance"):
            return float(app_cfg.performance.sync_timeout_seconds)
    except Exception:
        # Missing / malformed performance config falls back to the default
        # timeout rather than crashing the query handler on cold start.
        return default
    return default
