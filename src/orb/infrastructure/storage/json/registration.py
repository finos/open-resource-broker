"""JSON Storage Registration Module.

This module provides registration functions for JSON storage type,
enabling the storage registry pattern for JSON storage.

CLEAN ARCHITECTURE: Only handles storage strategies, no repository knowledge.
"""

import os
from typing import Any, Optional

from orb.infrastructure.logging.logger import get_logger
from orb.infrastructure.storage.registry import get_storage_registry


def _find_json_settings(config: Any) -> Any:
    """Return the ``JsonStrategyConfig`` a configuration source names, or ``None``.

    Every source resolves to the configuration the unit of work uses, so all
    consumers open the same files. Accepted shapes:

    * a ``StorageConfig``-like object (has ``json_strategy``);
    * an application config object (has ``storage``);
    * a configuration object with ``get_typed`` (``ConfigurationManager`` or the
      ``ConfigValuePort`` adapter), read as ``StorageConfig`` so the loader's
      resolved base path applies;
    * the dumped application config ``{"storage": {"json_strategy": {...}}}`` or a
      bare ``{"json_strategy": {...}}`` mapping.

    Anything else names none.
    """
    from orb.config.schemas.storage_schema import JsonStrategyConfig, StorageConfig

    def _accept(value: Any) -> Any:
        if isinstance(value, JsonStrategyConfig):
            return value
        if isinstance(value, dict):
            return JsonStrategyConfig(**value)
        return None

    try:
        found = _accept(getattr(config, "json_strategy", None))
        if found is None:
            found = _accept(getattr(getattr(config, "storage", None), "json_strategy", None))
        if found is None and not isinstance(config, dict):
            get_typed = getattr(config, "get_typed", None)
            if callable(get_typed):
                found = _accept(getattr(get_typed(StorageConfig), "json_strategy", None))
        if found is None and isinstance(config, dict):
            storage = config.get("storage")
            if isinstance(storage, dict):
                found = _accept(storage.get("json_strategy"))
            if found is None:
                found = _accept(config.get("json_strategy"))
        return found
    except Exception:  # noqa: S110 - an unreadable source names no settings
        return None


def _json_settings(config: Any) -> Any:
    """Return the JSON settings of a configuration source, defaults when it names none."""
    from orb.config.schemas.storage_schema import JsonStrategyConfig

    return _find_json_settings(config) or JsonStrategyConfig()  # type: ignore[call-arg]  # every field has a default


def _resolve_file(base_path: str, name: str) -> str:
    """Join ``name`` onto ``base_path`` unless it is already absolute."""
    return name if os.path.isabs(name) else os.path.join(base_path, name)


def _entity_file(settings: Any, entity: Optional[str]) -> str:
    """Return the file an entity is stored in under the given JSON settings."""
    filenames = settings.filenames
    if settings.storage_type == "single_file":
        return _resolve_file(
            settings.base_path, filenames.get("single_file", "request_database.json")
        )
    split_files = filenames.get("split_files", {})
    name = split_files.get(entity or "requests") or f"{entity or 'requests'}.json"
    return _resolve_file(settings.base_path, name)


def _build_strategy(config: Any, entity: Optional[str]) -> Any:
    from orb.infrastructure.storage.json.strategy import JSONStorageStrategy

    found = _find_json_settings(config)
    legacy_path = None if found is not None else getattr(config, "file_path", None)
    settings = found or _json_settings(None)
    # Metrics are injected later: the container is not available during registration
    return JSONStorageStrategy(
        file_path=legacy_path if isinstance(legacy_path, str) else _entity_file(settings, entity),
        create_dirs=True,
        entity_type=entity or "generic",
        metrics=None,
        backup_count=settings.backup_count,
        backup_enabled=settings.backup_enabled,
    )


def create_json_strategy(config: Any) -> Any:
    """Create a JSON storage strategy from configuration."""
    return _build_strategy(config, None)


def create_json_entity_strategy(config: Any, entity: str) -> Any:
    """Create the JSON storage strategy that stores one entity."""
    return _build_strategy(config, entity)


def create_json_config(data: dict[str, Any]) -> Any:
    """
    Create JSON storage configuration from data.

    Args:
        data: Configuration data dictionary

    Returns:
        JSON configuration object
    """
    from orb.config.schemas.storage_schema import JsonStrategyConfig

    return JsonStrategyConfig(**data)


def create_json_unit_of_work(config: Any) -> Any:
    """
    Create JSON unit of work with correct configuration extraction.

    Args:
        config: Configuration object (ConfigurationManager or dict)

    Returns:
        JSONUnitOfWork instance with correctly extracted configuration
    """
    from orb.config.manager import ConfigurationManager
    from orb.config.schemas.storage_schema import StorageConfig
    from orb.infrastructure.storage.json.unit_of_work import JSONUnitOfWork

    # Handle different config types
    if isinstance(config, ConfigurationManager):
        # Try to get scheduler strategy to determine base path
        try:
            # Don't try to get container during registration - causes circular dependency
            # Use configuration fallback instead
            storage_config = config.get_typed(StorageConfig)
            json_config = storage_config.json_strategy
            base_path = json_config.base_path
        except Exception:
            # Fallback to default
            base_path = "data"

        # Extract JSON-specific configuration through StorageConfig
        storage_config = config.get_typed(StorageConfig)
        json_config = storage_config.json_strategy
        filenames = json_config.filenames

        # Handle different storage types (single_file vs split_files)
        if json_config.storage_type == "single_file":
            # For single file, use the same file for all entities
            single_file = filenames.get("single_file", "request_database.json")
            return JSONUnitOfWork(
                data_dir=base_path,
                machine_file=single_file,
                request_file=single_file,
                template_file=single_file,
                create_dirs=True,
                backup_count=json_config.backup_count,
                backup_enabled=json_config.backup_enabled,
            )
        else:
            # For split files, use individual file names
            split_files = filenames.get("split_files", {})
            return JSONUnitOfWork(
                data_dir=base_path,
                machine_file=split_files.get("machines", "machines.json"),
                request_file=split_files.get("requests", "requests.json"),
                template_file=split_files.get("templates", "templates.json"),
                create_dirs=True,
                backup_count=json_config.backup_count,
                backup_enabled=json_config.backup_enabled,
            )
    else:
        # For testing or other scenarios - assume it's a dict with file paths
        return JSONUnitOfWork(
            data_dir=config.get("data_dir", "data"),
            machine_file=config.get("machine_file", "machines.json"),
            request_file=config.get("request_file", "requests.json"),
            template_file=config.get("template_file", "templates.json"),
            create_dirs=True,
        )


def register_json_storage() -> None:
    """
    Register JSON storage type with the storage registry.

    This function registers JSON storage strategy factory with the global
    storage registry, enabling JSON storage to be used through the
    registry pattern.

    CLEAN ARCHITECTURE: Only registers storage strategy, no repository knowledge.
    REGISTRY PATTERN: Creates factories that accept configuration at creation time.
    """
    registry = get_storage_registry()
    logger = get_logger(__name__)

    try:
        # Factory that accepts config parameter (no closure capture)
        def unit_of_work_factory(config: Any) -> Any:
            """Factory that creates JSONUnitOfWork with provided config."""
            return create_json_unit_of_work(config)

        registry.register_storage(
            storage_type="json",
            strategy_factory=create_json_strategy,
            entity_strategy_factory=create_json_entity_strategy,
            config_factory=create_json_config,
            unit_of_work_factory=unit_of_work_factory,  # Accepts config parameter
            display_name="JSON",
        )

        logger.info("Successfully registered JSON storage type")

    except Exception as e:
        logger.error("Failed to register JSON storage type: %s", e, exc_info=True)
        raise
