"""Init command handler for ORB configuration initialization."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional

from orb.config.platform_dirs import (
    get_config_location,
    get_logs_location,
    get_scripts_location,
    get_work_location,
)
from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.registry.cli_spec_registry import CLISpecRegistry
from orb.interface.init_provider_helpers import (
    _discover_infrastructure,
    _get_available_credential_sources,
    _get_credential_requirements,
    _get_provider_strategy,
    _prompt_operational_params,
    _test_provider_credentials,
    registry_or_none,
)

if TYPE_CHECKING:
    from orb.domain.base.ports.console_port import ConsolePort
    from orb.domain.base.ports.provider_registry_port import ProviderRegistryPort
    from orb.interface.provider_resource_release import ProviderInitResourceReleaser

logger = get_logger(__name__)


class _InitOptions(argparse.Namespace):
    """Provider options by CLI argument name; an option that was not given reads as ``None``."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return None


class InvalidInitInputError(ValueError):
    """A value given on the command line was rejected by the provider's validation."""


def _get_available_schedulers() -> list[dict[str, str]]:
    """Get available schedulers from registry."""
    from orb.infrastructure.scheduler.registration import register_all_scheduler_types
    from orb.infrastructure.scheduler.registry import get_scheduler_registry

    registry = get_scheduler_registry()
    scheduler_types = registry.get_available_types_with_registration(register_all_scheduler_types)

    seen: set[str] = set()
    schedulers = []
    for scheduler_type in scheduler_types:
        meta = registry.get_display_metadata(scheduler_type)
        display_name = meta["display_name"]
        if display_name not in seen:
            seen.add(display_name)
            schedulers.append({"type": scheduler_type, **meta})

    return schedulers


def _get_available_providers(registry: Any = None) -> list[dict[str, str]]:
    """Get available providers from provider registry."""
    try:
        if registry is None:
            return []
        registered_types = registry.get_registered_providers()
        providers = []
        for provider_type in sorted(registered_types):
            display_name = provider_type
            description = f"{provider_type.upper()} Provider"
            providers.append(
                {"type": provider_type, "display_name": display_name, "description": description}
            )

        return providers
    except Exception as exc:
        logger.warning("Could not list registered provider types: %s", exc)
        return []


def _get_default_config(
    args, registry: Any, used_provider_types: Optional[set[str]] = None
) -> Dict[str, Any]:
    """Get default configuration from args."""
    return build_default_config(
        registry,
        provider_type=args.provider_type,
        scheduler_type=args.scheduler or "default",
        options=vars(args),
        used_provider_types=used_provider_types,
    )


# Options the init parser defines directly (not through a provider spec).
_CORE_INIT_OPTIONS = frozenset({"subnet_ids", "security_group_ids", "fleet_role"})


def validate_init_options(options: Mapping[str, Any]) -> None:
    """Reject option names the ``orb init`` command does not define.

    The allowed names are the core init options plus every argument a registered
    provider spec adds to the init parser, so a new provider is picked up
    without a change here. Used for options that arrive from outside the command
    line (the REST init endpoint).
    """
    allowed = set(_CORE_INIT_OPTIONS)
    for spec in CLISpecRegistry.all().values():
        scratch = argparse.ArgumentParser(add_help=False)
        spec.add_arguments(scratch)
        allowed.update(vars(scratch.parse_args([])))
    for key in options:
        if key not in allowed:
            raise InvalidInitInputError(f"Unknown option: {key!r}")


def build_default_config(
    registry: Any,
    *,
    provider_type: Optional[str],
    scheduler_type: str,
    options: Mapping[str, Any],
    used_provider_types: Optional[set[str]] = None,
) -> Dict[str, Any]:
    """Build the non-interactive init configuration from plain values.

    ``options`` carries the provider options by their CLI argument names (for
    example ``aws_region``), so the command line and the REST API build the same
    configuration from the same values.
    """
    args = _InitOptions(**{**options, "provider_type": provider_type})
    # Get first available provider as default
    providers = _get_available_providers(registry)
    resolved_type = provider_type or (providers[0]["type"] if providers else None)
    if not resolved_type:
        raise ValueError("No providers registered. Install a provider plugin to continue.")
    provider_type = resolved_type
    if used_provider_types is not None:
        used_provider_types.add(provider_type)
    strategy_class = _get_provider_strategy(provider_type, registry=registry)
    infrastructure_defaults = (
        strategy_class.get_cli_infrastructure_defaults(args) if strategy_class is not None else {}
    )

    # Provider-agnostic config extraction. The strategy classmethod owns the
    # shape of the provider config block; the CLI spec registry contributes any
    # additional provider-specific keys (fleet_role, subscription_id, project
    # etc.) that the classmethod does not itself surface.  Neither source reads
    # global --region / --profile flags — those are AWS-scoped args and no
    # longer exist at the global CLI level.
    provider_config = (
        strategy_class.get_cli_provider_config(args) if strategy_class is not None else {}
    )
    spec = CLISpecRegistry.get_or_none(provider_type)
    if spec is not None:
        for key, value in spec.extract_config(args).items():
            if provider_config.get(key) in (None, ""):
                provider_config[key] = value

    _validate_cli_operational_params(strategy_class, provider_config)

    first_provider = {
        "type": provider_type,
        "config": provider_config,
        "infrastructure_defaults": infrastructure_defaults,
    }

    return {
        "scheduler_type": scheduler_type,
        "providers": [first_provider],
    }


def _validate_cli_operational_params(
    strategy_class: Optional[type], provider_config: Dict[str, Any]
) -> None:
    """Apply the provider's interactive input validation to values given as CLI arguments."""
    validate = getattr(strategy_class, "validate_operational_param", None)
    if validate is None or strategy_class is None:
        return
    for param in strategy_class.get_operational_requirements():
        value = provider_config.get(param)
        if value in (None, ""):
            continue
        error = validate(param, value, provider_config)
        if error:
            raise InvalidInitInputError(error)


def _create_directories(config_dir: Path, work_dir: Path, logs_dir: Path):
    """Create directory structure."""
    dirs = [
        config_dir,
        work_dir,
        work_dir / ".cache",
        logs_dir,
    ]

    for dir_path in dirs:
        dir_path.mkdir(parents=True, exist_ok=True)
        logger.info("Created directory: %s", dir_path)


def _fallback_provider_name(provider_type: str, provider_data: Dict[str, Any]) -> str:
    """Generate a provider instance name when the strategy is unavailable.

    Produces a short, stable, provider-agnostic identifier by hashing the
    non-empty config values.  This avoids encoding provider-specific field
    names (region, profile, project, …) into the base-layer fallback.
    """
    import hashlib

    config = provider_data.get("config", {})
    payload = json.dumps(config, sort_keys=True, default=str)
    digest = hashlib.sha256(payload.encode()).hexdigest()[:8]
    return f"{provider_type}_{digest}"


def _write_config_file(
    config_file: Path,
    user_config: Dict[str, Any],
    extra_paths: Optional[Dict[str, Any]] = None,
    registry: Any = None,
):
    """Write configuration file with multiple provider support."""
    # Process all providers
    providers_list = []
    default_provider_name: str | None = None
    for provider_data in user_config.get("providers", []):
        # provider_data["config"] is the opaque provider config dict produced by
        # get_cli_provider_config (or the interactive flow).  Pass it through
        # without unpacking provider-specific keys.
        provider_config: dict[str, Any] = dict(provider_data.get("config", {}))
        provider_type = provider_data["type"]

        # Resolve the strategy CLASS (best-effort; None if unavailable).
        # Used for name generation and for routing infrastructure defaults.
        # The classmethod-based inquiry methods require no instance and no
        # provider config on disk, so no scaffolding is needed here.
        strategy_class = None
        try:
            if registry is not None:
                strategy_class = _get_provider_strategy(provider_type, registry=registry)
        except Exception as exc:
            # Best-effort; fall back to generic name and all-defaults-in-template.
            logger.debug("Could not resolve provider strategy class: %s", exc)

        # Generate provider name via the strategy class so each provider type
        # can apply its own naming convention.  Fall back to the generic
        # AWS-style shape when no strategy class is available.
        if strategy_class is not None:
            try:
                provider_name = strategy_class.generate_provider_name(provider_config)
            except Exception:
                provider_name = _fallback_provider_name(provider_type, provider_data)
        else:
            provider_name = _fallback_provider_name(provider_type, provider_data)

        # Create provider instance
        provider_instance = {
            "name": provider_name,
            "type": provider_type,
            "enabled": True,
            "config": provider_config,
        }

        # Track default provider name — ProviderInstanceConfig has no "default" field
        if provider_data.get("is_default", False):
            default_provider_name = provider_name

        # Add template_defaults if infrastructure was discovered.
        # Promote all infrastructure_defaults to template_defaults except for keys
        # that belong in provider config — determined by the provider strategy.
        infrastructure_defaults = provider_data.get("infrastructure_defaults", {})
        if infrastructure_defaults:
            config_only_keys = (
                strategy_class.get_cli_extra_config_keys() if strategy_class is not None else set()
            )
            template_level = {
                k: v for k, v in infrastructure_defaults.items() if k not in config_only_keys
            }
            if template_level:
                provider_instance["template_defaults"] = template_level
            for key in config_only_keys:
                if key in infrastructure_defaults:
                    provider_instance.setdefault("config", {})[key] = infrastructure_defaults[key]

        providers_list.append(provider_instance)

    # Default to first provider if none explicitly marked
    if not default_provider_name and providers_list:
        default_provider_name = providers_list[0]["name"]

    provider_section: dict[str, Any] = {"providers": providers_list}
    if default_provider_name:
        provider_section["default_provider_instance"] = default_provider_name

    config: dict[str, Any] = {
        "scheduler": {"type": user_config["scheduler_type"]},
        "provider": provider_section,
    }

    from orb.infrastructure.scheduler.registry import get_scheduler_registry

    registry = get_scheduler_registry()
    extra = registry.get_extra_config_for_type(user_config["scheduler_type"])
    config["scheduler"].update(extra)

    # Persist non-default dir paths so the runtime picks them up without env vars
    if extra_paths:
        if "logs_dir" in extra_paths:
            config.setdefault("logging", {})["file_path"] = str(extra_paths["logs_dir"] / "orb.log")
        if "work_dir" in extra_paths:
            config.setdefault("storage", {}).setdefault("json_strategy", {})["base_path"] = str(
                extra_paths["work_dir"]
            )
        if "scripts_dir" in extra_paths:
            config["scripts_dir"] = str(extra_paths["scripts_dir"])

    with open(config_file, "w") as f:
        json.dump(config, f, indent=2)


def _copy_scripts(scripts_dir: Path):
    """Copy platform-specific scripts to scripts directory."""
    from orb.config.installation_detector import get_scripts_location

    try:
        scripts_src = get_scripts_location()

        if not scripts_src.exists():
            logger.warning(f"Scripts directory not found: {scripts_src}")
            return

        scripts_dir.mkdir(parents=True, exist_ok=True)

        is_windows = platform.system() == "Windows"
        extension = ".bat" if is_windows else ".sh"

        copied = 0
        for script in scripts_src.glob(f"*{extension}"):
            # Skip if source and destination are the same (development mode)
            dest_script = scripts_dir / script.name
            if script.resolve() == dest_script.resolve():
                continue
            shutil.copy2(script, dest_script)
            copied += 1

        if copied > 0:
            logger.info(f"Copied {copied} scripts to {scripts_dir}")

    except Exception as e:
        logger.warning(f"Failed to copy scripts: {e}", exc_info=True)


def _named_config_file(args) -> Optional[Path]:
    """The configuration file ``init`` is told to write.

    Precedence: ``--config``, then ``--config-dir`` (which has no named file), then
    ``ORB_CONFIG_FILE``. ``None`` means the platform location.
    """
    cli_file = getattr(args, "config", None)
    cli_file = cli_file if isinstance(cli_file, str) and cli_file else None
    if cli_file and args.config_dir:
        raise InvalidInitInputError("Use either --config or --config-dir, not both")
    named = cli_file or (None if args.config_dir else os.environ.get("ORB_CONFIG_FILE"))
    if not named:
        return None
    path = Path(named).expanduser().absolute()
    if path.is_dir():
        raise InvalidInitInputError(f"{path} is a directory; name the configuration file")
    return path


class InitHandlers:
    """CLI handler for ``orb init``.

    Init runs before any provider is configured, so the registry is a provider:
    each use resolves it where it always did, and a registry that cannot be
    resolved degrades to "no providers" instead of failing the command.
    """

    def __init__(
        self,
        console: ConsolePort,
        registry_provider: Callable[[], ProviderRegistryPort],
        releaser: ProviderInitResourceReleaser,
    ) -> None:
        self._console = console
        self._registry_provider = registry_provider
        self._releaser = releaser

    def _registry(self) -> Optional[ProviderRegistryPort]:
        return registry_or_none(self._registry_provider)

    async def handle(self, args) -> int:
        """Handle orb init command."""
        console = self._console
        used_provider_types: set[str] = set()
        try:
            named_file = _named_config_file(args)
            if named_file:
                config_dir = named_file.parent
            else:
                config_dir = Path(args.config_dir) if args.config_dir else get_config_location()
            # --config-dir puts work, logs and scripts beside the config directory
            run_dir = config_dir.parent if args.config_dir and not named_file else None
            work_dir = run_dir / "work" if run_dir else get_work_location()
            logs_dir = run_dir / "logs" if run_dir else get_logs_location()
            if getattr(args, "scripts_dir", None):
                scripts_dir = Path(args.scripts_dir)
            else:
                scripts_dir = run_dir / "scripts" if run_dir else get_scripts_location()
            config_file = named_file or config_dir / "config.json"

            # Check if already initialized
            if config_file.exists() and not args.force:
                console.error(f"Configuration already exists at {config_file}")
                console.info("  Use --force to reinitialize")
                console.info("")
                console.info("To view current config:")
                console.command("  orb config show")
                return 1

            # Get configuration
            if args.non_interactive:
                config = _get_default_config(
                    args, registry_or_none(self._registry_provider), used_provider_types
                )
            else:
                config = self._interactive_setup(used_provider_types)

            # Check if configuration was successful
            if not config:
                return 1

            # Create directories
            _create_directories(config_dir, work_dir, logs_dir)

            # Determine which dirs differ from platform defaults (came from env vars or --config-dir)
            default_logs = get_logs_location()
            default_work = get_work_location()
            default_scripts = get_scripts_location()
            extra_paths: dict = {}
            if logs_dir != default_logs:
                extra_paths["logs_dir"] = logs_dir
            if work_dir != default_work:
                extra_paths["work_dir"] = work_dir
            if scripts_dir != default_scripts:
                extra_paths["scripts_dir"] = scripts_dir

            # Write config file
            _write_config_file(
                config_file, config, extra_paths, registry_or_none(self._registry_provider)
            )

            # Copy platform-specific scripts
            _copy_scripts(scripts_dir)

            # Success message with separator
            console.separator(char="━", color="green")
            console.success("  ORB initialized successfully")
            console.separator(char="━", color="green")
            console.info("")  # Empty line
            console.info("Created:")
            console.info(f"  Config:  {config_file}")
            console.info(f"  Work:    {work_dir}")
            console.info(f"  Logs:    {logs_dir}")
            console.info(f"  Scripts: {scripts_dir}")
            console.info("")  # Empty line
            console.info("Next Steps:")
            console.command("  1. Generate templates: orb templates generate")
            console.command("  2. List templates:     orb templates list")
            console.command("  3. Show infrastructure: orb infrastructure show")
            console.command("  3. Show config:        orb config show")

            return 0

        except (KeyboardInterrupt, EOFError):
            console.error("\nInitialization cancelled.")
            return 1
        except InvalidInitInputError as e:
            console.error(str(e))
            logger.debug("Invalid init input: %s", e)
            return 1
        except Exception as e:
            console.error("Failed to initialize ORB")
            console.error(f"  {e}")
            console.info("")
            console.info("To retry:")
            console.command("  orb init --force")
            logger.error("Failed to initialize ORB: %s", e, exc_info=True)
            return 1
        finally:
            self._releaser.release(used_provider_types)

    def _interactive_setup(self, used_provider_types: Optional[set[str]] = None) -> Dict[str, Any]:
        """Interactive configuration setup.

        Every provider type the operator selects is added to ``used_provider_types``
        so the caller can release its init-scoped resources afterwards.
        """
        if used_provider_types is None:
            used_provider_types = set()
        console = self._console
        try:
            console.separator(char="=", color="cyan")
            console.info("  ORB Configuration Setup")
            console.separator(char="=", color="cyan")

            # Scheduler type
            console.info("")
            console.info("[1/4] Scheduler Type")
            console.separator(char="-", color="cyan")

            schedulers = _get_available_schedulers()
            for i, scheduler in enumerate(schedulers, 1):
                console.info(f"  ({i}) {scheduler['display_name']} - {scheduler['description']}")

            console.info("")
            scheduler_choice = input("  Select scheduler (1): ").strip() or "1"
            try:
                scheduler_type = schedulers[int(scheduler_choice) - 1]["type"]
            except (ValueError, IndexError):
                scheduler_type = "default"

            console.info("")
            console.separator(char="-", color="cyan")

            # Provider type
            console.info("")
            console.info("[2/4] Cloud Provider")
            console.separator(char="-", color="cyan")

            providers = _get_available_providers(self._registry())
            if not providers:
                raise ValueError("No providers registered. Install a provider plugin to continue.")
            for i, provider in enumerate(providers, 1):
                console.info(f"  ({i}) {provider['display_name']} - {provider['description']}")

            console.info("")
            provider_choice = input("  Select provider (1): ").strip() or "1"
            try:
                provider_type = providers[int(provider_choice) - 1]["type"]
            except (ValueError, IndexError):
                provider_type = providers[0]["type"]
            used_provider_types.add(provider_type)

            console.info("")
            console.separator(char="-", color="cyan")

            # Provider configuration
            console.info("")
            console.info("[3/4] Provider Configuration")
            console.separator(char="-", color="cyan")

            # pre-auth params (e.g. Azure tenant_id)
            auth_requirements = _get_credential_requirements(
                provider_type, registry=self._registry()
            )
            provider_config: Dict[str, Any] = {"type": provider_type}
            for param, info in auth_requirements.items():
                if info.get("required") or info.get("prompt"):
                    prompt = f"  {info['description']}: "
                    value = input(prompt).strip()
                    if value or info.get("required"):
                        provider_config[param] = value

            # select credentials
            console.info("  Discovering credential sources...")
            credential_sources = _get_available_credential_sources(
                provider_type, registry=self._registry()
            )

            console.info("")
            console.info("Available credentials:")
            for i, source in enumerate(credential_sources, 1):
                console.info(f"  ({i}) {source['description']}")

            choice = input("  Select credentials (1): ").strip() or "1"
            try:
                selected_source = credential_sources[int(choice) - 1]["name"]
            except (ValueError, IndexError):
                selected_source = None

            # test credentials (no region yet)
            console.info("")
            console.info("Testing credentials...")
            success, error_msg = _test_provider_credentials(
                provider_type, selected_source, registry=self._registry(), **provider_config
            )
            if success:
                console.success("Credentials verified successfully")
                if selected_source is not None:
                    source_entry = next(
                        (s for s in credential_sources if s["name"] == selected_source),
                        None,
                    )
                    if source_entry is not None:
                        provider_config.update(source_entry["config_delta"])
            else:
                console.error("[bold red]ERROR[/bold red] Authentication failed:")
                console.error(f"        {error_msg}")
                return {}

            # operational params (provider-specific, e.g. region, project, namespace)
            strategy_class = _get_provider_strategy(provider_type, registry=self._registry())
            op_params = _prompt_operational_params(
                strategy_class, console=console, provider_config=provider_config
            )
            provider_config.update(op_params)

            console.info("")
            console.separator(char="-", color="cyan")

            # Infrastructure discovery
            console.info("")
            console.info("[4/4] Infrastructure Discovery")
            console.separator(char="-", color="cyan")
            console.info("  Discover infrastructure for template defaults?")
            console.info(
                "  This will help create generic templates that work across provider setups."
            )
            console.info("")
            discover_choice = input("  Discover infrastructure? (Y/n): ").strip().lower()

            infrastructure_defaults = {}
            if discover_choice in ["", "y", "yes"]:
                registry = self._registry_provider()
                infrastructure_defaults = _discover_infrastructure(
                    provider_type, provider_config, registry, console
                )

            # Create first provider instance — provider_config is treated as opaque;
            # provider-specific layers unpack the individual keys they need.
            first_provider = {
                "type": provider_type,
                "config": {k: v for k, v in provider_config.items() if k != "type"},
                "infrastructure_defaults": infrastructure_defaults,
            }

            providers = [first_provider]

            # Multi-provider loop
            console.info("")
            console.separator(char="-", color="cyan")
            while True:
                console.info("")
                add_another = input("  Add another provider? (y/N): ").strip().lower()

                if add_another not in ["y", "yes"]:
                    break

                additional_provider = self._configure_additional_provider(used_provider_types)
                if additional_provider:
                    providers.append(additional_provider)

            console.info("")

            # Default provider selection (only when multiple providers configured)
            default_provider_index = 0
            if len(providers) > 1:
                console.separator(char="-", color="cyan")
                console.info("")
                console.info("Default Provider Selection")
                console.info("  Which provider should be used as the default?")
                console.info("")
                for i, p in enumerate(providers, 1):
                    config_summary = ", ".join(
                        f"{k}={v}" for k, v in p.get("config", {}).items() if v is not None
                    )
                    console.info(f"  ({i}) {p['type']} - {config_summary}")
                console.info("")
                default_choice = input("  Select default provider (1): ").strip() or "1"
                try:
                    default_provider_index = int(default_choice) - 1
                    if not (0 <= default_provider_index < len(providers)):
                        default_provider_index = 0
                except ValueError:
                    default_provider_index = 0
                console.info("")

            # Mark the default provider
            for i, p in enumerate(providers):
                p["is_default"] = i == default_provider_index

            return {
                "scheduler_type": scheduler_type,
                "providers": providers,
            }
        except KeyboardInterrupt:
            console.error("\n\nSetup cancelled by user")
            raise
        except EOFError:
            console.error("\n\nUnexpected end of input")
            console.info("  Run with --non-interactive for automated setup")
            raise

    def _configure_additional_provider(
        self, used_provider_types: Optional[set[str]] = None
    ) -> Optional[Dict[str, Any]]:
        """Configure an additional provider instance."""
        console = self._console
        try:
            console.info("")
            console.info("Additional Provider Configuration")
            console.separator(char="-", color="cyan")

            # Provider type
            providers = _get_available_providers(self._registry())
            if not providers:
                raise ValueError("No providers registered. Install a provider plugin to continue.")
            for i, provider in enumerate(providers, 1):
                console.info(f"  ({i}) {provider['display_name']} - {provider['description']}")

            console.info("")
            provider_choice = input("  Select provider (1): ").strip() or "1"
            try:
                provider_type = providers[int(provider_choice) - 1]["type"]
            except (ValueError, IndexError):
                provider_type = providers[0]["type"]
            if used_provider_types is not None:
                used_provider_types.add(provider_type)

            # Provider configuration
            console.info("")
            console.info("Provider Configuration")
            console.separator(char="-", color="cyan")

            # pre-auth params (e.g. Azure tenant_id)
            auth_requirements = _get_credential_requirements(
                provider_type, registry=self._registry()
            )
            provider_config: Dict[str, Any] = {"type": provider_type}
            for param, info in auth_requirements.items():
                if info.get("required") or info.get("prompt"):
                    prompt = f"  {info['description']}: "
                    value = input(prompt).strip()
                    if value or info.get("required"):
                        provider_config[param] = value

            # select credentials
            console.info("  Discovering credential sources...")
            credential_sources = _get_available_credential_sources(
                provider_type, registry=self._registry()
            )

            console.info("")
            console.info("Available credentials:")
            for i, source in enumerate(credential_sources, 1):
                console.info(f"  ({i}) {source['description']}")

            choice = input("  Select credentials (1): ").strip() or "1"
            try:
                selected_source = credential_sources[int(choice) - 1]["name"]
            except (ValueError, IndexError):
                selected_source = None

            # test credentials (no region yet)
            console.info("")
            console.info("Testing credentials...")
            success, error_msg = _test_provider_credentials(
                provider_type, selected_source, registry=self._registry(), **provider_config
            )
            if success:
                console.success("Credentials verified successfully")
                if selected_source is not None:
                    source_entry = next(
                        (s for s in credential_sources if s["name"] == selected_source),
                        None,
                    )
                    if source_entry is not None:
                        provider_config.update(source_entry["config_delta"])
            else:
                console.error(f"Authentication failed: {error_msg}")
                return None

            # operational params (provider-specific, e.g. region, project, namespace)
            strategy_class = _get_provider_strategy(provider_type, registry=self._registry())
            op_params = _prompt_operational_params(
                strategy_class, console=console, provider_config=provider_config
            )
            provider_config.update(op_params)

            # Infrastructure discovery
            console.info("")
            console.info("Infrastructure Discovery")
            console.separator(char="-", color="cyan")
            discover_choice = input("  Discover infrastructure? (Y/n): ").strip().lower()

            infrastructure_defaults = {}
            if discover_choice in ["", "y", "yes"]:
                registry = self._registry_provider()
                infrastructure_defaults = _discover_infrastructure(
                    provider_type, provider_config, registry, console
                )

            return {
                "type": provider_type,
                "config": {k: v for k, v in provider_config.items() if k != "type"},
                "infrastructure_defaults": infrastructure_defaults,
            }

        except KeyboardInterrupt:
            console.error("\nProvider configuration cancelled")
            return None
        except Exception as e:
            console.error(f"Failed to configure provider: {e}")
            return None
