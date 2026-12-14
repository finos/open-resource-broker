"""Provider selection policy — extracted from ProviderRegistry into a dedicated service.

This service holds the ~430-line provider-selection and load-balancing block that
previously lived in ProviderRegistry.  It depends only on domain port abstractions
(ProviderRegistryPort + ProviderConfigPort), so there is no circular dependency:

    ProviderSelectionService (infrastructure)
        → ProviderRegistryPort  (domain port)
        → ProviderConfigPort     (domain port)

ProviderRegistry (infrastructure) injects this service and delegates the two
public selection methods to it, keeping ProviderRegistry focused on registration
and strategy-lifecycle concerns only.
"""

from typing import Any, List, Optional

from orb.application.services.provider_health_prober import ProviderHealthProber
from orb.domain.base.ports.provider_config_port import ProviderConfigPort
from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
from orb.domain.base.results import ProviderSelectionResult
from orb.infrastructure.logging.logger import get_logger


class NoHealthyProvidersError(ValueError):
    """Raised when ``HEALTH_BASED`` selection finds no healthy candidate instance.

    Subclasses ``ValueError`` so callers handling standard provider-selection
    validation errors handle all-unhealthy failures uniformly.
    """

    def __init__(self, message: str, *, candidates: Optional[list[str]] = None) -> None:
        """Initialize error with message and list of checked candidate provider names."""
        super().__init__(message)
        self.candidates: list[str] = list(candidates or [])


class ProviderSelectionService:
    """Infrastructure service implementing provider-selection and load-balancing policy.

    Constructed with a ProviderRegistryPort (for cached-strategy lookups), a
    ProviderConfigPort (for reading active-provider lists and selection policy),
    and an optional shared ProviderHealthProber (for bounded, TTL-cached health
    checks under ``HEALTH_BASED`` selection).
    """

    def __init__(
        self,
        registry: ProviderRegistryPort,
        config_port: ProviderConfigPort,
        health_prober: Optional[ProviderHealthProber] = None,
    ) -> None:
        """Initialize selection service with registry, config port, and optional health prober."""
        self._registry = registry
        self._config_port = config_port
        self._logger = get_logger(__name__)
        self._health_prober = health_prober or ProviderHealthProber(
            registry=registry,
            logger=self._logger,
        )

    # ------------------------------------------------------------------
    # Public selection entry points (mirror ProviderRegistryPort contract)
    # ------------------------------------------------------------------

    def select_provider_for_template(
        self, template: Any, provider_name: Optional[str] = None, logger: Optional[Any] = None
    ) -> ProviderSelectionResult:
        """Select provider instance for template requirements.

        Selection hierarchy:
        1. CLI override (--provider-name flag)
        2. Explicit provider instance (template.provider_name)
        3. Provider type with load balancing (template.provider_type)
        4. Auto-selection based on API capabilities (template.provider_api)
        5. Fallback to configuration default
        """
        if logger:
            logger.info(
                "Selecting provider for template: %s", getattr(template, "template_id", "unknown")
            )

        # Strategy 1: CLI override (highest precedence)
        effective_provider = provider_name or self._get_cli_override()
        if effective_provider:
            return self._select_by_cli_override(template, effective_provider, logger)

        # Strategy 2: Explicit provider instance selection
        if hasattr(template, "provider_name") and template.provider_name:
            return self._select_by_explicit_provider(template, logger)

        # Strategy 3: Provider type with load balancing
        if hasattr(template, "provider_type") and template.provider_type:
            return self._select_by_provider_type(template, logger)

        # Strategy 4: Auto-selection based on API capabilities
        if hasattr(template, "provider_api") and template.provider_api:
            return self._select_by_api_capability(template, logger)

        # Strategy 5: Fallback to default
        return self._select_default_provider(template, logger)

    def select_active_provider(
        self,
        logger: Optional[Any] = None,
        *,
        provider_name: Optional[str] = None,
        provider_type: Optional[str] = None,
    ) -> ProviderSelectionResult:
        """Select active provider instance from configuration.

        Precedence:
        1. provider_name argument — exact instance lookup.
        2. provider_type argument — filter active instances by type,
           then apply load-balancing over the filtered set.
        3. Default behaviour — load-balance across all active instances.
        """
        if logger:
            logger.debug("Selecting active provider using selection policy")

        name_override = provider_name
        type_override = provider_type

        if name_override:
            provider_instance = self._get_provider_instance_config(name_override)
            if not provider_instance:
                raise ValueError(f"Provider instance '{name_override}' not found in configuration")
            if not provider_instance.enabled:
                raise ValueError(f"Provider instance '{name_override}' is disabled")
            if logger:
                logger.info("Selected provider by name override: %s", name_override)
            return ProviderSelectionResult(
                provider_type=provider_instance.type,
                provider_name=name_override,
                selection_reason="CLI name override (--provider-name)",
                confidence=1.0,
            )

        provider_config = self._get_provider_config()
        if not provider_config:
            raise ValueError("No provider configuration available")

        active_providers = provider_config.get_active_providers()
        if not active_providers:
            raise ValueError("No active providers found in configuration")

        if type_override:
            filtered = [p for p in active_providers if p.type == type_override]
            if not filtered:
                raise ValueError(f"No active providers of type '{type_override}'")
            if len(filtered) == 1 and provider_config.selection_policy != "HEALTH_BASED":
                selected = filtered[0]
                eligible = filtered
                reason = f"CLI type override (--provider-type {type_override}) single_active_match"
            else:
                selected, eligible = self._rank_candidates(
                    filtered, provider_config.selection_policy
                )
                reason = (
                    f"CLI type override (--provider-type {type_override}) "
                    f"load_balanced_{provider_config.selection_policy.lower()}"
                )
            if logger:
                logger.info(
                    "Selected provider by type override '%s': %s", type_override, selected.name
                )
            return ProviderSelectionResult(
                provider_type=selected.type,
                provider_name=selected.name,
                selection_reason=reason,
                confidence=1.0,
                alternatives=[p.name for p in eligible if p.name != selected.name],
            )

        if len(active_providers) == 1 and provider_config.selection_policy != "HEALTH_BASED":
            selected = active_providers[0]
            eligible = active_providers
            reason = "single_active_provider"
        else:
            selected, eligible = self._rank_candidates(
                active_providers, provider_config.selection_policy
            )
            reason = f"load_balanced_{provider_config.selection_policy.lower()}"

        result = ProviderSelectionResult(
            provider_type=selected.type,
            provider_name=selected.name,
            selection_reason=reason,
            confidence=1.0,
            alternatives=[p.name for p in eligible if p.name != selected.name],
        )

        if logger:
            logger.info("Selected active provider: %s (%s)", selected.name, reason)

        return result

    # ------------------------------------------------------------------
    # Internal selection strategies
    # ------------------------------------------------------------------

    def _select_by_cli_override(
        self, template: Any, provider_name: str, logger: Optional[Any]
    ) -> ProviderSelectionResult:
        """Select CLI-overridden provider with validation."""
        provider_instance = self._get_provider_instance_config(provider_name)
        if not provider_instance:
            raise ValueError(f"Provider instance '{provider_name}' not found")
        if not provider_instance.enabled:
            raise ValueError(f"Provider instance '{provider_name}' is disabled")

        return ProviderSelectionResult(
            provider_type=provider_instance.type,
            provider_name=provider_name,
            selection_reason=f"CLI name override (--provider-name {provider_name})",
            confidence=1.0,
        )

    def _select_by_explicit_provider(
        self, template: Any, logger: Optional[Any]
    ) -> ProviderSelectionResult:
        """Select explicitly specified provider instance."""
        provider_name = template.provider_name
        provider_instance = self._get_provider_instance_config(provider_name)
        if not provider_instance:
            raise ValueError(f"Provider instance '{provider_name}' not found in configuration")
        if not provider_instance.enabled:
            raise ValueError(f"Provider instance '{provider_name}' is disabled")

        if logger:
            logger.info("Selected explicit provider: %s", provider_name)

        return ProviderSelectionResult(
            provider_type=provider_instance.type,
            provider_name=provider_name,
            selection_reason="Explicitly specified in template",
            confidence=1.0,
        )

    def _select_by_provider_type(
        self, template: Any, logger: Optional[Any]
    ) -> ProviderSelectionResult:
        """Select provider instance using load balancing within provider type."""
        provider_type = template.provider_type
        instances = self._get_enabled_instances_by_type(provider_type)
        if not instances:
            raise ValueError(f"No enabled instances found for provider type '{provider_type}'")

        selected_instance, eligible_instances = self._rank_candidates(instances)

        if logger:
            logger.info(
                "Selected load-balanced provider: %s (type: %s)",
                selected_instance.name,
                provider_type,
            )

        return ProviderSelectionResult(
            provider_type=provider_type,
            provider_name=selected_instance.name,
            selection_reason=f"Load balanced across {len(instances)} {provider_type} instances",
            confidence=0.9,
            alternatives=[
                inst.name for inst in eligible_instances if inst.name != selected_instance.name
            ],
        )

    def _select_by_api_capability(
        self, template: Any, logger: Optional[Any]
    ) -> ProviderSelectionResult:
        """Select provider based on API capability support."""
        provider_api = template.provider_api
        compatible_instances = self._find_compatible_providers(provider_api)
        if not compatible_instances:
            raise ValueError(f"No providers support API '{provider_api}'")

        provider_config = self._get_provider_config()
        policy = getattr(provider_config, "selection_policy", None) if provider_config else None
        if policy == "HEALTH_BASED":
            selected_instance, eligible_instances = self._rank_candidates(
                compatible_instances, "HEALTH_BASED"
            )
        else:
            selected_instance = self._select_best_compatible_instance(compatible_instances)
            eligible_instances = compatible_instances

        if logger:
            logger.info(
                "Selected capability-based provider: %s for API: %s",
                selected_instance.name,
                provider_api,
            )

        return ProviderSelectionResult(
            provider_type=selected_instance.type,
            provider_name=selected_instance.name,
            selection_reason=f"Supports required API '{provider_api}'",
            confidence=0.8,
            alternatives=[
                inst.name for inst in eligible_instances if inst.name != selected_instance.name
            ],
        )

    def _select_default_provider(
        self, template: Any, logger: Optional[Any]
    ) -> ProviderSelectionResult:
        """Select default provider from configuration."""
        provider_config = self._get_provider_config()
        if not provider_config:
            fallback = self._registry.get_fallback_strategy()
            if fallback is not None:
                if logger:
                    logger.info("No provider configuration available, using fallback strategy")
                return fallback
            raise ValueError("No provider configuration available")

        default_provider_type: Optional[str] = getattr(
            provider_config, "default_provider_type", None
        )
        default_provider_instance: Optional[str] = getattr(
            provider_config, "default_provider_instance", None
        )
        policy = getattr(provider_config, "selection_policy", None)

        if policy == "HEALTH_BASED":
            enabled_instances = [p for p in provider_config.providers if p.enabled]
            if not enabled_instances:
                raise ValueError("No enabled providers found in configuration")

            if default_provider_instance:
                configured_default = next(
                    (p for p in enabled_instances if p.name == default_provider_instance),
                    None,
                )
                if (
                    configured_default is not None
                    and self._health_prober.probe_sync(configured_default.name).status == "healthy"
                ):
                    default_provider_type = configured_default.type
                    default_provider_instance = configured_default.name
                else:
                    typed_candidates = (
                        [p for p in enabled_instances if p.type == default_provider_type]
                        if default_provider_type
                        else []
                    )
                    candidates = typed_candidates or enabled_instances
                    selected_default = self._health_based_selection(candidates)
                    default_provider_type = selected_default.type
                    default_provider_instance = selected_default.name
            else:
                typed_candidates = (
                    [p for p in enabled_instances if p.type == default_provider_type]
                    if default_provider_type
                    else []
                )
                candidates = typed_candidates or enabled_instances
                selected_default = self._health_based_selection(candidates)
                default_provider_type = selected_default.type
                default_provider_instance = selected_default.name
        elif not default_provider_instance:
            enabled_instances = [p for p in provider_config.providers if p.enabled]
            if not enabled_instances:
                raise ValueError("No enabled providers found in configuration")

            default_instance = enabled_instances[0]
            default_provider_type = default_instance.type
            default_provider_instance = default_instance.name

        if logger:
            logger.info("Selected default provider: %s", default_provider_instance)

        return ProviderSelectionResult(
            provider_type=default_provider_type or "",
            provider_name=default_provider_instance or "",
            selection_reason="Configuration default (no provider specified in template)",
            confidence=0.7,
        )

    # ------------------------------------------------------------------
    # Load-balancing helpers
    # ------------------------------------------------------------------

    def _rank_candidates(
        self, instances: list[Any], selection_policy: Optional[str] = None
    ) -> tuple[Any, list[Any]]:
        """Select a provider instance and return ``(selected, eligible_candidates)``."""
        if not instances:
            raise ValueError("No provider instances available for selection")

        provider_config = self._get_provider_config()
        if not selection_policy and provider_config:
            selection_policy = provider_config.selection_policy

        if selection_policy == "WEIGHTED_ROUND_ROBIN":
            return self._weighted_round_robin_selection(instances), instances
        elif selection_policy == "HEALTH_BASED":
            healthy_instances = self._filter_healthy_instances(instances)
            return min(healthy_instances, key=lambda x: x.priority), healthy_instances
        elif selection_policy == "FIRST_AVAILABLE":
            return instances[0], instances
        else:
            return min(instances, key=lambda x: x.priority), instances

    def _apply_load_balancing_strategy(
        self, instances: list[Any], selection_policy: Optional[str] = None
    ) -> Any:
        """Apply load balancing strategy to select instance."""
        selected, _ = self._rank_candidates(instances, selection_policy)
        return selected

    def _weighted_round_robin_selection(self, instances: list[Any]) -> Any:
        """Select instance using priority-first, then weighted selection."""
        sorted_instances = sorted(instances, key=lambda x: x.priority)
        highest_priority = sorted_instances[0].priority
        highest_priority_instances = [
            instance for instance in sorted_instances if instance.priority == highest_priority
        ]

        if len(highest_priority_instances) == 1:
            selected = highest_priority_instances[0]
            self._logger.debug(
                "Selected provider %s (priority %s, weight %s)",
                selected.name,
                selected.priority,
                selected.weight,
            )
            return selected

        selected = max(highest_priority_instances, key=lambda x: x.weight)
        self._logger.debug(
            "Selected provider %s (priority %s, weight %s) from %s candidates",
            selected.name,
            selected.priority,
            selected.weight,
            len(highest_priority_instances),
        )
        return selected

    def _filter_healthy_instances(self, instances: list[Any]) -> list[Any]:
        """Return candidate instances whose bounded, cached health probe reports ``healthy``.

        Raises ``NoHealthyProvidersError`` (a ``ValueError`` subclass) when no
        candidate is healthy so ``HEALTH_BASED`` never silently picks an
        unhealthy provider.
        """
        if not instances:
            raise ValueError("No provider instances available for selection")

        snapshots = self._health_prober.probe_many_sync([inst.name for inst in instances])
        healthy: list[Any] = []
        statuses: dict[str, str] = {}

        for instance in instances:
            snapshot = snapshots.get(instance.name)
            status = snapshot.status if snapshot is not None else "unknown"
            statuses[instance.name] = status
            if status == "healthy":
                healthy.append(instance)
            else:
                self._logger.warning(
                    "Excluding provider instance '%s' from HEALTH_BASED selection (status=%s)",
                    instance.name,
                    status,
                )

        if not healthy:
            summary = ", ".join(f"{inst.name} ({statuses[inst.name]})" for inst in instances)
            raise NoHealthyProvidersError(
                "No healthy provider instances available under HEALTH_BASED selection policy "
                f"(checked: {summary})",
                candidates=[inst.name for inst in instances],
            )

        return healthy

    def _health_based_selection(self, instances: list[Any]) -> Any:
        """Exclude unhealthy instances and select the lowest-priority healthy candidate."""
        healthy_instances = self._filter_healthy_instances(instances)
        return min(healthy_instances, key=lambda x: x.priority)

    # ------------------------------------------------------------------
    # API-compatibility helpers
    # ------------------------------------------------------------------

    def _find_compatible_providers(self, provider_api: str) -> list[Any]:
        """Find provider instances that support the specified API."""
        provider_config = self._get_provider_config()
        if not provider_config:
            return []

        compatible = []
        for provider in provider_config.providers:
            if not provider.enabled:
                continue
            if self._provider_supports_api(provider, provider_api):
                compatible.append(provider)
        return compatible

    def _provider_supports_api(self, provider: Any, api: str) -> bool:
        """Check if provider instance supports the specified API."""
        provider_config = self._get_provider_config()
        if not provider_config:
            return False
        provider_defaults = provider_config.provider_defaults.get(provider.type)
        effective_handlers = provider.get_effective_handlers(provider_defaults)

        if not isinstance(effective_handlers, dict):
            effective_handlers = {}

        if api in effective_handlers:
            return True

        if provider.capabilities and api in provider.capabilities:
            return True

        strategy = self._registry.get_strategy(provider.name)
        if strategy is not None and hasattr(strategy, "get_capabilities"):
            try:
                caps = strategy.get_capabilities()
                if caps.supported_apis:
                    return api in caps.supported_apis
            except Exception as exc:
                self._logger.warning(
                    "Failed to check capabilities for API '%s': %s",
                    api,
                    exc,
                )

        return True

    def _select_best_compatible_instance(self, instances: list[Any]) -> Any:
        """Select the best instance from compatible providers."""
        return min(instances, key=lambda x: x.priority)

    def _provider_supports_capabilities(self, strategy: Any, capabilities: List[str]) -> bool:
        """Check if provider strategy supports required capabilities."""
        if not capabilities:
            return True

        provider_capabilities = getattr(strategy, "supported_capabilities", [])
        return all(cap in provider_capabilities for cap in capabilities)

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------

    def _get_cli_override(self) -> Optional[str]:
        """Get CLI provider override from configuration."""
        return None  # CLI override handled at higher level

    def _get_provider_config(self) -> Optional[Any]:
        """Get provider configuration via the injected configuration port."""
        try:
            if self._config_port:
                return self._config_port.get_provider_config()
        except Exception as e:
            self._logger.debug("Failed to get provider configuration: %s", e)
        return None

    def _get_provider_instance_config(self, provider_name: str) -> Optional[Any]:
        """Get provider instance configuration by name."""
        provider_config = self._get_provider_config()
        if not provider_config:
            return None
        for provider in provider_config.providers:
            if provider.name == provider_name:
                return provider
        return None

    def _get_enabled_instances_by_type(self, provider_type: str) -> list[Any]:
        """Get all enabled provider instances of specified type."""
        provider_config = self._get_provider_config()
        if not provider_config:
            return []
        return [
            provider
            for provider in provider_config.providers
            if provider.type == provider_type and provider.enabled
        ]
