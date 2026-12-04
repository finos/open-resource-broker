"""System configuration overview query handler."""

from orb.application.base.handlers import BaseQueryHandler
from orb.application.decorators import query_handler
from orb.application.dto.system import (
    CircuitBreakerSectionDTO,
    LoggingSectionDTO,
    PathsSectionDTO,
    ProviderSectionDTO,
    RequestLimitsSectionDTO,
    SchedulerSectionDTO,
    ServerSectionDTO,
    StorageSectionDTO,
    SystemConfigDTO,
)
from orb.application.ports.scheduler_port import SchedulerPort
from orb.application.ports.system_info_port import SystemInfoPort
from orb.application.queries.system import (
    GetSystemConfigQuery,
)
from orb.domain.base.ports import (
    ConfigPathsPort,
    ConfigSectionsPort,
    ConfigValuePort,
    ErrorHandlingPort,
    LoggingPort,
    ProviderConfigPort,
)


@query_handler(GetSystemConfigQuery)
class GetSystemConfigHandler(BaseQueryHandler[GetSystemConfigQuery, SystemConfigDTO]):
    """Handler for getting full system configuration overview."""

    def __init__(
        self,
        logger: LoggingPort,
        config_manager: ConfigValuePort,
        config_paths_port: ConfigPathsPort,
        provider_config_port: ProviderConfigPort,
        config_sections_port: ConfigSectionsPort,
        scheduler: SchedulerPort,
        error_handler: ErrorHandlingPort,
        system_info: SystemInfoPort,
    ) -> None:
        super().__init__(logger, error_handler)
        self._config_manager = config_manager
        self._config_paths_port = config_paths_port
        self._provider_config_port = provider_config_port
        self._config_sections_port = config_sections_port
        self._scheduler = scheduler
        self._system_info = system_info

    async def execute_query(self, query: GetSystemConfigQuery) -> SystemConfigDTO:
        """Execute system config query."""
        cfg = self._config_manager
        paths_cfg = self._config_paths_port
        provider_cfg = self._provider_config_port
        sections_cfg = self._config_sections_port

        # --- paths ---
        loaded_templates_file: str | None = None
        template_search_paths: list[str] | None = None
        try:
            scheduler = self._scheduler
            all_paths = scheduler.get_template_paths() or []

            for path in all_paths:
                if self._system_info.path_exists(path):
                    loaded_templates_file = path
                    break

            template_search_paths = all_paths
        except Exception as exc:
            # Best-effort template-path resolution; fall back to None so
            # the response still renders without a scheduler port. Log
            # the failure so a misconfigured scheduler is observable.
            self.logger.debug("template path resolution failed: %s", exc)

        paths = PathsSectionDTO(
            root_dir=paths_cfg.get_root_dir() if hasattr(paths_cfg, "get_root_dir") else "",
            config_dir=paths_cfg.get_config_dir() if hasattr(paths_cfg, "get_config_dir") else "",
            work_dir=paths_cfg.get_work_dir() if hasattr(paths_cfg, "get_work_dir") else "",
            log_dir=paths_cfg.get_log_dir() if hasattr(paths_cfg, "get_log_dir") else "",
            scripts_dir=paths_cfg.get_scripts_dir()
            if hasattr(paths_cfg, "get_scripts_dir")
            else None,
            loaded_config_file=paths_cfg.get_loaded_config_file()
            if hasattr(paths_cfg, "get_loaded_config_file")
            else None,
            loaded_templates_file=loaded_templates_file,
            template_search_paths=template_search_paths,
        )

        # --- provider ---
        active_providers: list[str] = []
        provider_mode = "legacy"
        default_provider: str | None = None
        try:
            provider_config = (
                provider_cfg.get_provider_config()
                if hasattr(provider_cfg, "get_provider_config")
                else None
            )
            if provider_config and hasattr(provider_config, "get_active_providers"):
                providers = provider_config.get_active_providers()
                active_providers = [p.name for p in providers]
                default_provider = active_providers[0] if active_providers else None
            if provider_config and hasattr(provider_config, "get_mode"):
                provider_mode = provider_config.get_mode().value
        except Exception as exc:
            # Provider config inspection failed — fall back to defaults
            self.logger.warning("Could not inspect provider configuration: %s", exc)
        provider = ProviderSectionDTO(
            active_providers=active_providers,
            provider_mode=provider_mode,
            default_provider=default_provider,
        )

        # --- storage ---
        storage_strategy = sections_cfg.get_storage_strategy()
        storage_cfg = (
            sections_cfg.get_storage_config() if hasattr(sections_cfg, "get_storage_config") else {}
        )
        storage = StorageSectionDTO(
            strategy=storage_strategy,
            data_path=storage_cfg.get("data_path") if isinstance(storage_cfg, dict) else None,
            backup_enabled=bool(storage_cfg.get("backup_enabled", False))
            if isinstance(storage_cfg, dict)
            else False,
            backup_path=storage_cfg.get("backup_path") if isinstance(storage_cfg, dict) else None,
        )

        # --- scheduler ---
        scheduler = SchedulerSectionDTO(scheduler_type=sections_cfg.get_scheduler_strategy())

        # --- server (only if enabled) ---
        server: ServerSectionDTO | None = None
        server_cfg = cfg.get("server", {})
        if isinstance(server_cfg, dict) and server_cfg.get("enabled"):
            server = ServerSectionDTO(
                enabled=True,
                host=server_cfg.get("host"),
                port=server_cfg.get("port"),
            )

        # --- always-shown sections ---
        log_cfg = (
            sections_cfg.get_logging_config() if hasattr(sections_cfg, "get_logging_config") else {}
        )
        logging_section: LoggingSectionDTO | None = None
        if isinstance(log_cfg, dict):
            logging_section = LoggingSectionDTO(
                level=str(log_cfg.get("level", "INFO")),
                log_file=log_cfg.get("file_path"),
                console_enabled=bool(log_cfg.get("console_enabled", True)),
            )

        req_cfg = (
            sections_cfg.get_request_config() if hasattr(sections_cfg, "get_request_config") else {}
        )
        request_limits: RequestLimitsSectionDTO | None = None
        if isinstance(req_cfg, dict):
            request_limits = RequestLimitsSectionDTO(
                max_machines=req_cfg.get("max_machines_per_request"),
                default_timeout=req_cfg.get("default_timeout"),
                grace_period=req_cfg.get("default_grace_period"),
            )

        # --- verbose-only sections ---
        circuit_breaker: CircuitBreakerSectionDTO | None = None
        if query.verbose:
            try:
                cb = cfg.app_config.circuit_breaker
                circuit_breaker = CircuitBreakerSectionDTO(
                    enabled=cb.enabled,
                    failure_threshold=cb.failure_threshold,
                    recovery_timeout=cb.recovery_timeout,
                )
            except Exception:
                cb_cfg = cfg.get("circuit_breaker", {})
                if isinstance(cb_cfg, dict):
                    circuit_breaker = CircuitBreakerSectionDTO(
                        enabled=bool(cb_cfg.get("enabled", True)),
                        failure_threshold=cb_cfg.get("failure_threshold", 5),
                        recovery_timeout=cb_cfg.get("recovery_timeout", 60),
                    )

        return SystemConfigDTO(
            paths=paths,
            provider=provider,
            storage=storage,
            scheduler=scheduler,
            server=server,
            logging=logging_section,
            request_limits=request_limits,
            circuit_breaker=circuit_breaker,
        )
