"""Domain-level operation types and value objects.

This module defines provider-agnostic operation types that belong in the domain layer.
Infrastructure implementations can map these to concrete provider operations.
"""

from copy import deepcopy
from dataclasses import KW_ONLY, dataclass, field, fields, replace
from enum import Enum
from typing import Any, Optional

from orb.domain.base import operation_fields as _fields


class OperationType(str, Enum):
    """Types of operations that can be executed via providers."""

    CREATE_INSTANCES = "create_instances"
    TERMINATE_INSTANCES = "terminate_instances"
    GET_INSTANCE_STATUS = "get_instance_status"
    DESCRIBE_RESOURCE_INSTANCES = "describe_resource_instances"
    VALIDATE_TEMPLATE = "validate_template"
    GET_AVAILABLE_TEMPLATES = "get_available_templates"
    HEALTH_CHECK = "health_check"
    RESOLVE_IMAGE = "resolve_image"
    START_INSTANCES = "start_instances"
    STOP_INSTANCES = "stop_instances"
    CLEANUP_MACHINE_RESOURCES = "cleanup_machine_resources"
    GET_MACHINE_HEALTH = "get_machine_health"
    GET_MACHINE_METRICS = "get_machine_metrics"
    TAG_INSTANCES = "tag_instances"
    CANCEL_PROVISIONING = "cancel_provisioning"
    CLEANUP_ORPHANED_RESOURCES = "cleanup_orphaned_resources"


@dataclass
class Operation:
    """Value object representing a provider operation to be executed.

    This is a domain-level abstraction that doesn't depend on infrastructure.

    Per-operation data travels on the typed keyword-only fields. ``parameters``
    is a compatibility mirror: entries given there fill unset typed fields, and
    set typed fields are mirrored back into it. A key holding None counts as
    unset. Values are never coerced.
    """

    operation_type: OperationType
    parameters: dict[str, Any] = field(default_factory=dict)
    context: Optional[dict[str, Any]] = None
    request: Optional["Request"] = None
    template: Optional["Template"] = None
    _: KW_ONLY
    instance_ids: Optional[list[str]] = None
    resource_ids: Optional[list[str]] = None
    machine_ids: Optional[list[str]] = None
    resource_id: Optional[str] = None
    resource_mapping: Optional[dict[str, tuple[Optional[str], int]]] = None
    machine_coordinates: Optional[dict[str, dict[str, Any]]] = None
    machine: Optional["Machine"] = None
    provider_api: Optional[Any] = None  # a name, or an enum member carrying one
    template_id: Optional[str] = None
    count: Optional[int] = None
    requested_count: Optional[int] = None
    request_metadata: Optional[dict[str, Any]] = None
    instance_tags: Optional[dict[str, dict[str, str]]] = None
    image_specifications: Optional[list[Any]] = None
    provider_data: Optional[dict[str, Any]] = None
    force_cleanup: Optional[bool] = None
    visibility_probe: Optional[bool] = None
    deallocate: Optional[bool] = None
    template_config: Optional[dict[str, Any]] = None
    request_id: Optional[str] = None
    origin_request_id: Optional[str] = None
    region: Optional[str] = None
    zone: Optional[str] = None
    zones: Optional[list[str]] = None
    source_image_family: Optional[str] = None
    source_image_project: Optional[str] = None
    tag_resources: Optional[bool] = None
    range: Optional[str] = None
    window_seconds: Optional[int] = None
    period_seconds: Optional[int] = None
    dry_run: Optional[bool] = None
    force: Optional[bool] = None
    min_age_hours: Optional[int] = None

    def __post_init__(self) -> None:
        """Validate operation parameters, fold them into typed fields and mirror back."""
        if not isinstance(self.parameters, dict):
            raise ValueError("Operation parameters must be a dictionary")

        if "request" in self.parameters:
            raise ValueError("Pass the request as Operation.request, not as a parameters entry")

        if not isinstance(self.parameters.get("template", {}), dict):
            raise ValueError("Pass the template aggregate as Operation.template")

        if self.context is not None and not isinstance(self.context, dict):
            raise ValueError("Operation context must be a dictionary or None")

        self._adopt_parameters()

    def _adopt_parameters(self) -> None:
        """Fold ``parameters`` into the typed fields, then mirror the fields back."""
        _fields.fold_parameters(self)
        object.__setattr__(
            self,
            "parameters",
            _fields.ParametersMirror(self, {**self.parameters, **_fields.typed_values(self)}),
        )

    def __setattr__(self, name: str, value: Any) -> None:
        mirror = self.__dict__.get("parameters")
        mirrored = isinstance(mirror, _fields.ParametersMirror)
        if name == "parameters" and mirrored:
            # Assigning a new dict replaces every typed value it can carry.
            for typed in _fields.TYPED_FIELDS:
                object.__setattr__(self, typed, None)
            object.__setattr__(self, name, value)
            self._adopt_parameters()
            return
        object.__setattr__(self, name, value)
        if name in _fields.TYPED_FIELDS and isinstance(mirror, _fields.ParametersMirror):
            mirror.sync(_fields.key_for(name, self.operation_type), value)

    @property
    def raw_template(self) -> Optional[dict[str, Any]]:
        """Free-form template columns supplied through ``parameters`` (read by OCI only)."""
        return _fields.derive_raw_template(self)

    def typed_values(self) -> dict[str, Any]:
        """Return ``{parameters key: value}`` for every typed field that is set."""
        return _fields.typed_values(self)

    def parameter_keys(self) -> frozenset[str]:
        """Return the names in ``parameters``, typed and free-form, without their values."""
        return frozenset(self.parameters)

    def __copy__(self) -> "Operation":
        return replace(self, parameters=dict(self.parameters))

    def __deepcopy__(self, memo: dict[int, Any]) -> "Operation":
        init = {f.name: deepcopy(getattr(self, f.name), memo) for f in fields(self) if f.init}
        init["parameters"] = deepcopy(dict(self.parameters), memo)
        return type(self)(**init)


@dataclass
class OperationResult:
    """Value object representing the result of an operation.

    This is a domain-level abstraction for operation results.
    """

    success: bool
    data: Any = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    metadata: dict[str, Any] = None  # type: ignore[assignment]  # assigns None to a name declared dict[str, Any]

    def __post_init__(self) -> None:
        """Initialize metadata if not provided."""
        if self.metadata is None:
            self.metadata = {}

    @classmethod
    def success_result(
        cls, data: Any = None, metadata: Optional[dict[str, Any]] = None
    ) -> "OperationResult":
        """Create a successful result."""
        return cls(success=True, data=data, metadata=metadata or {})

    @classmethod
    def error_result(
        cls,
        error_message: str,
        error_code: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> "OperationResult":
        """Create an error result."""
        return cls(
            success=False,
            error_message=error_message,
            error_code=error_code,
            metadata=metadata or {},
        )


# Imported last: the aggregates import this package, and Operation names them in annotations.
from orb.domain.machine.aggregate import Machine  # noqa: E402  # imported last: the aggregates import this package first
from orb.domain.request.aggregate import Request  # noqa: E402  # imported last: the aggregates import this package first
from orb.domain.template.template_aggregate import Template  # noqa: E402  # imported last: the aggregates import this package first
