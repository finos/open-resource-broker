"""Provider-facing helpers for ``orb init``: credential, operational and discovery prompts."""

from __future__ import annotations

from typing import Any, Dict, Optional

from orb.domain.base.ports.console_port import ConsolePort
from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
from orb.infrastructure.logging.logger import get_logger
from orb.interface.provider_resource_release import resolve_provider_strategy_class

logger = get_logger(__name__)


def registry_or_none(registry_provider: Any) -> Any:
    """Return the provider registry, or ``None`` when it cannot be resolved.

    Init runs before any provider is configured, so a registry that fails to
    resolve degrades to "no providers known" instead of failing the command.
    """
    try:
        return registry_provider()
    except Exception:
        return None


def _get_provider_strategy(provider_type: str, registry: Any = None) -> Optional[type]:
    """Return the strategy CLASS for a provider type.

    The credential inquiry methods (``get_available_credential_sources``,
    ``test_credentials``, ``get_credential_requirements``,
    ``get_operational_requirements``, ``generate_provider_name``) are all
    classmethods and do not require an instance.  Returning the class directly
    avoids constructing a strategy before any provider configuration exists on
    disk.
    """
    return resolve_provider_strategy_class(provider_type, registry)


def _prompt_operational_params(
    strategy_class: Optional[type],
    console: Optional[ConsolePort] = None,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Interactively collect operational parameters from the operator.

    Calls ``get_operational_requirements()`` on the strategy class to discover
    what parameters are needed (e.g. region, project, namespace).  For each
    required parameter the strategy class may optionally supply a list of
    choices via ``get_operational_param_choices(param)`` or, for providers whose
    choices depend on earlier selections,
    ``get_contextual_operational_param_choices(param, selected_config)``.
    Empty choices leave the field as free-text input.

    Returns an opaque ``dict[str, Any]`` that the caller merges into the
    provider config without inspecting individual keys.
    """
    if strategy_class is None:
        return {}
    if console is None:
        return {}

    op_requirements: dict[str, Any] = {}
    try:
        op_requirements = strategy_class.get_operational_requirements()
    except Exception as e:
        logger.debug("Could not get provider operational requirements from strategy: %s", e)

    result: dict[str, Any] = {}
    selected_config = dict(provider_config or {})
    validates_input = hasattr(strategy_class, "validate_operational_param")
    for param, info in op_requirements.items():
        if not info.get("required"):
            continue

        description = info.get("description", param)

        # Provider strategies may expose a list of (value, label) choices for
        # a given parameter.
        choices: list[tuple[str, str]] = []
        default_value: str = ""
        try:
            if isinstance(strategy_class, type) and hasattr(
                strategy_class, "get_contextual_operational_param_choices"
            ):
                choices = (
                    strategy_class.get_contextual_operational_param_choices(param, selected_config)
                    or []
                )
            elif hasattr(strategy_class, "get_operational_param_choices"):
                choices = strategy_class.get_operational_param_choices(param) or []
        except ImportError as exc:
            if validates_input:
                logger.debug("Could not discover %s: %s", description, exc, exc_info=True)
                provider_type = (provider_config or {}).get("type")
                console.info(
                    f"  Discovery unavailable. Install orb-py[{provider_type}] to enable it."
                )
            else:
                console.info(f"  Could not discover {description}: {exc}")
            choices = []
        except Exception as exc:
            if validates_input:
                logger.debug("Could not discover %s: %s", description, exc, exc_info=True)
                console.info(f"  Could not discover {description}; enter it manually.")
            else:
                console.info(f"  Could not discover {description}: {exc}")
            choices = []
        try:
            if hasattr(strategy_class, "get_operational_param_default"):
                default_value = strategy_class.get_operational_param_default(param) or ""
        except Exception:
            # Strategy hook raised or returned a broken shape; empty default
            # is safe fallback so the operator still gets prompted.
            default_value = ""

        console.info("")
        if choices:
            console.info(f"  Select {description}:")
            for i, (val, label) in enumerate(choices, 1):
                console.info(f"  ({i:2}) {val:<20} {label}")
            other_num = len(choices) + 1
            console.info(f"  ({other_num:2}) Other (enter custom value)")
            console.info("")

        while True:
            custom_value = not choices
            if not choices:
                value = input(f"  {description}: ").strip() or default_value
            else:
                default_choice = next(
                    (i for i, (choice, _) in enumerate(choices, 1) if choice == default_value),
                    None if validates_input else 1,
                )
                prompt = f"  Select ({default_choice}): " if default_choice else "  Select: "
                choice = input(prompt).strip() or str(default_choice or "")
                try:
                    idx = int(choice) - 1
                except ValueError:
                    idx = -1
                if 0 <= idx < len(choices):
                    value = choices[idx][0]
                elif idx == len(choices):
                    value = input(f"  Enter custom {description}: ").strip() or default_value
                    custom_value = True
                else:
                    if validates_input:
                        console.info("  Select a listed option or Other.")
                        continue
                    value = default_value

            if validates_input:
                if not value:
                    console.info(f"  {description} is required.")
                    continue
                if custom_value and (
                    error := strategy_class.validate_operational_param(
                        param, value, selected_config
                    )
                ):
                    console.info(f"  {error}")
                    continue
            result[param] = value
            break

        selected_config[param] = result[param]

    return result


def _get_available_credential_sources(provider_type: str, registry: Any = None) -> list[dict]:
    """Get available credential sources for provider via strategy.

    ``registry`` must be threaded from the init flow so the strategy class can
    be resolved.  Without it ``_get_provider_strategy`` returns ``None`` and every provider degrades to the generic default.
    """
    strategy = _get_provider_strategy(provider_type, registry=registry)
    if strategy is not None:
        try:
            sources = strategy.get_available_credential_sources()
            if sources:
                return sources
        except Exception as e:
            logger.debug("Could not get provider auth config sources from strategy: %s", e)
    return [{"name": None, "description": "Default credentials"}]


def _test_provider_credentials(
    provider_type: str, credential_source: Optional[str], registry: Any = None, **kwargs
) -> tuple[bool, str]:
    """Test provider credentials via strategy.

    ``registry`` must be threaded from the init flow so the strategy class can
    be resolved; otherwise the strategy cannot be resolved and credential testing incorrectly reports "Provider type not supported".
    """
    strategy = _get_provider_strategy(provider_type, registry=registry)
    if strategy is None:
        return False, "Provider type not supported"
    try:
        result = strategy.test_credentials(credential_source, **kwargs)
        if result.get("success", False):
            return True, ""
        return False, result.get("error", "Unknown error")
    except Exception as e:
        return False, str(e)


def _get_credential_requirements(provider_type: str, registry: Any = None) -> dict:
    """Get credential requirements for provider via strategy.

    ``registry`` must be threaded from the init flow so the strategy class can
    be resolved.
    """
    strategy = _get_provider_strategy(provider_type, registry=registry)
    if strategy is not None:
        try:
            return strategy.get_credential_requirements()
        except Exception as e:
            logger.debug("Could not get provider auth config requirements from strategy: %s", e)
    return {}


def _get_operational_requirements(provider_type: str, registry: Any = None) -> dict:
    """Get operational requirements for provider via strategy.

    ``registry`` must be threaded from the init flow so the strategy class can
    be resolved.
    """
    strategy = _get_provider_strategy(provider_type, registry=registry)
    if strategy is not None:
        try:
            return strategy.get_operational_requirements()
        except Exception as e:
            logger.debug("Could not get provider operational requirements from strategy: %s", e)
    return {}


def _discover_infrastructure(
    provider_type: str,
    provider_config: Dict[str, Any],
    registry: ProviderRegistryPort,
    console: ConsolePort,
) -> Dict[str, Any]:
    """Discover infrastructure interactively using the provider strategy.

    Discovery requires a live provider instance (cluster / account access).
    The instance is constructed via ``create_strategy_by_type`` using the
    credentials and region the operator already confirmed in the init flow.
    The wizard's ``type`` selector is not part of the provider config model.
    Only provider config fields are forwarded to the strategy factory.

    Args:
        provider_type: The provider type identifier (e.g. ``"aws"``).
        provider_config: Dict of provider config key/value pairs already
            collected from the operator.  The shape is provider-specific
            (e.g. ``{"context": ..., "namespace": ...}`` for Kubernetes or
            ``{"region": ...}`` for AWS); all collected keys are forwarded
            together and each provider's strategy picks up the fields it
            understands.
        registry: Live provider registry used to construct the strategy.
        console: Console used for progress and error output.
    """
    try:
        config_values = {key: value for key, value in provider_config.items() if key != "type"}
        strategy = registry.create_strategy_by_type(provider_type, config_values)
        if strategy is None:
            console.error(f"Failed to construct strategy for provider type: {provider_type}")
            return {}

        if hasattr(strategy, "discover_infrastructure_interactive"):
            full_config = {"type": provider_type, "config": config_values}
            return strategy.discover_infrastructure_interactive(full_config)
        console.info(f"Infrastructure discovery not supported for provider type: {provider_type}")
        return {}

    except Exception as e:
        console.error(f"Failed to discover infrastructure: {e}")
        console.info("Continuing without infrastructure discovery...")
        return {}
