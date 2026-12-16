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

from typing import Any, List, Mapping, Optional

from orb.application.services.provider_health_prober import (
    ProviderHealthProber,
    ProviderHealthSnapshot,
)
from orb.domain.base.ports.provider_config_port import ProviderConfigPort
from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
from orb.domain.base.results import ProviderSelectionResult
from orb.infrastructure.logging.logger import get_logger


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

        effective_provider = provider_name or self._get_cli_override()
        if effective_provider:
            return self._select_by_cli_override(template, effective_provider, logger)

        if hasattr(template, "provider_name") and template.provider_name:
            return self._select_by_explicit_provider(template, logger)

        if hasattr(template, "provider_type") and template.provider_type:
            return self._select_by_provider_type(template, logger)

        if hasattr(template, "provider_api") and template.provider_api:
            return self._select_by_api_capability(template, logger)

        return self._select_default_provider(template, logger)

    async def select_provider_for_template_async(
        self, template: Any, provider_name: Optional[str] = None, logger: Optional[Any] = None
    ) -> ProviderSelectionResult:
        """Async non-blocking variant of ``select_provider_for_template``."""
        if logger:
            logger.info(
                "Selecting provider for template: %s", getattr(template, "template_id", "unknown")
            )

        effective_provider = provider_name or self._get_cli_override()
        if effective_provider:
            return self._select_by_cli_override(template, effective_provider, logger)

        if hasattr(template, "provider_name") and template.provider_name:
            return self._select_by_explicit_provider(template, logger)

        provider_config = self._get_provider_config()
        policy = getattr(provider_config, "selection_policy", None) if provider_config else None

        if hasattr(template, "provider_type") and template.provider_type:
            instances = self._get_enabled_instances_by_type(template.provider_type)
            if not instances:
                raise ValueError(
                    f"No enabled instances found for provider type '{template.provider_type}'"
                )
            snapshots = (
                await self._health_prober.probe_many_async([inst.name for inst in instances])
                if policy == "HEALTH_BASED"
                else None
            )
            return self._finish_provider_type_selection(
                template.provider_type, instances, logger, policy=policy, snapshots=snapshots
            )

        if hasattr(template, "provider_api") and template.provider_api:
            compatible = self._find_compatible_providers(template.provider_api)
            if not compatible:
                raise ValueError(f"No providers support API '{template.provider_api}'")
            snapshots = (
                await self._health_prober.probe_many_async([inst.name for inst in compatible])
                if policy == "HEALTH_BASED"
                else None
            )
            return self._finish_api_capability_selection(
                template.provider_api, compatible, logger, policy=policy, snapshots=snapshots
            )

        snapshots = None
        if provider_config and policy == "HEALTH_BASED":
            enabled = [p for p in provider_config.providers if p.enabled]
            if enabled:
                snapshots = await self._health_prober.probe_many_async([p.name for p in enabled])
        return self._select_default_provider(template, logger, snapshots=snapshots)

    def select_active_provider(
        self,
        logger: Optional[Any] = None,
        *,
        provider_name: Optional[str] = None,
        provider_type: Optional[str] = None,
        check_health: bool = True,
    ) -> ProviderSelectionResult:
        """Select active provider instance from configuration.

        Precedence:
        1. provider_name argument — exact instance lookup.
        2. provider_type argument — filter active instances by type,
           then apply load-balancing over the filtered set.
        3. Default behaviour — load-balance across all active instances.

        ``check_health=False`` skips health probing under ``HEALTH_BASED`` (used
        on stop/return paths so degraded provider APIs do not block release).
        """
        return self._resolve_active_provider(
            logger,
            provider_name=provider_name,
            provider_type=provider_type,
            check_health=check_health,
            snapshots=None,
        )

    async def select_active_provider_async(
        self,
        logger: Optional[Any] = None,
        *,
        provider_name: Optional[str] = None,
        provider_type: Optional[str] = None,
        check_health: bool = True,
    ) -> ProviderSelectionResult:
        """Async non-blocking variant of ``select_active_provider``."""
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None
        if not provider_name and check_health:
            provider_config = self._get_provider_config()
            if provider_config and provider_config.selection_policy == "HEALTH_BASED":
                active = provider_config.get_active_providers()
                candidates = (
                    [p for p in active if p.type == provider_type] if provider_type else active
                )
                if candidates:
                    snapshots = await self._health_prober.probe_many_async(
                        [p.name for p in candidates]
                    )
        return self._resolve_active_provider(
            logger,
            provider_name=provider_name,
            provider_type=provider_type,
            check_health=check_health,
            snapshots=snapshots,
        )

    def _resolve_active_provider(
        self,
        logger: Optional[Any],
        *,
        provider_name: Optional[str],
        provider_type: Optional[str],
        check_health: bool,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]],
    ) -> ProviderSelectionResult:
        if logger:
            logger.debug("Selecting active provider using selection policy")

        if provider_name:
            provider_instance = self._get_provider_instance_config(provider_name)
            if not provider_instance:
                raise ValueError(f"Provider instance '{provider_name}' not found in configuration")
            if not provider_instance.enabled:
                raise ValueError(f"Provider instance '{provider_name}' is disabled")
            if logger:
                logger.info("Selected provider by name override: %s", provider_name)
            return ProviderSelectionResult(
                provider_type=provider_instance.type,
                provider_name=provider_name,
                selection_reason="CLI name override (--provider-name)",
                confidence=1.0,
            )

        provider_config = self._get_provider_config()
        if not provider_config:
            raise ValueError("No provider configuration available")

        active_providers = provider_config.get_active_providers()
        if not active_providers:
            raise ValueError("No active providers found in configuration")

        policy = provider_config.selection_policy

        if provider_type:
            filtered = [p for p in active_providers if p.type == provider_type]
            if not filtered:
                raise ValueError(f"No active providers of type '{provider_type}'")
            if len(filtered) == 1 and (policy != "HEALTH_BASED" or not check_health):
                selected = filtered[0]
                eligible = filtered
                reason = f"CLI type override (--provider-type {provider_type}) single_active_match"
            else:
                selected, eligible = self._rank_candidates(
                    filtered,
                    policy,
                    check_health=check_health,
                    snapshots=snapshots,
                )
                reason = (
                    f"CLI type override (--provider-type {provider_type}) "
                    f"load_balanced_{policy.lower()}"
                )
            if logger:
                logger.info(
                    "Selected provider by type override '%s': %s", provider_type, selected.name
                )
            return ProviderSelectionResult(
                provider_type=selected.type,
                provider_name=selected.name,
                selection_reason=reason,
                confidence=1.0,
                alternatives=[p.name for p in eligible if p.name != selected.name],
            )

        if len(active_providers) == 1 and (policy != "HEALTH_BASED" or not check_health):
            selected = active_providers[0]
            eligible = active_providers
            reason = "single_active_provider"
        else:
            selected, eligible = self._rank_candidates(
                active_providers,
                policy,
                check_health=check_health,
                snapshots=snapshots,
            )
            reason = f"load_balanced_{policy.lower()}"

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
        return self._finish_provider_type_selection(provider_type, instances, logger)

    def _finish_provider_type_selection(
        self,
        provider_type: str,
        instances: list[Any],
        logger: Optional[Any],
        *,
        policy: Optional[str] = None,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None,
    ) -> ProviderSelectionResult:
        selected_instance, eligible_instances = self._rank_candidates(
            instances, policy, snapshots=snapshots
        )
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
        return self._finish_api_capability_selection(
            provider_api, compatible_instances, logger, policy=policy
        )

    def _finish_api_capability_selection(
        self,
        provider_api: str,
        compatible_instances: list[Any],
        logger: Optional[Any],
        *,
        policy: Optional[str] = None,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None,
    ) -> ProviderSelectionResult:
        if policy == "HEALTH_BASED":
            selected_instance, eligible_instances = self._rank_candidates(
                compatible_instances, "HEALTH_BASED", snapshots=snapshots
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
        self,
        template: Any,
        logger: Optional[Any],
        *,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None,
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

            typed_candidates = (
                [p for p in enabled_instances if p.type == default_provider_type]
                if default_provider_type
                else []
            )
            candidates = typed_candidates or enabled_instances
            configured_default = (
                next((p for p in enabled_instances if p.name == default_provider_instance), None)
                if default_provider_instance
                else None
            )

            probe_names = [p.name for p in candidates]
            if configured_default is not None and configured_default.name not in probe_names:
                probe_names.append(configured_default.name)
            resolved_snapshots = (
                snapshots
                if snapshots is not None
                else self._health_prober.probe_many_sync(probe_names)
            )

            default_snap = (
                resolved_snapshots.get(configured_default.name)
                if configured_default is not None
                else None
            )
            if configured_default is not None and default_snap and default_snap.status == "healthy":
                selected_default = configured_default
            else:
                healthy_candidates = self._filter_healthy_instances(
                    candidates, snapshots=resolved_snapshots
                )
                selected_default = min(healthy_candidates, key=lambda x: x.priority)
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
        self,
        instances: list[Any],
        selection_policy: Optional[str] = None,
        *,
        check_health: bool = True,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None,
    ) -> tuple[Any, list[Any]]:
        """Select a provider instance and return ``(selected, eligible_candidates)``."""
        if not instances:
            raise ValueError("No provider instances available for selection")

        provider_config = self._get_provider_config()
        if not selection_policy and provider_config:
            selection_policy = provider_config.selection_policy

        if selection_policy == "WEIGHTED_ROUND_ROBIN":
            return self._weighted_round_robin_selection(instances), instances
        if selection_policy == "HEALTH_BASED" and check_health:
            healthy_instances = self._filter_healthy_instances(instances, snapshots=snapshots)
            return min(healthy_instances, key=lambda x: x.priority), healthy_instances
        if selection_policy == "FIRST_AVAILABLE":
            return instances[0], instances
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

    def _filter_healthy_instances(
        self,
        instances: list[Any],
        *,
        snapshots: Optional[Mapping[str, ProviderHealthSnapshot]] = None,
    ) -> list[Any]:
        """Return healthy candidate instances, or fail open to the priority pick with a warning."""
        if not instances:
            raise ValueError("No provider instances available for selection")

        resolved_snapshots = (
            snapshots
            if snapshots is not None
            else self._health_prober.probe_many_sync([inst.name for inst in instances])
        )
        healthy: list[Any] = []
        statuses: dict[str, str] = {}

        for instance in instances:
            snapshot = resolved_snapshots.get(instance.name)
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
            fallback = min(instances, key=lambda x: x.priority)
            summary = ", ".join(f"{inst.name} ({statuses[inst.name]})" for inst in instances)
            self._logger.warning(
                "No healthy provider instances available under HEALTH_BASED selection policy "
                "(checked: %s); falling back to priority pick '%s'",
                summary,
                fallback.name,
            )
            return [fallback]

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
