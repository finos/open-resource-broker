"""Infrastructure command handlers for CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, List

from orb.infrastructure.error.decorators import handle_interface_exceptions
from orb.infrastructure.registry.cli_spec_registry import CLISpecRegistry

if TYPE_CHECKING:
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.domain.base.ports.provider_discovery_port import ProviderDiscoveryPort
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser


class InfrastructureHandlers:
    """CLI handlers for ``orb infrastructure discover|show|validate``.

    The discovery port and console are providers: the helpers that use them
    resolve them inside a guarded block and report a failure for that provider.
    """

    def __init__(
        self,
        discovery_provider: Callable[[], ProviderDiscoveryPort],
        console_provider: Callable[[], ConsolePort],
        registry_service: ProviderRegistryService,
        releaser: ProviderInitResourceReleaser,
        config_manager_provider: Callable[[], ConfigurationManager],
    ) -> None:
        self._discovery_provider = discovery_provider
        self._console_provider = console_provider
        self._registry_service = registry_service
        self._releaser = releaser
        self._config_manager_provider = config_manager_provider

    @handle_interface_exceptions(context="infrastructure_discover", interface_type="cli")
    async def discover(self, args) -> Dict[str, Any]:
        """Handle orb infrastructure discover command."""
        providers: List[Dict[str, Any]] = []
        try:
            if args.provider_name:
                providers = [self._get_provider_config(args.provider_name)]
            else:
                providers = self._get_active_providers_with_overrides()

            results = []
            for provider in providers:
                result = await self._discover_provider_infrastructure(provider, args)
                results.append(result)

            return {
                "status": "success",
                "providers": results,
            }

        except Exception as e:
            return {
                "error": f"Infrastructure discovery failed: {e}",
                "status": "error",
            }
        finally:
            self._release_provider_caches(providers)

    @handle_interface_exceptions(context="infrastructure_show", interface_type="cli")
    async def show(self, args) -> Dict[str, Any]:
        """Handle orb infrastructure show command."""
        try:
            if args.provider_name:
                providers = [self._get_provider_config(args.provider_name)]
            else:
                providers = self._get_active_providers_with_overrides()

            provider_data = []
            for provider in providers:
                self._show_provider_infrastructure(provider)
                provider_data.append(provider)

            return {"status": "success", "providers": provider_data}

        except Exception as e:
            return {
                "error": f"Failed to show infrastructure: {e}",
                "status": "error",
            }

    @handle_interface_exceptions(context="infrastructure_validate", interface_type="cli")
    async def validate(self, args) -> Dict[str, Any]:
        """Handle orb infrastructure validate command."""
        providers: List[Dict[str, Any]] = []
        try:
            if args.provider_name:
                providers = [self._get_provider_config(args.provider_name)]
            else:
                providers = self._get_active_providers_with_overrides()

            results = []
            for provider in providers:
                result = await self._validate_provider_infrastructure(provider)
                results.append(result)

            return {
                "status": "success",
                "providers": results,
            }

        except Exception as e:
            return {
                "error": f"Infrastructure validation failed: {e}",
                "status": "error",
            }
        finally:
            self._release_provider_caches(providers)

    def _release_provider_caches(self, providers: List[Dict[str, Any]]) -> None:
        """Release credentials and clients the providers cached while being queried."""
        provider_types = {str(p["type"]) for p in providers if p.get("type")}
        self._releaser.release(provider_types)

    async def _discover_provider_infrastructure(
        self, provider: Dict[str, Any], args
    ) -> Dict[str, Any]:
        """Discover infrastructure for a provider using strategy pattern."""
        try:
            provider_strategy = self._discovery_provider()

            # Pass CLI args to the provider strategy
            provider_with_args = {**provider, "cli_args": args}

            # Use the provider strategy to discover infrastructure
            return provider_strategy.discover_infrastructure(provider_with_args)

        except Exception as e:
            self._console_provider().error(
                f"Failed to discover infrastructure for {provider['name']}: {e}"
            )
            return {"provider": provider["name"], "error": str(e)}

    def _show_provider_infrastructure(self, provider: Dict[str, Any]) -> None:
        """Show infrastructure configuration for a provider."""
        console = self._console_provider()
        console.info(f"\nProvider: {provider['name']}")
        console.info(f"Type: {provider['type']}")

        config = provider.get("config", {})
        if config:
            provider_type = provider.get("type", "")
            spec = CLISpecRegistry.get_or_none(provider_type)
            if spec is not None:
                for label, value in spec.format_display(config):
                    console.info(f"{label}: {value}")
            else:
                for key, value in config.items():
                    label = key.replace("_", " ").title()
                    console.info(f"{label}: {value}")

        template_defaults = provider.get("template_defaults", {})
        if template_defaults:
            console.info("\nInfrastructure Defaults:")
            for key, value in template_defaults.items():
                label = key.replace("_", " ").title()
                if isinstance(value, list):
                    console.info(f"  {label} ({len(value)}):")
                    for item in value:
                        console.info(f"    - {item}")
                else:
                    console.info(f"  {label}: {value}")
        else:
            console.info("\nNo infrastructure defaults configured")
            console.info("To configure infrastructure defaults:")
            console.info("  1. Run: orb init")
            console.info("  2. Or run: orb infra discover (to see available infrastructure)")
            console.info("  3. Then manually add template_defaults to your provider config")

        console.separator(char="-")

    async def _validate_provider_infrastructure(self, provider: Dict[str, Any]) -> Dict[str, Any]:
        """Validate infrastructure for a provider using strategy pattern."""
        try:
            provider_strategy = self._discovery_provider()

            # Check if provider strategy supports infrastructure validation
            if hasattr(provider_strategy, "validate_infrastructure"):
                return provider_strategy.validate_infrastructure(provider)
            else:
                self._console_provider().info(
                    f"Infrastructure validation not supported for provider: {provider['name']}"
                )
                return {
                    "provider": provider["name"],
                    "error": "Infrastructure validation not supported",
                }

        except Exception as e:
            self._console_provider().error(
                f"Failed to validate infrastructure for {provider['name']}: {e}"
            )
            return {"provider": provider["name"], "error": str(e)}

    def _config_file(self) -> Path | None:
        """The configuration file this run loaded (``--config``, ``ORB_CONFIG_FILE`` or the default), if any."""
        source = self._config_manager_provider().get_source_config_file()
        return Path(source) if source else None

    def _get_active_providers(self) -> List[Dict[str, Any]]:
        """Get all active providers from configuration."""
        config_file = self._config_file()

        if config_file is None:
            registry_service = self._registry_service
            registered_types = registry_service.get_registered_provider_types()
            if not registered_types:
                raise RuntimeError(
                    "No providers are registered. Run 'orb init' to configure a provider."
                )
            default_type = registered_types[0]
            return [
                {
                    "name": "default",
                    "type": default_type,
                }
            ]

        with open(config_file) as f:
            config_dict = json.load(f)

        provider_config = config_dict.get("provider", {})
        providers = provider_config.get("providers", [])

        # Return enabled providers
        active_providers = []
        for provider in providers:
            if provider.get("enabled", True):
                active_providers.append(provider)

        if not active_providers:
            registry_service = self._registry_service
            registered_types = registry_service.get_registered_provider_types()
            if not registered_types:
                raise RuntimeError(
                    "No providers are registered. Run 'orb init' to configure a provider."
                )
            default_type = registered_types[0]
            active_providers = [
                {
                    "name": "default",
                    "type": default_type,
                }
            ]

        return active_providers

    def _get_active_providers_with_overrides(self) -> List[Dict[str, Any]]:
        """Get active providers with provider-name and provider-type overrides applied.

        Provider-name and provider-type filtering is a per-operation concern handled
        by each orchestrator's Input DTO.  Provider-specific config key overrides
        (e.g. AWS region, AWS profile) are not applied here because they are
        provider-scoped and do not belong in the provider-agnostic interface layer.
        """
        return self._get_active_providers()

    def _get_provider_config(self, provider_name: str) -> Dict[str, Any]:
        """Get configuration for specific provider."""
        active_providers = self._get_active_providers()

        for provider in active_providers:
            if provider["name"] == provider_name:
                return provider

        raise ValueError(f"Provider '{provider_name}' not found in configuration")
