"""
HTTP error response handler for standardized HTTP error responses.

Extracted from ExceptionHandler to separate HTTP concerns from general exception handling.
Provides consistent HTTP status codes and response formatting for all exception types.
"""

from http import HTTPStatus
from typing import Callable

from orb.domain.base.exceptions import (
    BusinessRuleViolationError,
    ConcurrencyError,
    ConfigurationError,
    DuplicateError,
    EntityNotFoundError,
    InfrastructureError,
    ValidationError,
)
from orb.domain.machine.exceptions import (
    MachineNotFoundError,
    MachineValidationError,
)
from orb.domain.request.exceptions import (
    RequestNotFoundError,
    RequestValidationError,
)
from orb.domain.request.termination_confirmation import (
    InstanceStillVisibleError,
    TerminationNotVerifiedError,
)
from orb.domain.template.exceptions import (
    TemplateNotFoundError,
    TemplateValidationError,
)
from orb.infrastructure.error.categories import ErrorCategory, ErrorCode
from orb.infrastructure.error.responses import ErrorResponse, _safe_details
from orb.infrastructure.logging.logger import get_logger

# Longest validation reason sent to a caller.
_MAX_REASON_LENGTH = 500


class HTTPErrorResponseHandler:
    """
    Handles HTTP error response formatting for all exception types.

    Provides consistent HTTP status codes and response structures
    while maintaining domain exception semantics.
    """

    def __init__(self) -> None:
        """Initialize HTTP error response handler."""
        self._logger = get_logger(__name__)
        self._http_handlers: dict[type[Exception], Callable[[Exception], ErrorResponse]] = {}
        self._register_http_handlers()

    def handle_error_for_http(self, exception: Exception) -> ErrorResponse:
        """Handle an exception and return a standardized HTTP error response."""
        handler = self._get_http_handler(type(exception))
        return handler(exception)

    def _get_http_handler(
        self, exception_type: type[Exception]
    ) -> Callable[[Exception], ErrorResponse]:
        """Get the appropriate HTTP handler for an exception type."""
        # Check for exact match first
        if exception_type in self._http_handlers:
            return self._http_handlers[exception_type]

        # Check inheritance hierarchy
        for exc_type, handler in self._http_handlers.items():
            if issubclass(exception_type, exc_type):
                return handler

        # Default handler
        return self._handle_unexpected_error_http

    def _register_http_handlers(self) -> None:
        """Register HTTP error handlers."""
        self._http_handlers = {  # type: ignore[misc]  # _http_handlers is set on HTTPErrorResponseHandler dynamically, outside its declared attributes
            # Domain errors
            ValidationError: self._handle_validation_error_http,
            EntityNotFoundError: self._handle_not_found_error_http,
            BusinessRuleViolationError: self._handle_business_rule_error_http,
            ConcurrencyError: self._handle_concurrency_error_http,
            DuplicateError: self._handle_duplicate_error_http,
            InstanceStillVisibleError: self._handle_termination_conflict_http,
            TerminationNotVerifiedError: self._handle_termination_conflict_http,
            # Request errors
            RequestNotFoundError: self._handle_request_not_found_http,
            RequestValidationError: self._handle_request_validation_http,
            # Machine errors
            MachineNotFoundError: self._handle_machine_not_found_http,
            MachineValidationError: self._handle_machine_validation_http,
            # Template errors
            TemplateNotFoundError: self._handle_template_not_found_http,
            TemplateValidationError: self._handle_template_validation_http,
            # Infrastructure errors
            InfrastructureError: self._handle_infrastructure_error_http,
            ConfigurationError: self._handle_configuration_error_http,
        }

    def _handle_validation_error_http(self, exception: ValidationError) -> ErrorResponse:
        """Handle validation errors for HTTP responses."""
        self._logger.warning(
            "Validation error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.INVALID_INPUT,
            message="Invalid input",
            category=ErrorCategory.VALIDATION,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.BAD_REQUEST,
        )

    def _handle_not_found_error_http(self, exception: EntityNotFoundError) -> ErrorResponse:
        """Handle not found errors for HTTP responses."""
        self._logger.warning(
            "Resource not found: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message="Resource not found",
            category=ErrorCategory.NOT_FOUND,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.NOT_FOUND,
        )

    def _handle_concurrency_error_http(self, exception: ConcurrencyError) -> ErrorResponse:
        """Handle concurrency conflict errors for HTTP responses."""
        return ErrorResponse(
            error_code="CONCURRENCY_ERROR",
            message="The resource was modified concurrently; please retry.",
            category=ErrorCategory.BUSINESS_RULE,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.CONFLICT,
        )

    def _handle_duplicate_error_http(self, exception: DuplicateError) -> ErrorResponse:
        """Handle duplicate resource errors for HTTP responses."""
        self._logger.warning(
            "Duplicate resource: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code="DUPLICATE_ERROR",
            message="A duplicate resource already exists",
            category=ErrorCategory.BUSINESS_RULE,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.CONFLICT,
        )

    def _handle_termination_conflict_http(
        self, exception: BusinessRuleViolationError
    ) -> ErrorResponse:
        """Report an unconfirmed termination as a conflict with the instance's current state."""
        self._logger.warning(
            "Termination not confirmed: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        still_visible = isinstance(exception, InstanceStillVisibleError)
        raw_details = getattr(exception, "details", {})
        details = _safe_details(raw_details)
        machine_ids = raw_details.get("machine_ids")
        details["machine_ids"] = list(machine_ids) if isinstance(machine_ids, (list, tuple)) else []
        return ErrorResponse(
            error_code="INSTANCE_STILL_VISIBLE" if still_visible else "TERMINATION_NOT_VERIFIED",
            message=exception.message,
            category=ErrorCategory.BUSINESS_RULE,
            details=details,
            http_status=HTTPStatus.CONFLICT,
        )

    def _handle_business_rule_error_http(
        self, exception: BusinessRuleViolationError
    ) -> ErrorResponse:
        """Handle business rule violations for HTTP responses."""
        self._logger.warning(
            "Business rule violation: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="Request could not be processed",
            category=ErrorCategory.BUSINESS_RULE,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.UNPROCESSABLE_ENTITY,
        )

    def _handle_request_not_found_http(self, exception: RequestNotFoundError) -> ErrorResponse:
        """Handle request not found errors for HTTP responses."""
        self._logger.warning(
            "Request not found: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.REQUEST_NOT_FOUND,
            message="Request not found",
            category=ErrorCategory.NOT_FOUND,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.NOT_FOUND,
        )

    def _handle_request_validation_http(self, exception: RequestValidationError) -> ErrorResponse:
        """Handle request validation errors for HTTP responses."""
        self._logger.warning(
            "Request validation error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.INVALID_INPUT,
            message="Invalid input",
            category=ErrorCategory.VALIDATION,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.BAD_REQUEST,
        )

    def _handle_machine_not_found_http(self, exception: MachineNotFoundError) -> ErrorResponse:
        """Handle machine not found errors for HTTP responses."""
        self._logger.warning(
            "Machine not found: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.MACHINE_NOT_FOUND,
            message="Machine not found",
            category=ErrorCategory.NOT_FOUND,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.NOT_FOUND,
        )

    def _handle_machine_validation_http(self, exception: MachineValidationError) -> ErrorResponse:
        """Handle machine validation errors for HTTP responses."""
        self._logger.warning(
            "Machine validation error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.INVALID_INPUT,
            message="Invalid input",
            category=ErrorCategory.VALIDATION,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.BAD_REQUEST,
        )

    def _handle_template_not_found_http(self, exception: TemplateNotFoundError) -> ErrorResponse:
        """Handle template not found errors for HTTP responses."""
        self._logger.warning(
            "Template not found: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.TEMPLATE_NOT_FOUND,
            message="Template not found",
            category=ErrorCategory.NOT_FOUND,
            details=_safe_details(getattr(exception, "details", {})),
            http_status=HTTPStatus.NOT_FOUND,
        )

    def _handle_template_validation_http(self, exception: TemplateValidationError) -> ErrorResponse:
        """Handle template validation errors for HTTP responses."""
        self._logger.warning(
            "Template validation error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        # The exception message may carry internals, so it is never sent. A raiser
        # that has a caller-safe description of what is wrong with the template
        # passes it as ``details["reason"]``, which the caller needs to fix it.
        raw_details = getattr(exception, "details", {})
        details = _safe_details(raw_details)
        reason = raw_details.get("reason")
        if isinstance(reason, str) and reason:
            details["reason"] = reason[:_MAX_REASON_LENGTH]
        return ErrorResponse(
            error_code=ErrorCode.INVALID_INPUT,
            message="Invalid input",
            category=ErrorCategory.VALIDATION,
            details=details,
            http_status=HTTPStatus.BAD_REQUEST,
        )

    def _handle_infrastructure_error_http(self, exception: InfrastructureError) -> ErrorResponse:
        """Handle infrastructure errors for HTTP responses."""
        self._logger.error(
            "Infrastructure error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.EXTERNAL_SERVICE_ERROR,
            message="An infrastructure error occurred",
            category=ErrorCategory.INFRASTRUCTURE,
            details={},
            http_status=HTTPStatus.SERVICE_UNAVAILABLE,
        )

    def _handle_configuration_error_http(self, exception: ConfigurationError) -> ErrorResponse:
        """Handle configuration errors for HTTP responses."""
        self._logger.error(
            "Configuration error: %s",
            str(exception),
            extra={"details": getattr(exception, "details", {})},
        )
        return ErrorResponse(
            error_code=ErrorCode.INTERNAL_ERROR,
            message="A configuration error occurred",
            category=ErrorCategory.INTERNAL,
            details={},
            http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    def _handle_unexpected_error_http(self, exception: Exception) -> ErrorResponse:
        """Handle unexpected errors for HTTP responses."""
        self._logger.error(
            "Unexpected error (%s): %s",
            type(exception).__name__,
            str(exception),
        )
        return ErrorResponse(
            error_code=ErrorCode.UNEXPECTED_ERROR,
            message="An unexpected error occurred",
            category=ErrorCategory.INTERNAL,
            details={"error_type": type(exception).__name__},
            http_status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )
