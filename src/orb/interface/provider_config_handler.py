"""Provider configuration command handlers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict

from orb.application.dto.interface_response import InterfaceResponse
from orb.infrastructure.error.decorators import handle_interface_exceptions
from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.registry.cli_spec_registry import CLISpecRegistry

if TYPE_CHECKING:
    from orb.application.services.provider_registry_service import ProviderRegistryService
    from orb.config.managers.configuration_manager import ConfigurationManager
    from orb.domain.base.ports import ProviderSelectionPort
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser
    from orb.interface.response_formatting_service import ResponseFormattingService

logger = get_logger(__name__)


class ProviderConfigHandler:
    """CLI handlers for ``orb providers add|remove|update|set-default|get-default|get|show``.

    The selection port, formatter and registry are providers: each is reached
    inside a guarded block that reports a failure to resolve it as an error
    response, so resolution happens at the same point it always did.
    """

    def __init__(
        self,
        selection_provider: Callable[[], ProviderSelectionPort],
        formatter_provider: Callable[[], ResponseFormattingService],
        registry_provider: Callable[[], ProviderRegistryService],
        releaser: ProviderInitResourceReleaser,
        config_manager_provider: Callable[[], ConfigurationManager],
    ) -> None:
        self._selection_provider = selection_provider
        self._formatter_provider = formatter_provider
        self._registry_provider = registry_provider
        self._releaser = releaser
        self._config_manager_provider = config_manager_provider

    def _config_file(self) -> Path | None:
        """The configuration file this run loaded (``--config``, ``ORB_CONFIG_FILE`` or the default), if any."""
        source = self._config_manager_provider().get_source_config_file()
        return Path(source) if source else None

    @handle_interface_exceptions(context="provider_add", interface_type="cli")
    async def add(self, args) -> dict[str, Any]:
        """Handle orb providers add command."""
        provider_type = None
        try:
            config_file = self._config_file()
            if config_file is None:
                return {
                    "error": True,
                    "message": "No configuration found. Run 'orb init' first.",
                    "exit_code": 1,
                }

            with open(config_file) as f:
                config = json.load(f)

            provider_type = getattr(args, "provider_type", None)
            if not provider_type:
                return {
                    "error": True,
                    "message": "Provider type is required. Specify --provider-type.",
                    "exit_code": 1,
                }
            spec = CLISpecRegistry.get_or_none(provider_type)

            if spec is None:
                return {
                    "error": True,
                    "message": f"Unknown provider type: {provider_type}",
                    "exit_code": 1,
                }

            errors = spec.validate_add(args)
            if errors:
                return {"error": True, "message": errors[0], "exit_code": 1}

            provider_config = spec.extract_config(args)

            # Test credentials
            success, error = await self._test_provider_credentials(provider_type, provider_config)
            if not success:
                return {
                    "error": True,
                    "message": f"Credential test failed: {error}",
                    "exit_code": 1,
                }

            # Discover infrastructure if requested
            infrastructure_defaults = {}
            if args.discover:
                infrastructure_defaults = self._discover_infrastructure(
                    provider_type, provider_config
                )

            # Generate provider name
            provider_name = args.name or spec.generate_name(args)

            # Check if provider already exists
            existing_providers = config.get("provider", {}).get("providers", [])
            if any(p["name"] == provider_name for p in existing_providers):
                return {
                    "error": True,
                    "message": f"Provider '{provider_name}' already exists",
                    "exit_code": 1,
                }

            # Create provider instance
            provider_instance: dict[str, Any] = {
                "name": provider_name,
                "type": provider_type,
                "enabled": True,
                "config": provider_config,
            }

            if infrastructure_defaults:
                provider_instance["template_defaults"] = infrastructure_defaults

            config.setdefault("provider", {}).setdefault("providers", []).append(provider_instance)

            with open(config_file, "w") as f:
                json.dump(config, f, indent=2)

            return {"message": "Provider added", "provider": provider_name}

        except Exception as e:
            logger.error("Failed to add provider: %s", e, exc_info=True)
            return {"error": True, "message": f"Failed to add provider: {e}", "exit_code": 1}
        finally:
            if provider_type:
                self._releaser.release({provider_type})

    @handle_interface_exceptions(context="provider_remove", interface_type="cli")
    async def remove(self, args) -> dict[str, Any]:
        """Handle orb providers remove command."""
        try:
            config_file = self._config_file()
            if config_file is None:
                return {"error": True, "message": "No configuration found", "exit_code": 1}

            with open(config_file) as f:
                config = json.load(f)

            providers = config.get("provider", {}).get("providers", [])
            original_count = len(providers)

            providers[:] = [p for p in providers if p["name"] != args.provider_name]

            if len(providers) == original_count:
                return {
                    "error": True,
                    "message": f"Provider '{args.provider_name}' not found",
                    "exit_code": 1,
                }

            if len(providers) == 0:
                return {"error": True, "message": "Cannot remove last provider", "exit_code": 1}

            with open(config_file, "w") as f:
                json.dump(config, f, indent=2)

            return {"message": "Provider removed", "provider": args.provider_name}

        except Exception as e:
            logger.error("Failed to remove provider: %s", e, exc_info=True)
            return {"error": True, "message": f"Failed to remove provider: {e}", "exit_code": 1}

    @handle_interface_exceptions(context="provider_update", interface_type="cli")
    async def update(self, args) -> dict[str, Any]:
        """Handle orb providers update command."""
        provider_type = ""
        try:
            config_file = self._config_file()
            if config_file is None:
                return {"error": True, "message": "No configuration found", "exit_code": 1}

            with open(config_file) as f:
                config = json.load(f)

            providers = config.get("provider", {}).get("providers", [])
            provider = None
            for p in providers:
                if p["name"] == args.provider_name:
                    provider = p
                    break

            if not provider:
                return {
                    "error": True,
                    "message": f"Provider '{args.provider_name}' not found",
                    "exit_code": 1,
                }

            # Infer provider type from stored record
            provider_type = provider.get("type") or ""
            spec = CLISpecRegistry.get_or_none(provider_type)

            provider_config = provider.get("config", {})

            if spec is None:
                return {
                    "error": True,
                    "message": f"Unknown provider type '{provider_type}'. No CLI spec registered.",
                    "exit_code": 1,
                }
            partial = spec.extract_partial_config(args)
            if not partial:
                return {"error": True, "message": "No updates specified.", "exit_code": 1}
            provider_config.update(partial)

            # Test updated credentials
            success, error = await self._test_provider_credentials(provider_type, provider_config)
            if not success:
                return {
                    "error": True,
                    "message": f"Credential test failed: {error}",
                    "exit_code": 1,
                }

            with open(config_file, "w") as f:
                json.dump(config, f, indent=2)

            return {"message": "Provider updated", "provider": args.provider_name}

        except Exception as e:
            logger.error("Failed to update provider: %s", e, exc_info=True)
            return {"error": True, "message": f"Failed to update provider: {e}", "exit_code": 1}
        finally:
            if provider_type:
                self._releaser.release({provider_type})

    @handle_interface_exceptions(context="provider_set_default", interface_type="cli")
    async def set_default(self, args) -> dict[str, Any]:
        """Handle orb providers set-default command."""
        try:
            config_file = self._config_file()
            if config_file is None:
                return {"error": True, "message": "No configuration found", "exit_code": 1}

            with open(config_file) as f:
                config = json.load(f)

            providers = config.get("provider", {}).get("providers", [])
            if not any(p["name"] == args.provider_name for p in providers):
                return {
                    "error": True,
                    "message": f"Provider '{args.provider_name}' not found",
                    "exit_code": 1,
                }

            config.setdefault("provider", {})["default_provider"] = args.provider_name

            with open(config_file, "w") as f:
                json.dump(config, f, indent=2)

            return {"message": "Default provider set", "provider": args.provider_name}

        except Exception as e:
            logger.error("Failed to set default provider: %s", e, exc_info=True)
            return {
                "error": True,
                "message": f"Failed to set default provider: {e}",
                "exit_code": 1,
            }

    @handle_interface_exceptions(context="provider_get_default", interface_type="cli")
    async def get_default(self, args) -> dict[str, Any]:
        """Handle orb providers get-default command."""
        try:
            config_file = self._config_file()
            if config_file is None:
                return {"error": True, "message": "No configuration found", "exit_code": 1}

            with open(config_file) as f:
                config = json.load(f)

            default_provider = config.get("provider", {}).get("default_provider")

            if default_provider:
                return {"default_provider": default_provider, "explicit": True}
            else:
                providers = config.get("provider", {}).get("providers", [])
                if providers:
                    return {"default_provider": providers[0]["name"], "explicit": False}
                else:
                    return {"error": True, "message": "No providers configured", "exit_code": 1}

        except Exception as e:
            logger.error("Failed to get default provider: %s", e, exc_info=True)
            return {
                "error": True,
                "message": f"Failed to get default provider: {e}",
                "exit_code": 1,
            }

    @handle_interface_exceptions(context="provider_get", interface_type="cli")
    async def get(self, args) -> dict[str, Any]:
        """Handle orb providers get command."""
        try:
            provider_name = getattr(args, "name", None) or getattr(args, "provider_name", None)
            if not provider_name:
                return {"error": True, "message": "Provider name is required", "exit_code": 1}

            config_file = self._config_file()
            if config_file is None:
                return {"error": True, "message": "No configuration found", "exit_code": 1}

            with open(config_file) as f:
                config = json.load(f)

            providers = config.get("provider", {}).get("providers", [])
            provider = next((p for p in providers if p["name"] == provider_name), None)
            if not provider:
                return {
                    "error": True,
                    "message": f"Provider '{provider_name}' not found",
                    "exit_code": 1,
                }

            return {"provider": provider}

        except Exception as e:
            logger.error("Failed to get provider: %s", e, exc_info=True)
            return {"error": True, "message": f"Failed to get provider: {e}", "exit_code": 1}

    def _with_supported_operations(self, response: InterfaceResponse) -> InterfaceResponse:
        """Add the operations the provider instance declares, when its strategy is available."""
        data = response.data
        if not isinstance(data, dict) or not data.get("name"):
            return response
        try:
            capabilities = self._selection_provider().get_strategy_capabilities(data["name"])
            operations = [
                str(getattr(op, "value", op))
                for op in getattr(capabilities, "supported_operations", [])
            ]
        except Exception as exc:  # the detail view must not fail because a strategy is unavailable
            logger.debug("Could not read supported operations for %s: %s", data["name"], exc)
            return response
        if capabilities is None:
            return response
        return InterfaceResponse(
            data={**data, "supported_operations": operations}, exit_code=response.exit_code
        )

    async def show(self, args) -> dict[str, Any] | InterfaceResponse:
        """Handle orb providers show command."""
        try:
            formatter = self._formatter_provider()
            config_file = self._config_file()
            if config_file is None:
                return formatter.format_error("No configuration found")

            with open(config_file) as f:
                config = json.load(f)

            providers = config.get("provider", {}).get("providers", [])

            def _build_provider_dict(p: dict) -> dict[str, Any]:
                spec = CLISpecRegistry.get_or_none(p.get("type", ""))
                display_config: dict[str, Any]
                if spec is not None:
                    display_config = dict(spec.format_display(p.get("config", {})))
                else:
                    display_config = p.get("config", {})
                result: dict[str, Any] = {
                    "name": p["name"],
                    "type": p["type"],
                    "enabled": p.get("enabled", True),
                    "config": display_config,
                }
                if p.get("template_defaults"):
                    result["template_defaults"] = p["template_defaults"]
                return result

            if args.provider_name:
                provider = next((p for p in providers if p["name"] == args.provider_name), None)
                if not provider:
                    return formatter.format_error(f"Provider '{args.provider_name}' not found")
                return self._with_supported_operations(
                    formatter.format_provider_detail(_build_provider_dict(provider))
                )
            else:
                default_provider = config.get("provider", {}).get("default_provider")
                if default_provider:
                    for p in providers:
                        if p["name"] == default_provider:
                            return self._with_supported_operations(
                                formatter.format_provider_detail(_build_provider_dict(p))
                            )
                if providers:
                    return self._with_supported_operations(
                        formatter.format_provider_detail(_build_provider_dict(providers[0]))
                    )
                return formatter.format_error("No providers configured")

        except Exception as e:
            logger.error("Failed to show provider: %s", e, exc_info=True)
            return formatter.format_error(f"Failed to show provider: {e}")

    async def _test_provider_credentials(
        self, provider_type: str, credential_config: dict
    ) -> tuple[bool, str]:
        """Test provider credentials via the provider strategy.

        Prefers an async ``test_credentials_async`` when the strategy provides
        one (Azure, AWS) so the real credential I/O never blocks this handler's
        event loop; falls back to the sync ``test_credentials`` otherwise.
        """
        try:
            registry_service = self._registry_provider()

            if not registry_service.ensure_provider_registered(provider_type):
                return False, f"Provider type not supported: {provider_type}"

            strategy = registry_service.get_or_create_strategy(provider_type, credential_config)

            if strategy is None:
                return False, f"Failed to create strategy for provider type: {provider_type}"

            test_credentials_async = getattr(strategy, "test_credentials_async", None)
            if test_credentials_async is not None:
                result = await test_credentials_async()
            else:
                result = strategy.test_credentials()
            if result.get("success", False):
                return True, ""
            return False, result.get("error", "Unknown error")
        except Exception as e:
            return False, str(e)

    def _discover_infrastructure(
        self, provider_type: str, provider_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Discover infrastructure using provider strategy."""
        try:
            registry_service = self._registry_provider()

            if not registry_service.ensure_provider_registered(provider_type):
                logger.warning("Failed to register provider type: %s", provider_type)
                return {}

            strategy = registry_service.get_or_create_strategy(provider_type, provider_config)

            if hasattr(strategy, "discover_infrastructure_interactive"):
                full_config = {"type": provider_type, "config": provider_config}
                return strategy.discover_infrastructure_interactive(full_config)
            else:
                logger.info(
                    "Infrastructure discovery not supported for provider type: %s", provider_type
                )
                return {}

        except Exception as e:
            logger.error("Failed to discover infrastructure: %s", e, exc_info=True)
            return {}
