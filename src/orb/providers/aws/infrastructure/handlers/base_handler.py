"""
Integrated AWS Handler Base Class following Clean Architecture and CQRS patterns.

This module provides a integrated base handler that combines the best features of both
AWSHandler and BaseAWSHandler patterns while maintaining clean architecture principles
and clean integration with our DI/CQRS system.
"""

import asyncio
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable, Iterable, Optional, TypeVar

from botocore.exceptions import ClientError

from orb.domain.base.exceptions import InfrastructureError
from orb.domain.base.provider_handler_base import BaseProviderHandler
from orb.infrastructure.di.injectable import injectable

if TYPE_CHECKING:
    from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.domain.base.ports import (
    ConfigSectionsPort,
    ErrorHandlingPort,
    LoggingPort,
    ProviderConfigPort,
)
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.infrastructure.resilience import CircuitBreakerOpenError, MaxRetriesExceededError
from orb.providers.aws.configuration.cleanup_config import CleanupConfig
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import (
    AuthorizationError,
    AWSConfigurationError,
    AWSEntityNotFoundError,
    AWSError,
    AWSValidationError,
    NetworkError,
    QuotaExceededError,
    RateLimitError,
    ResourceInUseError,
)
from orb.providers.aws.infrastructure.aws_client import AWSClient
from orb.providers.aws.infrastructure.handlers.launch_template_cleanup import (
    LaunchTemplateCleanupService,
)
from orb.providers.aws.infrastructure.tags import build_resource_tags
from orb.providers.aws.resilience.call_executor import (
    EVENTUAL_CONSISTENCY_ERRORS,
    AWSCallExecutor,
)
from orb.providers.aws.resilience.retry_classifier import is_retryable_client_error
from orb.providers.base.handler import ProviderHandlerBase

T = TypeVar("T")
TRequest = TypeVar("TRequest")
TResponse = TypeVar("TResponse")


@injectable
class AWSHandler(ProviderHandlerBase, ABC):
    """
    Integrated AWS handler base class following Clean Architecture and CQRS patterns.

    This class provides the foundation for all AWS handlers in the system,
    combining the best features of both synchronous and asynchronous patterns:

    - Clean Architecture compliance with dependency injection
    - CQRS-aligned error handling and logging
    - Professional retry logic with circuit breaker support
    - Performance monitoring and metrics collection
    - Consistent constructor pattern across all handlers
    - Template method pattern for extensibility
    - AWS-specific optimizations and error handling

    Architecture Alignment:
    - Follows same patterns as other base handlers in the system
    - Appropriate DI integration with standardized dependencies
    - Clean separation of concerns
    - Professional error handling and logging
    """

    def __init__(
        self,
        aws_client: AWSClient,
        logger: LoggingPort,
        aws_ops,
        launch_template_manager,
        request_adapter=None,
        machine_adapter=None,
        error_handler: Optional[ErrorHandlingPort] = None,
        aws_native_spec_service: Optional[Any] = None,
        config_port: Optional[ProviderConfigPort] = None,
        provider_name: Optional[str] = None,
        config_sections_port: Optional[ConfigSectionsPort] = None,
    ) -> None:
        """
        Initialize AWS handler with standardized dependencies.

        Args:
            aws_client: AWS client for API operations
            logger: Logging port for operation logging
            aws_ops: AWS operations utility (required)
            launch_template_manager: Launch template manager (required)
            request_adapter: Request adapter for terminating instances (optional)
            machine_adapter: Machine adapter for provider-specific instance mapping (optional)
            error_handler: Error handling port for exception management (optional)
            provider_name: Exact instance name of the provider this handler serves,
                used to scope provider-specific configuration lookups (optional)
        """
        self.aws_client = aws_client
        self._logger = logger
        self.launch_template_manager = launch_template_manager
        self._machine_adapter = machine_adapter
        self.error_handler = error_handler
        self.aws_native_spec_service = aws_native_spec_service
        self.config_port = config_port
        self.config_sections_port = config_sections_port
        self._provider_name = provider_name
        self.max_retries = 3
        self.base_delay = 1  # seconds
        self.max_delay = 10  # seconds

        # Single owner of retries, circuit breaking and error shaping.
        self._call_executor = AWSCallExecutor(
            logger,
            handler_type=self._get_service_name(),
            provider_name=provider_name,
            config_port=config_port,
            attempts_provider=self._resolve_retry_attempts,
            error_converter=self._convert_client_error,
        )

        # Launch-template cleanup is its own concern — extracted to a service.
        self._lt_cleanup = LaunchTemplateCleanupService(
            aws_client,
            config_port,
            logger,
            config_port_provider=lambda: self.config_port,
            config_sections_port=config_sections_port,
            config_sections_port_provider=lambda: self.config_sections_port,
        )

        # Setup required dependencies
        self._setup_aws_operations(aws_ops)
        self._setup_dependencies(request_adapter, machine_adapter)

    def _setup_aws_operations(self, aws_ops) -> None:
        """Configure AWS operations utility - eliminates duplication across handlers."""
        self.aws_ops = aws_ops
        if hasattr(aws_ops, "set_retry_method"):
            aws_ops.set_retry_method(self._retry_with_backoff)
        if hasattr(aws_ops, "set_pagination_method"):
            aws_ops.set_pagination_method(self._paginate)

    def _setup_dependencies(self, request_adapter, machine_adapter) -> None:
        """Configure optional dependencies - eliminates duplication across handlers."""
        self._request_adapter = request_adapter

        # Standardized logging for request adapter status
        if request_adapter:
            self._logger.debug("Successfully initialized request adapter")
        else:
            self._logger.debug("No request adapter provided, will use EC2 client directly")

        if machine_adapter:
            self._logger.debug("Machine adapter provided for AWS handler")

    def acquire_hosts(self, request: Request, aws_template: AWSTemplate) -> dict[str, Any]:
        """
        Acquire hosts using the specified AWS template.

        Validates common prerequisites then delegates to _acquire_hosts_internal.

        Args:
            request: The request to fulfill
            aws_template: The AWS template to use

        Returns:
            dict[str, Any]: Structured result with resource IDs and instance data

        Raises:
            AWSValidationError: If the template is invalid
            QuotaExceededError: If AWS quotas would be exceeded
            InfrastructureError: For other AWS API errors
        """
        self._validate_prerequisites(aws_template)
        return self._acquire_hosts_internal(request, aws_template)

    @abstractmethod
    def _acquire_hosts_internal(
        self, request: Request, aws_template: AWSTemplate
    ) -> dict[str, Any]:
        """
        Handler-specific host acquisition logic.

        Called by acquire_hosts after common prerequisites have been validated.
        Subclasses implement their AWS-specific provisioning here.

        Args:
            request: The request to fulfill
            aws_template: The AWS template to use

        Returns:
            dict[str, Any]: Structured result with resource IDs and instance data
        """

    @abstractmethod
    def check_hosts_status(self, request: Request) -> "CheckHostsStatusResult":
        """Check the status of hosts for a request.

        Returns a ``CheckHostsStatusResult`` containing both per-instance
        detail dicts and the provider's ``ProviderFulfilment`` verdict.

        Every concrete handler MUST emit a ``ProviderFulfilment`` — no
        fallback to count-based logic is permitted.  The application layer
        raises ``ProviderContractError`` if fulfilment is absent.

        Args:
            request: The request to check

        Returns:
            CheckHostsStatusResult with instances and fulfilment verdict.

        Raises:
            AWSEntityNotFoundError: If the AWS resource is not found
            InfrastructureError: For other AWS API errors
        """

    def _extract_instance_ids(self, api_response: dict[str, Any], extractor: Any) -> list[str]:
        """Extract instance IDs from API response if available."""
        return extractor(api_response)

    def _resolve_provider_api(
        self, request: Request, aws_template: Optional[AWSTemplate] = None
    ) -> str:
        """Resolve the provider_api value to stamp onto instance data.

        Priority order:
          1. ``aws_template.provider_api`` — explicit template-level override
          2. ``request.metadata["provider_api"]`` — per-request metadata
          3. ``request.provider_api`` — top-level request field
          4. ``self._default_provider_api()`` — handler-specific default

        Args:
            request: The ORB request object.
            aws_template: The AWS template (optional).  When present, its
                ``provider_api`` attribute takes highest priority.

        Returns:
            Resolved provider_api string.
        """
        value = aws_template.provider_api if aws_template is not None else None
        if value:
            return value.value if hasattr(value, "value") else str(value)
        value = request.metadata.get("provider_api")
        if value:
            return value
        value = request.provider_api
        if value:
            return value
        return self._default_provider_api()

    def _default_provider_api(self) -> str:
        """Return the default provider_api string for this handler type.

        Subclasses must override this method to return their handler-specific
        default (e.g. ``"EC2Fleet"``, ``"SpotFleet"``, ``"ASG"``,
        ``"RunInstances"``).

        Raises:
            NotImplementedError: If the subclass has not implemented this method.
        """
        raise NotImplementedError(f"{type(self).__name__} must implement _default_provider_api()")

    def _format_instance_data(
        self,
        instance_details: list[dict[str, Any]],
        resource_id: str,
        provider_api_value: str,
    ) -> list[dict[str, Any]]:
        """Stamp resource_id and provider_api onto each instance dict.

        instance_details is already in snake_case domain format from _get_instance_details.
        Subclasses resolve provider_api_value via _resolve_provider_api and pass it here.
        """
        result = []
        for inst in instance_details:
            stamped = dict(inst)
            stamped.setdefault("resource_id", resource_id)
            stamped.setdefault("provider_api", provider_api_value)
            result.append(stamped)
        return result

    @abstractmethod
    def release_hosts(
        self,
        machine_ids: list[str],
        resource_mapping: Optional[dict[str, tuple[Optional[str], int]]] = None,
        request_id: str = "",
    ) -> None:
        """
        Release hosts by instance ID.

        Args:
            machine_ids: List of instance IDs to terminate
            resource_mapping: Optional mapping of instance_id to (resource_id, desired_capacity)
                              for intelligent resource management (e.g. ASG/fleet capacity reduction)
            request_id: Original provisioning request ID, used for launch template cleanup

        Raises:
            AWSEntityNotFoundError: If the AWS resource is not found
            InfrastructureError: For other AWS API errors
        """

    @abstractmethod
    def cancel_resource(self, resource_id: str, request_id: str) -> dict[str, Any]:
        """
        Cancel the AWS resource associated with a request.

        Called when a request needs to be cancelled before instances are
        assigned. Each handler implements the appropriate teardown for its
        resource type (delete fleet, cancel spot fleet, delete ASG, etc.).

        Args:
            resource_id: The AWS resource ID (fleet ID, ASG name, etc.)
            request_id: The ORB request ID, used for launch template cleanup

        Returns:
            Dictionary with cancellation results containing at minimum a
            ``status`` key of ``"success"`` or ``"error"``.
        """

    def cancel_resource_with_members(
        self, resource_id: str, request_id: str, instance_ids: list[str]
    ) -> dict[str, Any]:
        """Cancel a resource, given the instances created for it.

        Fleet and group handlers abort the resource itself and ignore the ids;
        handlers that launch instances directly override this to terminate them.
        """
        return self.cancel_resource(resource_id, request_id)

    @classmethod
    @abstractmethod
    def get_example_templates(cls) -> list[Template]:
        """
        Get example templates for this handler.

        Returns:
            List of example Template objects for this handler type
        """

    def _retry_with_backoff(
        self,
        func: Callable[..., T],
        *args,
        operation_type: str = "standard",
        non_retryable_errors: Optional[list[str]] = None,
        log_payload: bool = True,
        log_response: bool = True,
        operation_name: Optional[str] = None,
        retryable_errors: Optional[frozenset[str]] = None,
        preserve_client_error: bool = False,
        **kwargs,
    ) -> T:
        """
        Execute a function through the shared AWS call executor.

        Args:
            func: Function to execute
            *args: Positional arguments for the function
            operation_type: Type of operation (critical, standard, read_only)
            non_retryable_errors: Error codes attempted once and not counted by the
                circuit breaker
            operation_name: Name of the operation (defaults to ``func.__name__``);
                keys the circuit breaker, so it is required for critical calls whose
                function has no usable name
            retryable_errors: Extra error codes retried for this call only
            preserve_client_error: Raise the original ``ClientError`` rather than a
                typed domain error
            **kwargs: Keyword arguments for the function

        Returns:
            The function's return value

        Raises:
            CircuitBreakerOpenError: When the operation's circuit breaker is open
            The typed domain error once retries are exhausted (the original
            ``ClientError`` is its ``__cause__``)
        """
        return self._call_executor.execute(
            func,
            *args,
            operation_type=operation_type,
            operation_name=operation_name,
            non_retryable_errors=non_retryable_errors,
            retryable_errors=retryable_errors,
            preserve_client_error=preserve_client_error,
            log_payload=log_payload,
            log_response=log_response,
            **kwargs,
        )

    def _resolve_retry_attempts(self) -> tuple[int, int]:
        """Return ``(request_retries, describe_retries)`` from the provider config."""
        from orb.providers.aws.resilience.call_executor import (
            DEFAULT_DESCRIBE_RETRY_ATTEMPTS,
            DEFAULT_REQUEST_RETRY_ATTEMPTS,
        )

        provider_config = self.aws_client.get_selected_aws_provider_config()
        # getattr: the selected config may be absent or a loosely typed stand-in
        request_retries = getattr(provider_config, "request_retry_attempts", None)
        # getattr: the selected config may be absent or a loosely typed stand-in
        describe_retries = getattr(provider_config, "describe_request_retry_attempts", None)
        return (
            request_retries if isinstance(request_retries, int) else DEFAULT_REQUEST_RETRY_ATTEMPTS,
            (
                describe_retries
                if isinstance(describe_retries, int)
                else DEFAULT_DESCRIBE_RETRY_ATTEMPTS
            ),
        )

    def _get_service_name(self) -> str:
        """Get service name from handler class name."""
        return self.get_handler_type()

    def _get_circuit_breaker_config(self) -> dict[str, int]:
        """
        Get circuit breaker configuration from config_port or return defaults.

        Returns:
            Dictionary with circuit breaker configuration:
            - failure_threshold: Number of failures before opening circuit
            - reset_timeout: Time to wait before attempting recovery (maps from recovery_timeout)
            - half_open_timeout: Seconds a half-open probe may run before another is admitted
        """
        return self._call_executor.circuit_breaker_config()

    def _get_retry_strategy_config(
        self,
        operation_type: str,
        service_name: str,
        operation_name: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Get retry strategy configuration based on operation type.

        Args:
            operation_type: Type of operation (critical, standard, read_only)
            service_name: AWS service name
            operation_name: Specific operation name for auto-detection

        Returns:
            Dictionary with retry configuration
        """
        return self._call_executor.strategy_config(operation_type, operation_name)

    # Pattern matching AWS temporary credential access key prefixes — strip if
    # accidentally included in an error message.
    _ACCESS_KEY_RE = re.compile(r"A[KS]IA[A-Z0-9]{16}", re.ASCII)

    @classmethod
    def _redact_aws_message(cls, message: str) -> str:
        """Remove access-key-like tokens from an AWS error message."""
        return cls._ACCESS_KEY_RE.sub("[REDACTED]", message)

    def _discard_override_version_if_rejected(
        self, error: BaseException, launch_template_result: Any, request: Request
    ) -> None:
        """Delete the request's override launch template version after a rejected create.

        Only a rejection AWS will not retry proves nothing launched with the
        version. The error must be a ``ClientError`` or carry one as its
        cause; an open circuit breaker, a timeout, a connection error or a
        retryable error that outlasted the retries keeps the version, since a
        lost response may have launched capacity that uses it.
        """
        if isinstance(error, CircuitBreakerOpenError):
            return
        client_error = error if isinstance(error, ClientError) else error.__cause__
        if not isinstance(client_error, ClientError) or is_retryable_client_error(client_error):
            return
        self._discard_override_version(launch_template_result, request)

    def _discard_override_version(self, launch_template_result: Any, request: Request) -> None:
        """Delete the override version this request added to a user launch template."""
        self._lt_cleanup.delete_override_version(
            launch_template_result.template_id,
            launch_template_result.override_version or "",
            str(request.request_id),
        )

    def _convert_client_error(
        self, error: ClientError, operation_name: str = "unknown"
    ) -> Exception:
        """Convert AWS ClientError to domain exception, preserving AWS error details."""
        error_code = error.response["Error"]["Code"]
        raw_message = error.response["Error"]["Message"]
        error_message = self._redact_aws_message(raw_message)

        # Derive the service name from the handler class for error_source attribution.
        service_label = self._get_service_name()
        error_source = f"aws.{service_label}.{operation_name}"

        # Extract the AWS request ID if present (useful for AWS Support cases).
        response_metadata = error.response.get("ResponseMetadata", {})
        aws_request_id: str | None = response_metadata.get("RequestId")

        # Common kwargs carried into every domain exception subclass.
        aws_kwargs: dict[str, Any] = {
            "aws_error_code": error_code,
            "aws_error_message": error_message,
            "aws_request_id": aws_request_id,
            "error_source": error_source,
        }

        if error_code in ["ValidationError", "InvalidParameterValue"]:
            return AWSValidationError(error_message, **aws_kwargs)
        elif error_code in [
            "LimitExceeded",
            "InstanceLimitExceeded",
            "VcpuLimitExceeded",
            "MaxSpotInstanceCountExceeded",
            "ServiceQuotaExceededException",
            "ResourceCountExceeded",
        ]:
            return QuotaExceededError(f"{error_code}: {error_message}", **aws_kwargs)
        elif error_code == "ResourceInUse":
            return ResourceInUseError(error_message, **aws_kwargs)
        elif error_code in ["UnauthorizedOperation", "AccessDenied"]:
            return AuthorizationError(error_message, **aws_kwargs)
        elif error_code == "RequestLimitExceeded":
            return RateLimitError(error_message, **aws_kwargs)
        elif error_code in ["ResourceNotFound", "InvalidInstanceID.NotFound"]:
            return AWSEntityNotFoundError(error_message, **aws_kwargs)
        elif error_code in ["RequestTimeout", "ServiceUnavailable"]:
            return NetworkError(error_message, **aws_kwargs)
        else:
            from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError

            return AWSInfrastructureError(
                f"AWS Error: {error_code} - {error_message}",
                **aws_kwargs,
            )

    def _paginate(self, client_method: Callable, result_key: str, **kwargs) -> list[dict[str, Any]]:
        """
        Paginate through AWS API results.

        Args:
            client_method: The AWS client method to call
            result_key: The key in the response containing the results
            **kwargs: Arguments to pass to the client method

        Returns:
            Combined results from all pages
        """
        from orb.providers.aws.infrastructure.utils import paginate

        return paginate(client_method, result_key, **kwargs)

    def _collect_with_next_token(
        self,
        client_method: Callable,
        result_key: str,
        request_token_param: str = "NextToken",  # noqa: S107  # AWS pagination token key name, not a secret
        response_token_key: str = "NextToken",  # noqa: S107  # AWS pagination token key name, not a secret
        **kwargs,
    ) -> list[dict[str, Any]]:
        """
        Collect results from an AWS operation that uses NextToken-based pagination
        but does not expose a paginator in botocore.

        Args:
            client_method: AWS client method to invoke
            result_key: Key in the response that contains results
            request_token_param: Request parameter for pagination token
            response_token_key: Response key containing the next pagination token
            **kwargs: Additional arguments for the client method

        Returns:
            Aggregated list of result items
        """
        combined_results: list[dict[str, Any]] = []
        next_token: str | None = None

        while True:
            request_kwargs = dict(kwargs)
            if next_token:
                request_kwargs[request_token_param] = next_token

            response = client_method(**request_kwargs)
            combined_results.extend(response.get(result_key, []))

            next_token = response.get(response_token_key)
            if not next_token:
                break

        return combined_results

    def _build_fallback_machine_payload(
        self, inst: dict[str, Any], resource_id: str, provider_api: str = ""
    ) -> dict[str, Any]:
        """Construct minimal machine payload when machine adapter is unavailable."""
        state = inst.get("State")
        status = state.get("Name") if isinstance(state, dict) else state

        launch_time = inst.get("LaunchTime")
        if isinstance(launch_time, datetime):
            launch_time = launch_time.isoformat()

        instance_type = inst.get("InstanceType", "")
        az = (inst.get("Placement") or {}).get("AvailabilityZone")

        # Derive vcpus, availability_zone, region into provider_data (provider-owned fields)
        from orb.providers.aws.utilities.ec2.instances import derive_cpu_ram_from_instance_type

        try:
            vcpus_str, _ = derive_cpu_ram_from_instance_type(instance_type)
            vcpus = int(vcpus_str)
        except (ValueError, TypeError):
            vcpus = 0

        fallback_provider_data: dict[str, Any] = {
            "cloud_host_id": inst.get("InstanceId"),
            "vcpus": vcpus,
            "region": az[:-1] if az else self.aws_client.region_name,
        }
        if az:
            fallback_provider_data["availability_zone"] = az

        return {
            "instance_id": inst.get("InstanceId"),
            "resource_id": resource_id,
            "status": status,
            "private_ip": inst.get("PrivateIpAddress"),
            "public_ip": inst.get("PublicIpAddress"),
            "launch_time": launch_time,
            "instance_type": instance_type,
            "image_id": inst.get("ImageId"),
            "subnet_id": inst.get("SubnetId"),
            "security_group_ids": [sg["GroupId"] for sg in inst.get("SecurityGroups", [])],
            "vpc_id": inst.get("VpcId"),
            "tags": {},
            "price_type": None,
            "provider_api": provider_api,
            "name": inst.get("InstanceId", inst.get("instance_id", "")),
            "status_reason": None,
            "provider_data": fallback_provider_data,
            "metadata": {},
        }

    def _get_instance_details(
        self,
        instance_ids: list[str],
        provider_api: str,
        request_id: Optional[str] = None,
        resource_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Get detailed information about EC2 instances using machine adapter for proper formatting.

        Args:
            instance_ids: List of instance IDs to describe
            request_id: Request ID for machine adapter context (optional)
            resource_id: Resource ID (fleet ID, ASG name, etc.) for machine adapter context (optional)
            provider_api: Provider API type for machine adapter (default: "EC2")

        Returns:
            List of instance details in proper snake_case domain format

        Raises:
            AWSEntityNotFoundError: If any instance is not found
            InfrastructureError: For other AWS API errors
        """
        try:
            # Use AWS client's EC2 client for describe_instances
            response = self._retry_with_backoff(
                lambda: self.aws_client.ec2_client.describe_instances(InstanceIds=instance_ids),
                operation_type="read_only",
                operation_name="describe_instances",
                # Instances just returned by a launch can be briefly unknown to
                # describe calls keyed by instance id.
                retryable_errors=EVENTUAL_CONSISTENCY_ERRORS,
            )

            instances: list[dict[str, Any]] = []
            reservations = response.get("Reservations", [])
            self._logger.debug(
                "Retrieved %d reservations for %d instance IDs",
                len(reservations),
                len(instance_ids),
            )

            for reservation in reservations:
                for instance in reservation.get("Instances", []):
                    # Use machine adapter if available for proper snake_case formatting
                    if self._machine_adapter and request_id and resource_id:
                        try:
                            # Let machine adapter handle the conversion to proper snake_case format
                            machine_data = self._machine_adapter.create_machine_from_aws_instance(
                                instance,
                                request_id=request_id,
                                provider_api=provider_api,
                                resource_id=resource_id,
                            )
                            instances.append(machine_data)
                            self._logger.debug(
                                "Successfully converted instance %s using machine adapter",
                                instance.get("InstanceId"),
                            )
                        except Exception as e:
                            self._logger.warning(
                                "Machine adapter failed for instance %s, using fallback: %s",
                                instance.get("InstanceId"),
                                e,
                            )
                            # Fallback to existing method
                            instances.append(
                                self._build_fallback_machine_payload(
                                    instance, resource_id or "unknown"
                                )
                            )
                    else:
                        # Fallback when machine adapter not available or missing context
                        self._logger.debug(
                            "Using fallback conversion for instance %s (adapter=%s, request_id=%s, resource_id=%s)",
                            instance.get("InstanceId"),
                            bool(self._machine_adapter),
                            bool(request_id),
                            bool(resource_id),
                        )
                        instances.append(
                            self._build_fallback_machine_payload(instance, resource_id or "unknown")
                        )

            self._logger.debug("Converted %d instances to domain format", len(instances))
            return instances

        except (ClientError, MaxRetriesExceededError) as e:
            # The retry wrapper reports exhausted attempts as
            # MaxRetriesExceededError; unwrap it so callers still receive the
            # typed not-found, rate-limit and authorization errors.
            cause = e.last_exception if isinstance(e, MaxRetriesExceededError) else e
            if not isinstance(cause, ClientError):
                self._logger.error("Unexpected error getting instance details: %s", str(e))
                raise InfrastructureError(f"Failed to get instance details: {e!s}")
            error = self._convert_client_error(cause)
            self._logger.error("Failed to get instance details: %s", str(error))
            raise error
        except AWSError as e:
            # Already typed by the retry executor (rate limit, not found, ...).
            self._logger.error("Failed to get instance details: %s", str(e))
            raise
        except Exception as e:
            self._logger.error("Unexpected error getting instance details: %s", str(e))
            raise InfrastructureError(f"Failed to get instance details: {e!s}")

    def _validate_prerequisites(self, template: AWSTemplate) -> None:
        """
        Validate AWS template prerequisites.

        Args:
            template: The AWS template to validate

        Raises:
            AWSValidationError: If prerequisites are not met
        """
        errors = {}

        # Validate image ID
        if not template.machine_image and not template.launch_template_id:
            errors["imageId"] = "Image ID is required when no launchTemplateId is specified"
        # Skip AMI ID format validation as it might have been updated by AWSTemplateAdapter
        # The actual AWS API call will validate the AMI ID format

        # Validate instance type(s)
        if not template.machine_types and not template.launch_template_id:
            errors["instanceType"] = "machine_types must be specified"

        # Validate subnet(s) - subnet_id is a property of subnet_ids, so only
        # check subnet_ids
        if not template.subnet_ids and not template.launch_template_id:
            errors["subnet"] = "At least one subnet must be specified in subnet_ids"

        # Validate security groups
        if not template.security_group_ids and not template.launch_template_id:
            errors["securityGroups"] = "At least one security group is required"

        if errors:
            # Create detailed error message
            error_details = []
            for field, message in errors.items():
                error_details.append(f"{field}: {message}")

            detailed_message = f"Template validation failed - {'; '.join(error_details)}"
            raise AWSValidationError(detailed_message, errors)

    def get_provider_info(self) -> dict[str, Any]:
        """Return basic provider metadata for this handler.

        Satisfies the ProviderMonitoringPort contract. Subclasses may override
        to add handler-specific fields.
        """
        return {
            "provider_type": "aws",
            "handler_type": self.get_handler_type(),
        }

    # Utility methods for AWS operations (keeping existing functionality)
    # get_handler_type is inherited from ProviderHandlerBase.

    def _get_default_capacity_type(self, price_type: str) -> str:
        """Get default target capacity type based on price type."""
        if price_type == "spot":
            return "spot"
        elif price_type == "ondemand":
            return "on-demand"
        else:  # heterogeneous or None
            return "on-demand"

    def _build_resource_tags(
        self,
        request_id: str,
        template: AWSTemplate,
        resource_prefix_key: str,
        provider_api: str,
        *,
        resource_id: Optional[str] = None,
    ) -> list[dict]:
        """Build the flat tag list for an AWS resource.

        Combines a Name tag (prefix + request_id), any template-level tags, and
        the standard ORB system tags into a single merged list.

        Args:
            request_id:          The ORB request UUID (string).
            template:            The AWS template (provides template_id and tags).
            resource_prefix_key: Key passed to config_port.get_resource_prefix
                                 (e.g. "fleet", "spot_fleet", "asg").
            provider_api:        AWS API label for the system tag (e.g. "EC2Fleet").
            resource_id:         Optional name or ID of the ORB-created resource; adds
                                 an orb:resource-id tag when given.

        Returns:
            Merged list of {"Key": k, "Value": v} dicts ready for AWS API calls.
        """
        if self.config_sections_port is None:
            raise AWSConfigurationError(
                "config_sections_port must be injected before calling _build_resource_tags"
            )
        return build_resource_tags(
            config_port=self.config_sections_port,
            request_id=request_id,
            template_id=str(template.template_id),
            resource_prefix_key=resource_prefix_key,
            provider_api=provider_api,
            template_tags=template.tags,
            logger=self._logger,
            resource_id=resource_id,
        )

    def _get_tag_failure_mode(self) -> str:
        """Read on_tag_failure from tagging config, defaulting to 'warn'."""
        try:
            if self.config_port is not None:
                provider_config = self.config_port.get_provider_config()
                if provider_config and hasattr(provider_config, "tagging"):
                    return provider_config.tagging.on_tag_failure
        except Exception as e:
            self._logger.debug("Could not read on_tag_failure from config: %s", e)
        return "warn"

    def _tag_resources_safe(
        self,
        resource_ids: list[str],
        tags: list[dict[str, str]],
        resource_description: str = "",
    ) -> None:
        """Apply tags to resources; behaviour on failure is controlled by on_tag_failure config."""
        try:
            self.aws_client.ec2_client.create_tags(Resources=resource_ids, Tags=tags)
        except Exception as e:
            if self._get_tag_failure_mode() == "fail":
                raise
            self._logger.warning(
                "Failed to tag resources %s%s: %s",
                resource_ids,
                f" ({resource_description})" if resource_description else "",
                e,
            )

    def _get_cleanup_config(self) -> CleanupConfig:
        """Read cleanup config from AWS provider defaults.

        Delegates to :class:`LaunchTemplateCleanupService`.
        """
        return self._lt_cleanup.get_cleanup_config()

    def _cleanup_on_zero_capacity(
        self,
        resource_type: str,
        request_id: str,
        exclude_instance_ids: Optional[Iterable[str]] = None,
    ) -> None:
        """Delete the ORB-managed launch template when a resource reaches zero capacity.

        Delegates to :class:`LaunchTemplateCleanupService`, which checks that cleanup
        is enabled and that the resource type is in the ``resources`` allow-list, deletes
        the ORB-managed template and removes the versions ORB added to a user-provided
        one. All failures are warning-only so that cleanup never blocks the return flow.

        Args:
            resource_type: Cleanup config resource key, e.g. ``"asg"``,
                ``"ec2_fleet"``, or ``"spot_fleet"``.
            request_id: The ORB request ID used to locate the launch template.
            exclude_instance_ids: Instances just submitted for termination; ignored
                when checking whether the request still has live instances.
        """
        self._lt_cleanup.cleanup_on_zero_capacity(
            resource_type,
            request_id,
            exclude_instance_ids,
            delete_template=self._delete_orb_launch_template,
        )

    def _delete_orb_launch_template(
        self, request_id: str, exclude_instance_ids: Optional[Iterable[str]] = None
    ) -> None:
        """Delete the ORB-managed launch template for a request, if one exists.

        Delegates to :class:`LaunchTemplateCleanupService`.
        """
        self._lt_cleanup.delete_orb_launch_template(request_id, exclude_instance_ids)


class BaseAWSHandler(BaseProviderHandler[TRequest, TResponse]):
    """
    Base AWS handler specialized for AWS cloud provider operations.

    Extends BaseProviderHandler with AWS-specific client management,
    retry logic, and error handling.
    """

    def __init__(
        self,
        aws_client,  # Type hint avoided to prevent circular imports
        logger: Optional[LoggingPort] = None,
        error_handler: Optional[ErrorHandlingPort] = None,
        region: Optional[str] = None,
    ) -> None:
        """Initialize base AWS handler."""
        super().__init__("aws", logger, error_handler)
        self.aws_client = aws_client
        self.region = region or "us-east-1"
        self.max_retries = 3
        self.base_delay = 1  # seconds
        self.max_delay = 10  # seconds

    async def validate_provider_request(self, request: TRequest) -> None:
        """Validate AWS request with additional AWS-specific checks."""
        await super().validate_provider_request(request)
        await self.validate_aws_request(request)

    async def validate_aws_request(self, request: TRequest) -> None:
        """
        Validate AWS-specific request properties.

        Override to implement AWS-specific validation.
        """

    async def execute_provider_request(self, request: TRequest) -> TResponse:
        """Execute AWS request with retry logic and error handling."""
        return await self.execute_with_retry(request)

    async def execute_with_retry(self, request: TRequest) -> TResponse:
        """Execute AWS request with exponential backoff retry logic."""
        last_exception = None

        for attempt in range(self.max_retries + 1):
            try:
                return await self.execute_aws_request(request)
            except Exception as e:
                last_exception = e

                if attempt < self.max_retries and self.should_retry(e):
                    delay = min(self.base_delay * (2**attempt), self.max_delay)

                    if self.logger:
                        self.logger.warning(
                            "AWS request failed (attempt %s/%s), retrying in %ss: %s",
                            attempt + 1,
                            self.max_retries + 1,
                            delay,
                            str(e),
                        )

                    await asyncio.sleep(delay)
                    continue
                else:
                    break

        if last_exception is None:
            raise RuntimeError(
                "execute_with_retry completed without attempting any requests "
                f"(max_retries={self.max_retries})"
            )
        raise last_exception

    @abstractmethod
    async def execute_aws_request(self, request: TRequest) -> TResponse:
        """
        Execute core AWS request logic.

        Concrete AWS handlers must implement this method.
        """

    def should_retry(self, exception: Exception) -> bool:
        """Determine if an exception should trigger a retry."""
        if hasattr(exception, "response"):
            error_code = exception.response.get("Error", {}).get("Code", "")  # type: ignore[union-attr]  # response is not declared on Exception; it exists on the runtime object
            retry_codes = [
                "Throttling",
                "ThrottlingException",
                "RequestLimitExceeded",
                "ServiceUnavailable",
                "InternalError",
                "InternalFailure",
            ]
            return error_code in retry_codes
        return False
