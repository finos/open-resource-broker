"""AWS client wrapper with additional functionality."""

import threading
from typing import TYPE_CHECKING, Any, Optional, TypeVar

# Exact-match keys whose values are always sensitive, regardless of surrounding
# characters.  Also used as suffix patterns ("ends with").
_SECRET_EXACT_KEYS = frozenset({"access_key_id", "secret_access_key", "session_token"})

# Substring fragments that indicate a sensitive key when found anywhere in the
# lowercased field name.  Deliberately excludes bare "key" to avoid hiding
# legitimate debug fields such as key_file, public_key, region_key, etc.
_SECRET_FRAGMENTS = ("secret", "password", "token", "credential")


def _is_sensitive_key(key: str) -> bool:
    """Return True when *key* (case-insensitive) refers to a sensitive value.

    Rules (applied in order, first match wins):
    1. Exact match against the known-secret set (access_key_id, etc.).
    2. The lowercased key ends with one of the exact-match suffixes.
    3. The lowercased key contains one of the sensitive fragments
       (secret, password, token, credential) — NOT bare "key".
    """
    lower = key.lower()
    if lower in _SECRET_EXACT_KEYS:
        return True
    for exact in _SECRET_EXACT_KEYS:
        if lower.endswith(exact):
            return True
    return any(frag in lower for frag in _SECRET_FRAGMENTS)


def _mask_config_dict(config: dict) -> dict:
    """Return a deep copy of *config* with sensitive values replaced by '***'.

    Recursion rules:
    - dict values: recurse (so nested secrets such as {"auth": {"secret_access_key": "..."}}
      are masked regardless of depth).
    - list values: iterate elements, recursing into any dict elements.
    - scalar values: replaced with '***' only when the key is deemed sensitive
      by ``_is_sensitive_key``; otherwise passed through unchanged.
    """
    masked: dict = {}
    for k, v in config.items():
        if isinstance(v, dict):
            # Recurse unconditionally: the child dict may contain sensitive keys
            # even when the parent key itself is not sensitive.
            masked[k] = _mask_config_dict(v)
        elif isinstance(v, list):
            masked[k] = [_mask_config_dict(item) if isinstance(item, dict) else item for item in v]
        elif _is_sensitive_key(k):
            masked[k] = "***"
        else:
            masked[k] = v
    return masked


from botocore import __version__ as botocore_version
from botocore.exceptions import ClientError

from orb.domain.base.ports import (
    ConfigSectionsPort,
    ConfigValuePort,
    LoggingPort,
    ProviderConfigPort,
)
from orb.infrastructure.di.injectable import injectable
from orb.infrastructure.utilities.network_utils import TimeoutConfig
from orb.providers.aws.exceptions.aws_exceptions import (
    AuthorizationError,
    AWSConfigurationError,
    NetworkError,
)
from orb.providers.aws.infrastructure.instrumentation.botocore_metrics import BotocoreMetricsHandler
from orb.providers.aws.resilience.botocore_retry_gate import install_retry_gate
from orb.providers.aws.utilities.boto_config import (
    BOTOCORE_DEFAULT_RETRIES,
    DYNAMODB_BOTOCORE_MAX_ATTEMPTS,
    get_boto3_config,
)

if TYPE_CHECKING:
    from orb.providers.aws.configuration.config import AWSProviderConfig

# Type variable for generic function return type
T = TypeVar("T")


@injectable
class AWSClient:
    """Wrapper for AWS service clients with additional functionality."""

    def __init__(
        self,
        config: ProviderConfigPort,
        logger: LoggingPort,
        provider_name: Optional[str] = None,
        active_provider_name_resolver: Optional[Any] = None,
        *,
        config_sections_port: ConfigSectionsPort,
        config_value_port: ConfigValuePort,
    ) -> None:
        """
        Initialize AWS client wrapper with optional metrics collection.

        Args:
            config: Provider configuration port
            logger: Logger for logging messages
            provider_name: Specific provider instance name (for multi-provider support)
            active_provider_name_resolver: Optional callable returning the active provider
                instance name. Replaces the service-locator pattern: when provider_name
                is None this callable is invoked instead of get_container().
            config_sections_port: Sections port for the metrics configuration
            config_value_port: Value port for typed configuration lookups
        """
        self._config_manager = config
        self._config_sections_port = config_sections_port
        self._config_value_port = config_value_port
        self._logger = logger
        self._provider_name = provider_name
        self._active_provider_name_resolver = active_provider_name_resolver
        self._aws_config: Optional[AWSProviderConfig] = None
        # Tracks whether we've attempted provider selection; we cache failures too.
        # This avoids repeated DI lookups and log spam when selection is unavailable.
        self._aws_config_loaded = False

        # Get region from configuration
        self.region_name = self._get_region_from_config_manager() or "eu-west-1"

        self._logger.debug("AWS client region determined: %s", self.region_name)

        aws_provider_config = self.get_selected_aws_provider_config()
        connect_timeout = int(aws_provider_config.aws_connect_timeout) if aws_provider_config else 5
        read_timeout = int(aws_provider_config.aws_read_timeout) if aws_provider_config else 10
        self._timeout_config = TimeoutConfig(connect=connect_timeout, read=read_timeout)

        # Every client keeps botocore's own retries, sized by a constant rather than
        # by request_retry_attempts (which sizes the ORB executor's retries). Calls
        # that go through the AWS call executor are the only ones that skip them: the
        # retry gate on the EC2 and Auto Scaling clients switches botocore retries off
        # for the duration of an executor call, so each call has exactly one retry layer.
        self._botocore_max_attempts = BOTOCORE_DEFAULT_RETRIES
        self.boto_config = get_boto3_config(
            timeout=self._timeout_config,
            max_retries=BOTOCORE_DEFAULT_RETRIES,
            region_name=self.region_name,
        )
        # Fallback for EC2 and Auto Scaling when the retry gate cannot be installed.
        self.single_attempt_boto_config = get_boto3_config(
            timeout=self._timeout_config,
            single_attempt=True,
            region_name=self.region_name,
        )
        # DynamoDB is retried by botocore.
        self.dynamodb_boto_config = get_boto3_config(
            timeout=self._timeout_config,
            max_retries=DYNAMODB_BOTOCORE_MAX_ATTEMPTS,
            retry_mode="standard",
            region_name=self.region_name,
        )
        self._call_executors: dict[str, Any] = {}

        # Load performance configuration
        self.perf_config = self._load_performance_config()

        # Initialize resource cache
        self._resource_cache: dict[str, Any] = {}
        self._cache_lock = threading.RLock()

        # Initialize adaptive batch sizing history
        self._batch_history: dict[str, Any] = {}
        self._batch_sizes = self.perf_config.get("batch_sizes", {}).copy()
        self._batch_lock = threading.RLock()

        # Get profile from config manager
        self.profile_name = self._get_profile_from_config_manager()

        self._logger.debug("AWS client profile determined: %s", self.profile_name)

        try:
            # Initialize session — extract explicit credentials (if any) so
            # they reach boto3.Session instead of being silently discarded.
            from orb.providers.aws.session_factory import AWSSessionFactory

            _explicit_key_id: Optional[str] = None
            _explicit_secret: Optional[str] = None
            _explicit_token: Optional[str] = None
            _creds_cfg = self.get_selected_aws_provider_config()
            if _creds_cfg is not None:
                if _creds_cfg.access_key_id is not None:
                    _explicit_key_id = _creds_cfg.access_key_id.get_secret_value()
                if _creds_cfg.secret_access_key is not None:
                    _explicit_secret = _creds_cfg.secret_access_key.get_secret_value()
                # session_token is a plain Optional[str] — no SecretStr unwrap needed
                _explicit_token = _creds_cfg.session_token or None

            self.session = AWSSessionFactory.create_session(
                profile=self.profile_name,
                region=self.region_name,
                aws_access_key_id=_explicit_key_id,
                aws_secret_access_key=_explicit_secret,
                aws_session_token=_explicit_token,
            )

            # Initialize service client attributes but don't create clients yet
            self._ec2_client = None
            self._autoscaling_client = None
            self._sts_client = None
            self._cost_explorer_client = None
            self._ssm_client = None
            self._dynamodb_client = None
            self._dynamodb_resource = None
            self._microvm_client = None
            self._account_id = None
            self._credentials_validated = False

            # Initialize metrics handler — BotocoreMetricsHandler writes
            # directly to an OTel Meter.
            self._metrics_handler: Optional[BotocoreMetricsHandler] = None
            if self._should_enable_aws_metrics():
                aws_metrics_cfg = self._get_aws_metrics_config()
                self._metrics_handler = BotocoreMetricsHandler(logger, aws_metrics_cfg)
                self._metrics_handler.register_events(self.session)
                logger.info("AWS API metrics collection enabled via OTel Meter")
            else:
                logger.debug("AWS API metrics collection disabled via configuration")

            # Single comprehensive INFO log with all important details
            self._logger.info(
                "AWS client initialized with region: %s, profile: %s, retries: %d, timeouts: connect=%ds, read=%ds",
                self.region_name,
                self.profile_name or "credential-chain",
                self.retry_attempts()[0],
                connect_timeout,
                read_timeout,
            )

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]

            if error_code in ["UnauthorizedOperation", "InvalidClientTokenId"]:
                raise AuthorizationError(f"AWS authentication failed: {error_message}")
            elif error_code == "RequestTimeout":
                raise NetworkError(f"AWS connection failed: {error_message}")
            else:
                raise AWSConfigurationError(f"AWS client initialization failed: {error_message}")

    def _get_region_from_config_manager(self) -> Optional[str]:
        """
        Get AWS region from ConfigurationManager.

        Returns:
            AWS region or None if not found
        """
        aws_provider_config = self.get_selected_aws_provider_config()
        if aws_provider_config and aws_provider_config.region:
            self._logger.debug(
                "Using region from selected AWS config: %s", aws_provider_config.region
            )
            return aws_provider_config.region

        return None

    def _get_profile_from_config_manager(self) -> Optional[str]:
        """
        Get AWS profile from ConfigurationManager using provider selection.

        Returns:
            AWS profile or None if not found
        """
        aws_provider_config = self.get_selected_aws_provider_config()
        if aws_provider_config and aws_provider_config.profile:
            self._logger.debug(
                "Using profile from selected AWS config: %s",
                aws_provider_config.profile,
            )
            return aws_provider_config.profile

        return None

    def get_selected_aws_provider_config(self) -> Optional["AWSProviderConfig"]:
        """Get selected AWS provider configuration.

        Primary path: use provider registry to pick the active instance and
        build AWSProviderConfig from its config payload.
        Fallback path: use the legacy ConfigurationManager.get_typed(AWSProviderConfig) resolution.

        This function attempts to get config only once and stores _aws_config_loaded=True
        even if retrieval failed.
        """
        if self._aws_config_loaded:
            return self._aws_config

        self._aws_config_loaded = True

        try:
            from orb.providers.aws.configuration.config import AWSProviderConfig
        except Exception as e:
            self._logger.debug("Could not import AWSProviderConfig: %s", str(e))
            return None

        try:
            # Use specific provider name if provided, otherwise use provider selection
            if self._provider_name:
                provider_name = self._provider_name
                self._logger.debug("Using specific provider: %s", provider_name)
            # Use injected resolver if available, otherwise fall through to legacy path
            elif self._active_provider_name_resolver is not None:
                try:
                    resolved = self._active_provider_name_resolver()
                    if resolved:
                        provider_name = resolved
                        self._logger.debug(
                            "Resolved active provider name via injected resolver: %s",
                            provider_name,
                        )
                    else:
                        self._logger.debug(
                            "Injected resolver returned no provider name; skipping primary path"
                        )
                        return None
                except Exception as e:
                    self._logger.debug("Injected resolver raised an exception: %s", str(e))
                    return None
            else:
                # No resolver and no explicit provider_name — skip primary path
                self._logger.debug(
                    "No provider_name and no resolver provided; skipping primary config path"
                )
                return None

            # Get the provider instance configuration
            provider_config = self._config_manager.get_provider_config()
            if not provider_config:
                self._logger.debug("No provider config found")
            else:
                # Find the specified provider instance
                for provider in provider_config.providers:
                    if provider.name == provider_name:
                        self._logger.debug(
                            "Found provider %s, building AWSProviderConfig", provider.name
                        )
                        if not hasattr(provider, "config") or not provider.config:
                            self._logger.debug("Provider has no config attribute")
                            break

                        if isinstance(provider.config, AWSProviderConfig):
                            self._aws_config = provider.config
                            return self._aws_config

                        if isinstance(provider.config, dict):
                            self._logger.debug(
                                "Config dict contents: %s", _mask_config_dict(provider.config)
                            )
                            self._aws_config = AWSProviderConfig(**provider.config)
                            return self._aws_config

                        config_data = None
                        if hasattr(provider.config, "model_dump"):
                            # model_dump() (default mode="python") preserves SecretStr
                            # objects rather than serialising them to plain strings.
                            # Passing this dict to AWSProviderConfig(**config_data) is
                            # safe — Pydantic accepts SecretStr for Optional[SecretStr]
                            # fields.  Do NOT pass this dict to json.dumps or any JSON
                            # serialiser: SecretStr is not JSON-serialisable and will
                            # raise TypeError (or emit the masked repr "**********").
                            # Use model_dump(mode="json") or unwrap via
                            # .get_secret_value() if a plain-string dict is required.
                            config_data = provider.config.model_dump()
                        elif hasattr(provider.config, "dict"):
                            config_data = provider.config.dict()
                        elif hasattr(provider.config, "__dict__"):
                            config_data = provider.config.__dict__

                        if isinstance(config_data, dict):
                            self._aws_config = AWSProviderConfig(**config_data)
                            return self._aws_config

                        self._logger.debug(
                            "Unsupported provider config type: %s", type(provider.config)
                        )
                        break
                else:
                    self._logger.debug(
                        "Provider %s not found in config",
                        provider_name,
                    )
        except AWSConfigurationError:
            raise
        except Exception as e:
            self._logger.debug("Could not get AWS config via provider selection: %s", str(e))

        # Fallback: try legacy AWSProviderConfig approach
        try:
            aws_provider_config = self._config_value_port.get_typed(AWSProviderConfig)  # type: ignore[call-arg]  # ConfigValuePort.get_typed(key, expected_type) differs from the concrete get_typed(config_type) called here
            self._aws_config = aws_provider_config
            return aws_provider_config
        except Exception as e:
            self._logger.debug("Could not get AWS config from legacy config: %s", str(e))

        return None

    def _load_performance_config(self) -> dict[str, Any]:
        """
        Load performance configuration from ConfigurationManager.

        Batch sizes are sourced from AWSProviderConfig (AWS-specific).

        Returns:
            Performance configuration dictionary
        """
        from orb.providers.aws.configuration.batch_sizes_config import AWSBatchSizesConfig

        # Resolve batch sizes from AWSProviderConfig if available, else use defaults
        batch_sizes: dict[str, int] = AWSBatchSizesConfig().model_dump()  # type: ignore[call-arg]  # every field has a default; the checker's generated __init__ asks for the aliased names
        aws_provider_config = self.get_selected_aws_provider_config()
        if aws_provider_config is not None and hasattr(aws_provider_config, "batch_sizes"):
            batch_sizes = aws_provider_config.batch_sizes.model_dump()

        try:
            from orb.config import PerformanceConfig

            perf_config = self._config_value_port.get_typed(PerformanceConfig)  # type: ignore[call-arg]  # ConfigValuePort.get_typed(key, expected_type) differs from the concrete get_typed(config_type) called here
            if perf_config:
                self._logger.debug("Loaded performance configuration from ConfigurationManager")
                return {
                    "enable_batching": perf_config.enable_batching,
                    "batch_sizes": batch_sizes,
                    "enable_parallel": perf_config.enable_parallel,
                    "max_workers": perf_config.max_workers,
                }
        except Exception as e:
            self._logger.debug(
                "Could not load performance config from ConfigurationManager: %s",
                str(e),
            )

        # Default configuration
        return {
            "enable_batching": True,
            "batch_sizes": batch_sizes,
            "enable_parallel": True,
            "max_workers": 10,
        }

    def _executor_ready_client(self, service: str) -> Any:
        """Build an EC2 or Auto Scaling client the AWS call executor can use.

        The client keeps botocore's retry for calls outside the executor, and the
        retry gate switches it off inside executor calls. If the installed botocore
        cannot honour the gate, the client is built with botocore retries off
        instead: executor calls then still have exactly one retry layer, and calls
        outside the executor make a single attempt.
        """
        client = self.session.client(service, config=self.boto_config)
        if install_retry_gate(client):
            return client
        self._logger.warning(
            "botocore %s cannot skip its own retries inside ORB's retry layer (needs "
            "1.43.3 or later); the %s client makes one attempt per call outside ORB's "
            "retry layer",
            botocore_version,
            service,
        )
        return self.session.client(service, config=self.single_attempt_boto_config)

    # Property getters for lazy initialization of AWS service clients
    @property
    def ec2_client(self):
        """Lazy initialization of EC2 client."""
        if self._ec2_client is None:
            self._logger.debug("Initializing EC2 client on first use")
            self._ec2_client = self._executor_ready_client("ec2")
        return self._ec2_client

    @property
    def sts_client(self):
        """Lazy initialization of STS client."""
        if self._sts_client is None:
            self._logger.debug("Initializing STS client on first use")
            self._sts_client = self.session.client("sts", config=self.boto_config)
        return self._sts_client

    @property
    def autoscaling_client(self):
        """Lazy initialization of Auto Scaling client."""
        if self._autoscaling_client is None:
            self._logger.debug("Initializing Auto Scaling client on first use")
            self._autoscaling_client = self._executor_ready_client("autoscaling")
        return self._autoscaling_client

    @property
    def ssm_client(self):
        """Lazy initialization of SSM client."""
        if self._ssm_client is None:
            self._logger.debug("Initializing SSM client on first use")
            self._ssm_client = self.session.client("ssm", config=self.boto_config)
        return self._ssm_client

    @property
    def iam_client(self):
        """Lazy initialization of IAM client."""
        if not hasattr(self, "_iam_client") or self._iam_client is None:
            self._logger.debug("Initializing IAM client on first use")
            self._iam_client = self.session.client("iam", config=self.boto_config)
        return self._iam_client

    @property
    def elbv2_client(self):
        """Lazy initialization of ELBv2 client."""
        if not hasattr(self, "_elbv2_client") or self._elbv2_client is None:
            self._logger.debug("Initializing ELBv2 client on first use")
            self._elbv2_client = self.session.client("elbv2", config=self.boto_config)
        return self._elbv2_client

    @property
    def dynamodb_client(self):
        """Lazy initialization of DynamoDB client."""
        if self._dynamodb_client is None:
            self._logger.debug("Initializing DynamoDB client on first use")
            self._dynamodb_client = self.session.client(
                "dynamodb", config=self.dynamodb_boto_config
            )
        return self._dynamodb_client

    @property
    def dynamodb_resource(self):
        """Lazy initialization of DynamoDB resource."""
        if self._dynamodb_resource is None:
            self._logger.debug("Initializing DynamoDB resource on first use")
            self._dynamodb_resource = self.session.resource(
                "dynamodb", config=self.dynamodb_boto_config
            )
        return self._dynamodb_resource

    @property
    def microvm_client(self):
        """Lazy initialization of Lambda MicroVMs client."""
        if self._microvm_client is None:
            with self._cache_lock:
                if self._microvm_client is None:
                    self._logger.debug("Initializing Lambda MicroVMs client on first use")
                    self._microvm_client = self.session.client(
                        "lambda-microvms", config=self.boto_config
                    )
        return self._microvm_client

    def _get_aws_metrics_config(self) -> dict:
        """Return the provider_metrics sub-section of the metrics config."""
        try:
            metrics_config = self._config_sections_port.get_metrics_config()
            if isinstance(metrics_config, dict):
                return metrics_config.get("provider_metrics", {})
        except Exception as e:
            self._logger.debug("Could not load provider_metrics config: %s", e)
        return {}

    def _should_enable_aws_metrics(self) -> bool:
        """Check if AWS metrics should be enabled based on configuration."""
        try:
            aws_cfg = self._get_aws_metrics_config()
            aws_metrics_enabled = aws_cfg.get("provider_metrics_enabled", True)
            self._logger.debug("provider_metrics_enabled flag value: %s", aws_metrics_enabled)
            return aws_metrics_enabled
        except Exception as e:
            self._logger.debug("Could not check provider_metrics_enabled flag: %s", e)
            return True  # Default to enabled

    def retry_attempts(self) -> tuple[int, int]:
        """Return ``(request_retries, describe_retries)`` for executor-routed calls.

        The totals are the retries after the first call; botocore retries are
        disabled on those clients, so ``retries + 1`` HTTP requests is the most
        a failing call makes.
        """
        from orb.providers.aws.resilience.call_executor import (
            DEFAULT_DESCRIBE_RETRY_ATTEMPTS,
            DEFAULT_REQUEST_RETRY_ATTEMPTS,
        )

        config = self.get_selected_aws_provider_config()
        # getattr: the selected config may be absent or a loosely typed stand-in
        request_retries = getattr(config, "request_retry_attempts", None)
        # getattr: the selected config may be absent or a loosely typed stand-in
        describe_retries = getattr(config, "describe_request_retry_attempts", None)
        return (
            request_retries if isinstance(request_retries, int) else DEFAULT_REQUEST_RETRY_ATTEMPTS,
            (
                describe_retries
                if isinstance(describe_retries, int)
                else DEFAULT_DESCRIBE_RETRY_ATTEMPTS
            ),
        )

    def get_call_executor(self, service: str) -> Any:
        """Return the retry/circuit-breaker executor for a non-handler caller.

        The executor preserves the original ``ClientError`` for callers that
        interpret AWS error codes themselves; pass ``preserve_client_error=True``.
        """
        executor = self._call_executors.get(service)
        if executor is None:
            from orb.providers.aws.resilience.call_executor import AWSCallExecutor

            with self._cache_lock:
                executor = self._call_executors.get(service)
                if executor is None:
                    executor = AWSCallExecutor(
                        self._logger,
                        handler_type=service,
                        provider_name=self._provider_name,
                        config_port=self._config_value_port,
                        attempts_provider=self.retry_attempts,
                    )
                    self._call_executors[service] = executor
        return executor

    def execute_with_circuit_breaker(
        self, service: str, operation: str, func: Any, *args: Any, **kwargs: Any
    ) -> Any:
        """Execute an AWS operation with retry and per-operation circuit breaker protection.

        Raises the original ``ClientError`` on failure so callers can keep
        interpreting AWS error codes.
        """
        return self.get_call_executor(service).execute(
            func,
            *args,
            operation_type="read_only",
            operation_name=operation,
            preserve_client_error=True,
            **kwargs,
        )
