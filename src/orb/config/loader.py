"""Configuration loading utilities."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Protocol, TypeVar

from orb.config.schemas import AppConfig, validate_config
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.utilities.json_utils import safe_json_dumps, safe_json_loads

T = TypeVar("T")


class SchedulerDirectorySource(Protocol):
    """The part of the configuration manager the loader needs: scheduler directory lookup."""

    def get_scheduler_directory(self, file_type: str) -> Optional[str]:
        pass


# Use lazy import to avoid circular dependency
def _get_logger():
    """Lazy import of logger to avoid circular dependency."""
    from orb.infrastructure.logging.logger import get_logger

    return get_logger(__name__)


# Create logger instance lazily
logger = None


def get_config_logger():
    """Get logger instance with lazy initialization."""
    global logger
    if logger is None:
        logger = _get_logger()
    return logger


class ConfigurationLoader:
    """
    Configuration loader that handles loading from multiple sources.

    This class is responsible for loading configuration from:
    - Environment variables
    - Configuration files
    - Legacy configuration files
    - Default values

    It provides a centralized interface for loading configuration with:
    - Type safety through dataclasses
    - Support for legacy and new configuration formats
    - Environment variable overrides
    - Configuration validation
    """

    # Default configuration file name
    DEFAULT_CONFIG_FILENAME = "default_config.json"

    @classmethod
    def load(
        cls,
        config_path: Optional[str] = None,
        config_manager: Optional[SchedulerDirectorySource] = None,
    ) -> Dict[str, Any]:
        """
        Load configuration from multiple sources with correct precedence.

        Precedence order (highest to lowest):
        1. Environment variables (highest precedence)
        2. Explicit config file (if config_path provided, else ORB_CONFIG_FILE,
           ORB_CONFIG_DIR, the platform directory, then ~/.orb)
        3. Scheduler-provided config directory/config.json
        4. config/config.json (fallback)
        5. Legacy configuration (awsprov_config.json, awsprov_templates.json)
        6. default_config.json (lowest precedence)

        Args:
            config_path: Optional path to configuration file

        Returns:
            Loaded configuration dictionary

        Raises:
            ConfigurationError: If configuration loading fails
        """
        if config_path is None:
            from orb.config.platform_dirs import resolve_config_file

            resolved = resolve_config_file("config.json")
            config_path = str(resolved) if resolved is not None else None

        # Start with default configuration (lowest precedence)
        config = cls._load_default_config()

        # Merge strategy-contributed defaults (after base defaults, before user config)
        strategy_defaults = cls._load_strategy_defaults(config_manager)
        if strategy_defaults:
            cls._merge_config(config, strategy_defaults)

        # Load main config.json with correct precedence (scheduler config dir first,
        # then config/)
        main_config = cls._load_config_file(
            "config", "config.json", required=False, config_manager=config_manager
        )
        if main_config:
            cls._merge_config(config, main_config)
            get_config_logger().info("Loaded main configuration")

        # Load explicit configuration file if provided (higher precedence)
        if config_path:
            get_config_logger().debug("Loading user configuration from: %s", config_path)

            # Extract filename from path for file resolution
            filename = os.path.basename(config_path) if config_path else "config.json"

            file_config = cls._load_config_file(
                "config",
                filename,
                explicit_path=config_path,
                required=False,
                config_manager=config_manager,
            )
            if file_config:
                cls._merge_config(config, file_config)
                get_config_logger().info("Loaded user configuration")
            else:
                get_config_logger().warning("User configuration file not found: %s", config_path)

        # Warn if deprecated storage.dynamodb_strategy key is present.
        # This is an operator-facing config-key deprecation detected while loading
        # a config dict at startup, so it must emit a logger.warning (not
        # warnings.warn, which is filtered by ``filterwarnings`` in production and
        # CI and never reaches operators). See docs/root/developer_guide/deprecation.md
        # (Pattern 2).
        if isinstance(config, dict) and "dynamodb_strategy" in config.get("storage", {}):
            get_config_logger().warning(
                "Config key 'storage.dynamodb_strategy' is deprecated since ORB 2.x "
                "and will be removed in ORB 3.0; move it under "
                "provider.providers[N].config.storage.dynamodb."
            )

        # Warn if deprecated performance.batch_sizes key is present (operator-facing
        # config-key deprecation — see the note above and deprecation.md Pattern 2).
        if isinstance(config, dict) and "batch_sizes" in config.get("performance", {}):
            get_config_logger().warning(
                "Config key 'performance.batch_sizes' is deprecated since ORB 2.x "
                "and will be removed in ORB 3.0; move it under "
                "provider.providers[N].config.batch_sizes."
            )

        # Override with environment variables (highest precedence)
        cls._load_from_env(config, config_manager)

        # Expand environment variables in the final configuration
        from orb.config.utils.env_expansion import expand_config_env_vars

        config = expand_config_env_vars(config)

        return config

    @classmethod
    def _build_raw_config_from_dict(
        cls,
        config_dict: dict[str, Any],
        config_manager: Optional[SchedulerDirectorySource] = None,
    ) -> dict[str, Any]:
        """
        Apply the full normalisation pipeline to an in-memory dict.
        Mirrors ConfigurationLoader.load() but starts from a dict instead of a file.
        Pipeline: package defaults -> strategy defaults -> user dict -> env vars -> env expansion.
        """
        from orb.config.utils.env_expansion import expand_config_env_vars

        base = cls._load_default_config()

        strategy_defaults = cls._load_strategy_defaults(config_manager)
        if strategy_defaults:
            cls._merge_config(base, strategy_defaults)

        cls._merge_config(base, config_dict)

        # Collect the flat dotted key paths present in the caller-supplied dict so
        # _load_from_env can warn when an env var silently overrides them.
        sdk_keys = cls._collect_dotted_keys(config_dict)

        cls._load_from_env(base, config_manager, _sdk_keys=frozenset(sdk_keys))
        result = expand_config_env_vars(base)

        # Always re-hoist provider_defaults from nested provider section after merge
        # so that a user config_dict containing provider.provider_defaults always wins
        # over any top-level provider_defaults that may have been set by an earlier layer.
        provider_section = result.get("provider", {})
        if "provider_defaults" in provider_section:
            result["provider_defaults"] = provider_section["provider_defaults"]

        return result

    @classmethod
    def _load_strategy_defaults(cls, config_manager=None) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        try:
            from orb.providers.registry import DefaultsLoaderRegistry

            # Ensure at least the built-in loaders are registered even when
            # _load_strategy_defaults is called before a full application
            # bootstrap (e.g. bare config loading in tests or the CLI parser).
            # This mirrors what the old pkgutil.iter_modules approach did
            # implicitly — importing each provider's registration module
            # triggered side-effect registrations.
            if not DefaultsLoaderRegistry.registered_providers():
                from orb.providers.registration import register_all_defaults_loaders

                register_all_defaults_loaders()

            for provider_type, loader in DefaultsLoaderRegistry.all().items():
                try:
                    defaults = loader.load_defaults()
                    if defaults:
                        cls._merge_config(merged, defaults)
                except Exception as e:
                    get_config_logger().warning(
                        "Failed to load defaults from provider '%s': %s", provider_type, e
                    )
        except Exception as e:
            get_config_logger().warning("Failed to load provider defaults: %s", e)
        try:
            from orb.infrastructure.scheduler.registry import get_scheduler_registry

            cls._merge_config(merged, get_scheduler_registry().collect_defaults())
        except Exception as e:
            get_config_logger().warning("Failed to load scheduler defaults: %s", e)
        return merged

    @classmethod
    def _load_default_config(cls) -> dict[str, Any]:
        """
        Load default configuration from project config directory.

        Returns:
            Default configuration dictionary
        """
        get_config_logger().debug("Loading default configuration")

        try:
            from importlib.resources import files

            text = (
                files("orb.config")
                .joinpath(cls.DEFAULT_CONFIG_FILENAME)
                .read_text(encoding="utf-8")
            )
            config_data = json.loads(text)
            get_config_logger().info("Loaded default configuration from package data")
            return config_data
        except Exception as e:
            get_config_logger().warning(f"Failed to load default configuration: {e}")
            return {}

    @classmethod
    def create_app_config(cls, config: dict[str, Any]) -> AppConfig:
        """
        Create typed AppConfig from configuration dictionary using Pydantic.

        Args:
            config: Configuration dictionary

        Returns:
            Typed AppConfig object

        Raises:
            ConfigurationError: If configuration is invalid
        """
        try:
            # Validate and create AppConfig using Pydantic
            app_config = validate_config(config)
            get_config_logger().debug("Configuration validated with Pydantic")
            return app_config

        except ValueError as e:
            # Convert Pydantic validation errors to ConfigurationError
            raise ConfigurationError("App", f"Configuration validation failed: {e!s}")
        except KeyError as e:
            raise ConfigurationError("App", f"Missing required configuration: {e!s}")
        except Exception as e:
            raise ConfigurationError("App", f"Failed to create typed configuration: {e!s}")

    @classmethod
    def _load_from_file(cls, config_path: str) -> Optional[Dict[str, Any]]:
        """
        Load configuration from file.

        Args:
            config_path: Path to configuration file

        Returns:
            Loaded configuration or None if file not found

        Raises:
            ConfigurationError: If file cannot be loaded
        """
        try:
            path = Path(config_path)
            if not path.exists():
                return None

            with path.open() as f:
                return json.load(f)

        except json.JSONDecodeError as e:
            raise ConfigurationError(f"Invalid JSON in configuration file: {e!s}")
        except Exception as e:
            raise ConfigurationError(f"Failed to load configuration file: {e!s}")

    @classmethod
    def _load_config_file(
        cls,
        file_type: str,
        filename: str,
        explicit_path: Optional[str] = None,
        required: bool = False,
        config_manager: Optional[SchedulerDirectorySource] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Centralized method for loading any configuration file with consistent priority:
        1. Explicit path (if provided and contains directory)
        2. Scheduler-provided directory + filename (if file exists)
        3. Default directory + filename

        Args:
            file_type: Type of file ('conf', 'template', 'legacy', 'log', 'work', 'events', 'snapshots')
            filename: Name of the file
            explicit_path: Explicit path provided by user (optional)
            required: Whether the file is required (affects logging level)

        Returns:
            Loaded configuration or None if file not found

        Raises:
            ConfigurationError: If file cannot be loaded
        """
        get_config_logger().debug(
            "Loading config file: type=%s, filename=%s, explicit_path=%s",
            file_type,
            filename,
            explicit_path,
        )

        # Resolve the file path using PathResolutionService
        resolved_path = cls._get_path_resolution_service(config_manager).resolve_file_path(
            file_type, filename, explicit_path
        )

        if resolved_path:
            get_config_logger().info("Loading %s configuration from: %s", file_type, resolved_path)
            return cls._load_from_file(resolved_path)
        else:
            if required:
                get_config_logger().error(
                    "Required %s configuration file not found: %s", file_type, filename
                )
            else:
                get_config_logger().debug(
                    "Optional %s configuration file not found: %s", file_type, filename
                )
            return None

    @classmethod
    def _get_path_resolution_service(
        cls, config_manager: Optional[SchedulerDirectorySource] = None
    ):
        """
        Create a PathResolutionService wired to the given config_manager.

        Args:
            config_manager: Configuration manager for scheduler directory resolution (optional)

        Returns:
            PathResolutionService instance
        """
        from orb.config.services.path_resolution_service import PathResolutionService

        scheduler_directory_provider = (
            config_manager.get_scheduler_directory if config_manager is not None else None
        )
        return PathResolutionService(scheduler_directory_provider)

    @classmethod
    def _load_from_env(
        cls,
        config: dict[str, Any],
        config_manager: Optional[SchedulerDirectorySource] = None,
        _sdk_keys: Optional[frozenset] = None,
    ) -> None:
        """
        Apply ORB_* environment variable overrides to the raw config dict.

        Only variables that are explicitly set in the environment take effect.

        Precedence order (lowest to highest):
          1. Package defaults  (default_config.json)
          2. Strategy defaults (provider/scheduler registry)
          3. User config_dict  (SDK caller-supplied dict)
          4. Env vars          (ORB_* — highest precedence)

        When an env var overrides a key that was explicitly set in the SDK
        config_dict a WARNING is emitted so callers are not surprised.

        Args:
            config: Configuration dictionary to update in place
            config_manager: Configuration manager for scheduler directories
            _sdk_keys: Flat dotted key paths that were present in the original
                SDK config_dict, used to detect env-var overrides.
        """

        def _warn_if_sdk_override(dotted_key: str, env_var: str, env_val: Any) -> None:
            if _sdk_keys and dotted_key in _sdk_keys:
                get_config_logger().warning(
                    "Env var %s overrides SDK config_dict key '%s' with value: %r",
                    env_var,
                    dotted_key,
                    env_val,
                )

        if val := os.environ.get("ORB_LOG_LEVEL"):
            _warn_if_sdk_override("logging.level", "ORB_LOG_LEVEL", val)
            config.setdefault("logging", {})["level"] = val
        if val := cls._resolve_console_enabled():
            _warn_if_sdk_override("logging.console_enabled", "ORB_LOG_CONSOLE_ENABLED", val)
            config.setdefault("logging", {})["console_enabled"] = val.lower() == "true"
        if val := os.environ.get("ORB_DEBUG"):
            _warn_if_sdk_override("debug", "ORB_DEBUG", val)
            config["debug"] = val.lower() == "true"
        if val := os.environ.get("ORB_ENVIRONMENT"):
            _warn_if_sdk_override("environment", "ORB_ENVIRONMENT", val)
            config["environment"] = val
        if val := os.environ.get("ORB_REQUEST_TIMEOUT"):
            _warn_if_sdk_override("request.default_timeout", "ORB_REQUEST_TIMEOUT", val)
            config.setdefault("request", {})["default_timeout"] = int(val)
        if val := os.environ.get("ORB_MAX_MACHINES_PER_REQUEST"):
            _warn_if_sdk_override(
                "request.max_machines_per_request", "ORB_MAX_MACHINES_PER_REQUEST", val
            )
            config.setdefault("request", {})["max_machines_per_request"] = int(val)
        if val := os.environ.get("ORB_CLI_UPDATE_CHECK"):
            _warn_if_sdk_override("cli.update_check", "ORB_CLI_UPDATE_CHECK", val)
            config.setdefault("cli", {})["update_check"] = val.lower() == "true"
        if val := os.environ.get("ORB_CONFIG_FILE"):
            _warn_if_sdk_override("config_file", "ORB_CONFIG_FILE", val)
            config["config_file"] = val

        cls._process_scheduler_directories(config, config_manager)

    @classmethod
    def _resolve_console_enabled(cls) -> Optional[str]:
        """
        Resolve the console logging enabled setting from environment variables.

        Returns:
            String value of the env var if set, None otherwise
        """
        return os.environ.get("ORB_LOG_CONSOLE_ENABLED")

    @classmethod
    def _process_scheduler_directories(
        cls, config: dict[str, Any], config_manager: Optional[SchedulerDirectorySource] = None
    ) -> None:
        """
        Process scheduler-provided directory overrides for logging and storage.

        Args:
            config: Configuration dictionary to update
            config_manager: Configuration manager with scheduler access (optional)
        """
        # Get directories from scheduler
        scheduler_dir: Optional[str] = None
        failure: Optional[Exception] = None
        try:
            svc = cls._get_path_resolution_service(config_manager)
            scheduler_dir = svc.resolve_directory("work")
            logs_dir = svc.resolve_directory("log")

            # Set up logging path
            if logs_dir:
                config.setdefault("logging", {})["file_path"] = os.path.join(logs_dir, "orb.log")
                get_config_logger().debug(
                    "Set logging file_path to %s", os.path.join(logs_dir, "orb.log")
                )

            # Propagate scripts_dir written by `orb init` back into the config model
            if config.get("scripts_dir"):
                scripts_dir = config["scripts_dir"]
                get_config_logger().debug("scripts_dir from config: %s", scripts_dir)
                os.environ.setdefault("ORB_SCRIPTS_DIR", scripts_dir)

            # Set up storage paths
            if scheduler_dir:
                # Update JSON storage strategy
                storage = config.setdefault("storage", {})
                json_strategy = storage.setdefault("json_strategy", {})
                existing_base_path = json_strategy.get("base_path", "data")
                if not os.path.isabs(existing_base_path):
                    json_strategy["base_path"] = os.path.join(scheduler_dir, "data")
                    get_config_logger().debug(
                        "Set JSON storage base_path to %s", os.path.join(scheduler_dir, "data")
                    )

                # A relative SQLite database name resolves under the scheduler data
                # directory, like the JSON backend. Absolute paths, in-memory and
                # file: URIs are used as configured, and for other engines the name
                # is the database name and is left alone.
                sql_strategy = storage.setdefault("sql_strategy", {})
                if sql_strategy.get("type", "sqlite") == "sqlite":
                    sql_name = sql_strategy.get("name") or "database.db"
                    if (
                        not os.path.isabs(sql_name)
                        and sql_name != ":memory:"
                        and not sql_name.startswith("file:")
                    ):
                        sql_strategy["name"] = os.path.join(scheduler_dir, "data", sql_name)
                        get_config_logger().debug(
                            "Set SQL storage name to %s", sql_strategy["name"]
                        )
        except Exception as e:
            get_config_logger().debug("Could not get scheduler directories: %s", e)
            failure = e

        # A failed or empty resolution must not leave a working-directory-relative
        # SQLite name behind
        if not scheduler_dir:
            cls._require_resolved_sql_location(config, failure)

    @staticmethod
    def _require_resolved_sql_location(config: dict[str, Any], cause: Optional[Exception]) -> None:
        """Refuse to leave a working-directory-relative SQLite name in a SQL setup."""
        storage = config.get("storage") or {}
        if storage.get("strategy") != "sql":
            return
        sql_strategy = storage.get("sql_strategy") or {}
        if sql_strategy.get("type", "sqlite") != "sqlite":
            return
        name = sql_strategy.get("name") or "database.db"
        if os.path.isabs(name) or name == ":memory:" or name.startswith("file:"):
            return
        reason = type(cause).__name__ if cause is not None else "empty directory"
        raise ConfigurationError(
            "Cannot resolve the scheduler directory, so the SQLite database "
            f"'{name}' has no location ({reason}). Set "
            "storage.sql_strategy.name to an absolute path or fix the scheduler configuration."
        ) from cause

    @classmethod
    def _convert_value(cls, value: str) -> Any:
        """
        Convert string values to appropriate types.

        Args:
            value: String value to convert

        Returns:
            Converted value
        """
        # Try to convert to boolean
        if value.lower() in ("true", "false"):
            return value.lower() == "true"

        # Try to convert to integer
        from contextlib import suppress

        with suppress(ValueError):
            return int(value)

        # Try to convert to float
        with suppress(ValueError):
            return float(value)

        # Try to convert to JSON
        result = safe_json_loads(value, default=None)
        if result is not None:
            return result

        # Return as string if no conversion possible
        return value

    @classmethod
    def _merge_config(cls, base: dict[str, Any], update: dict[str, Any]) -> None:
        """
        Merge update configuration into base configuration.

        Arrays are replaced entirely, not merged element by element.

        Args:
            base: Base configuration to update
            update: Update configuration
        """
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                # Deep merge for dictionaries
                cls._merge_config(base[key], value)
            else:
                # Replace for all other types (including arrays)
                base[key] = value

    @classmethod
    def _collect_dotted_keys(cls, d: dict[str, Any], prefix: str = "") -> list[str]:
        """Return all leaf key paths in *d* as dotted strings (e.g. 'request.default_timeout')."""
        keys: list[str] = []
        for k, v in d.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys.extend(cls._collect_dotted_keys(v, full))
            else:
                keys.append(full)
        return keys

    @classmethod
    def _deep_copy(cls, obj: dict[str, Any]) -> dict[str, Any]:
        """
        Create a deep copy of a dictionary.

        Args:
            obj: Dictionary to copy

        Returns:
            Deep copy of dictionary
        """
        json_str = safe_json_dumps(obj, raise_on_error=True, context="Deep copy serialization")
        return safe_json_loads(json_str, raise_on_error=True, context="Deep copy deserialization")
