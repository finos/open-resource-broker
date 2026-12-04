"""Health-check registration for the AWS provider strategy."""

from __future__ import annotations

from typing import Any


# ``strategy`` is typed Any: importing AWSProviderStrategy here (even under
# TYPE_CHECKING) makes a cycle with the strategy module that calls this.
def register_strategy_health_checks(strategy: Any, health_check: Any) -> None:
    """Register AWS-specific health checks if the strategy is the default instance.

    Connectivity-check registration MUST go through the
    ``is_default_provider_instance`` scoping gate so a secondary AWS
    instance does not register a check that drags the overall status down,
    and the readiness ``kind`` is chosen by ``connectivity_check_kind`` so
    a sole broken provider gates ``/readyz``. This mirrors
    ``create_aws_strategy`` (aws/registration.py).
    """
    if strategy._aws_client is None and not (
        strategy._aws_client_resolver or strategy._config_port
    ):
        return
    from orb.providers.aws.health import lazy_aws_client_getter, register_aws_health_checks
    from orb.providers.health_scoping import (
        connectivity_check_kind,
        is_default_provider_instance,
    )

    provider_cfg = None
    storage_strategy = "json"
    if strategy._config_sections_port is not None:
        try:
            storage_strategy = strategy._config_sections_port.get_storage_strategy()
        except Exception as e:
            strategy._logger.debug(
                "Could not resolve storage strategy from config port; defaulting to %r: %s",
                storage_strategy,
                e,
            )
    if strategy._config_port is not None:
        try:
            provider_cfg = strategy._config_port.get_provider_config()
        except Exception as e:
            strategy._logger.debug("Could not resolve provider config from config port: %s", e)

    if not is_default_provider_instance(strategy._provider_name, provider_cfg):
        return

    register_aws_health_checks(
        health_check,
        lazy_aws_client_getter(lambda: strategy.aws_client),
        storage_strategy,
        kind=connectivity_check_kind(provider_cfg),
    )
