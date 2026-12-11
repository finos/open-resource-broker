"""Request aggregate - core request domain logic."""

from datetime import datetime, timezone
from typing import Any, ClassVar, Optional

from pydantic import ConfigDict, Field

from orb.domain.base.diagnostic import FulfilmentDiagnostic
from orb.domain.base.entity import AggregateRoot
from orb.domain.base.events import (
    RequestCompletedEvent,
    RequestCreatedEvent,
    RequestStatusChangedEvent,
)
from orb.domain.constants import REQUEST_ID_PREFIX_ACQUIRE, REQUEST_ID_PREFIX_RETURN
from orb.domain.request.exceptions import InvalidRequestStateError, RequestValidationError
from orb.domain.request.request_types import RequestStatus
from orb.domain.request.value_objects import RequestId, RequestType


class Request(AggregateRoot):
    """Request aggregate root."""

    model_config = ConfigDict(
        frozen=False,
        validate_assignment=True,
        populate_by_name=True,  # Allow both field names and aliases
    )

    # Fields intentionally NOT persisted by RequestSerializer.
    # Adding anything here is a deliberate decision to drop it on save.
    # If you add a field to Request, either add it to RequestSerializer
    # or add it to this set with a comment explaining why.
    _SERIALIZATION_EXCLUDED_FIELDS: ClassVar[frozenset[str]] = frozenset(
        {
            # Inherited from Entity; used as an internal Pydantic/aggregate identity
            # key but request_id is the canonical persisted identifier.
            "id",
            # Inherited from Entity; not written by RequestSerializer — the serializer
            # only persists created_at, started_at, and completed_at.
            "updated_at",
            # Repository bookkeeping, never part of a stored row
            "persisted_revision",
        }
    )

    # Core request identification
    request_id: RequestId
    request_type: RequestType
    provider_type: str
    provider_name: Optional[str] = None

    # Request configuration
    template_id: str
    requested_count: int = 1
    desired_capacity: int = (
        1  # Initially set to same as requested_count, can be modified for capacity management
    )

    # Provider tracking (which provider was used)
    provider_api: Optional[str] = None  # Provider API/service used

    # Resource tracking (what was created)
    # Provider resource identifiers
    resource_ids: list[str] = Field(default_factory=list)
    machine_ids: list[str] = Field(default_factory=list)

    # Request state
    status: RequestStatus = Field(default=RequestStatus.PENDING)
    # Human-readable description of the current status — set by domain methods
    # (fail, cancel, complete, add_failure, update_status) and surfaced to callers
    # via RequestDTO.message.  The HF wire-format "message" key is produced by
    # RequestDTO.from_domain, which maps this field; it is NOT stored separately.
    status_message: Optional[str] = None

    # Results
    successful_count: int = 0
    failed_count: int = 0

    # Lifecycle timestamps
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    first_status_check: Optional[datetime] = None
    last_status_check: Optional[datetime] = None

    # Fulfilment state-machine tracking
    # deadline_at: wall-clock instant past which a still-active request is
    #   swept to a terminal outcome. Set once when the request leaves PENDING.
    # partial_since: first time the request entered PARTIAL_PENDING.
    # last_transition_at: timestamp of the most recent status transition.
    # fulfilment_diagnostic: structured *why* for the current outcome.
    deadline_at: Optional[datetime] = None
    partial_since: Optional[datetime] = None
    last_transition_at: Optional[datetime] = None
    fulfilment_diagnostic: Optional[FulfilmentDiagnostic] = None

    # Request metadata
    metadata: dict[str, Any] = Field(default_factory=dict)
    error_details: dict[str, Any] = Field(default_factory=dict)

    # Provider-specific data
    provider_data: dict[str, Any] = Field(default_factory=dict)

    # Versioning
    version: int = Field(default=0)

    def __init__(self, **data) -> None:
        """Initialize the instance."""
        # Set default ID if not provided
        if "id" not in data:
            data["id"] = data.get("request_id", f"request-{datetime.now(timezone.utc).isoformat()}")

        # Set default timestamps if not provided
        if "created_at" not in data:
            data["created_at"] = datetime.now(timezone.utc)

        super().__init__(**data)

    def get_id(self) -> str:
        """Get the request ID."""
        return str(self.request_id)

    def _rebuild_preserving_events(self, fields: dict[str, Any]) -> "Request":
        """Rebuild the aggregate from a fields dict, carrying domain events forward.

        ``model_validate`` constructs a brand-new instance whose ``_domain_events``
        list is empty, so any events already queued on ``self`` (e.g. a
        RequestStatusChangedEvent emitted by a prior ``_transition`` in the same
        unit of work) would be silently dropped by a subsequent metadata/provider
        mutation. This helper re-attaches those pending events to the rebuilt
        aggregate so subscribers still observe the transition after a mutate-then-
        save sequence.
        """
        rebuilt = Request.model_validate(fields)
        for event in self.get_domain_events():
            rebuilt.add_domain_event(event)
        return rebuilt

    def _status_event(
        self, new_status: RequestStatus, reason: Optional[str] = None
    ) -> RequestStatusChangedEvent:
        """The event for this request moving from its current status to ``new_status``."""
        return RequestStatusChangedEvent(
            aggregate_id=str(self.request_id),
            aggregate_type="Request",
            request_id=str(self.request_id),
            request_type=self.request_type.value,
            provider_type=self.provider_type,
            old_status=self.status.value,
            new_status=new_status.value,
            reason=reason,
        )

    def _rebuild_with_status_event(self, fields: dict[str, Any]) -> "Request":
        """Rebuild from ``fields``, queueing a status change event when the status moved."""
        rebuilt = self._rebuild_preserving_events(fields)
        if rebuilt.status != self.status:
            rebuilt.add_domain_event(self._status_event(rebuilt.status, rebuilt.status_message))
        return rebuilt

    @property
    def resource_id(self) -> Optional[str]:
        """Get the primary resource ID (first in list), or None if no resources."""
        return self.resource_ids[0] if self.resource_ids else None

    def start_processing(self) -> "Request":
        """Mark request as started processing."""
        if self.status != RequestStatus.PENDING:
            raise InvalidRequestStateError(self.status.value, RequestStatus.IN_PROGRESS.value)

        fields = self.model_dump()
        fields["status"] = RequestStatus.IN_PROGRESS
        fields["started_at"] = datetime.now(timezone.utc)
        fields["version"] = self.version + 1

        updated_request = Request.model_validate(fields)

        # Add domain event for status change
        updated_request.add_domain_event(self._status_event(RequestStatus.IN_PROGRESS))

        return updated_request

    def add_failure(
        self, error_message: str, error_details: Optional[dict[str, Any]] = None
    ) -> "Request":
        """Add a failed instance creation."""
        fields = self.model_dump()
        fields["failed_count"] = self.failed_count + 1
        fields["version"] = self.version + 1

        # Update error details
        if error_details:
            current_errors = dict(self.error_details)
            current_errors[f"error_{self.failed_count}"] = {
                "message": error_message,
                "details": error_details,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            fields["error_details"] = current_errors

        # Check if request is complete
        if self.successful_count + fields["failed_count"] >= self.requested_count:
            fields["status"] = (
                RequestStatus.PARTIAL if self.successful_count > 0 else RequestStatus.FAILED
            )
            fields["completed_at"] = datetime.now(timezone.utc)
            fields["status_message"] = f"Request completed with {fields['failed_count']} failures"

        return Request.model_validate(fields)

    def cancel(self, reason: str) -> "Request":
        """Cancel the request."""
        if self.status in [
            RequestStatus.COMPLETED,
            RequestStatus.FAILED,
            RequestStatus.CANCELLED,
        ]:
            raise InvalidRequestStateError(self.status.value, RequestStatus.CANCELLED.value)

        fields = self.model_dump()
        fields["status"] = RequestStatus.CANCELLED
        fields["status_message"] = reason
        fields["completed_at"] = datetime.now(timezone.utc)
        fields["version"] = self.version + 1

        return self._rebuild_with_status_event(fields)

    def complete(self, message: Optional[str] = None) -> "Request":
        """Mark request as completed."""
        fields = self.model_dump()
        fields["status"] = RequestStatus.COMPLETED
        fields["status_message"] = message or "Request completed successfully"
        fields["completed_at"] = datetime.now(timezone.utc)
        fields["version"] = self.version + 1

        updated_request = Request.model_validate(fields)

        # Add domain events
        updated_request.add_domain_event(self._status_event(RequestStatus.COMPLETED, message))

        completion_event = RequestCompletedEvent(
            aggregate_id=str(self.request_id),
            aggregate_type="Request",
            request_id=str(self.request_id),
            request_type=self.request_type.value,
            provider_type=self.provider_type,
            completion_status=RequestStatus.COMPLETED.value,
            machine_ids=self.machine_ids,
        )
        updated_request.add_domain_event(completion_event)

        return updated_request

    def fail(self, error_message: str, error_details: Optional[dict[str, Any]] = None) -> "Request":
        """Mark request as failed."""
        fields = self.model_dump()
        fields["status"] = RequestStatus.FAILED
        fields["status_message"] = error_message
        fields["completed_at"] = datetime.now(timezone.utc)
        fields["version"] = self.version + 1

        if error_details:
            fields["error_details"] = error_details

        return self._rebuild_with_status_event(fields)

    def set_provider_data(self, provider_data: dict[str, Any]) -> "Request":
        """Set provider-specific data."""
        fields = self.model_dump()
        fields["provider_data"] = provider_data
        fields["version"] = self.version + 1
        return self._rebuild_preserving_events(fields)

    def update_metadata(self, updates: dict) -> "Request":
        """Return a copy of the request with ``updates`` merged into its metadata."""
        new_metadata = {**self.metadata, **updates}
        fields = self.model_dump()
        fields["metadata"] = new_metadata
        fields["version"] = self.version + 1
        return self._rebuild_preserving_events(fields)

    def with_last_fulfilment(self, fulfilment_dict: dict) -> "Request":
        """Store a serialized ProviderFulfilment snapshot in metadata.

        The snapshot is written under the key ``last_fulfilment``.  It is a
        plain dict so it survives round-trips through any persistence layer.
        The value is provider-agnostic — ProviderFulfilment is a domain value
        object — so storing it here violates no domain boundary.

        Args:
            fulfilment_dict: Result of ``ProviderFulfilment``-like ``__dict__``
                or ``dataclasses.asdict`` — a plain serialisable dict.

        Returns:
            Updated Request with ``metadata["last_fulfilment"]`` set.
        """
        new_metadata = {**self.metadata, "last_fulfilment": fulfilment_dict}
        fields = self.model_dump()
        fields["metadata"] = new_metadata
        fields["version"] = self.version + 1
        return self._rebuild_preserving_events(fields)

    def with_template_reference(self, template_id: str, version: str) -> "Request":
        """Return a copy of this request pointing at the given template id and version."""
        provider_data = {
            **self.provider_data,
            "launch_template_id": template_id,
            "launch_template_version": version,
        }
        fields = {**self.model_dump(), "provider_data": provider_data, "version": self.version + 1}
        return self._rebuild_preserving_events(fields)

    def get_provider_data(self, key: str, default: Any = None) -> Any:
        """Get provider-specific data value."""
        return self.provider_data.get(key, default)

    def add_resource_id(self, resource_id: str) -> "Request":
        """Add a provider resource ID"""
        if resource_id not in self.resource_ids:
            fields = self.model_dump()
            fields["resource_ids"] = [*self.resource_ids, resource_id]
            fields["version"] = self.version + 1
            return self._rebuild_preserving_events(fields)
        return self

    def remove_resource_id(self, resource_id: str) -> "Request":
        """Remove a resource ID"""
        if resource_id in self.resource_ids:
            fields = self.model_dump()
            fields["resource_ids"] = [rid for rid in self.resource_ids if rid != resource_id]
            fields["version"] = self.version + 1
            return self._rebuild_preserving_events(fields)
        return self

    def add_machine_ids(self, machine_ids: list[str]) -> "Request":
        """Add machine IDs to request."""
        updated_ids = list(set(self.machine_ids + machine_ids))
        return self.model_copy(update={"machine_ids": updated_ids})

    def update_machine_ids(self, machine_ids: list[str]) -> "Request":
        """Update machine IDs (for population)."""
        return self.model_copy(update={"machine_ids": machine_ids})

    def record_status_check(self, now: datetime) -> "Request":
        """Record that the request was polled for status.

        first_status_check is set on the first poll and never overwritten.
        last_status_check is updated on every call.
        """
        return self.model_copy(
            update={
                "first_status_check": self.first_status_check or now,
                "last_status_check": now,
                # Bumped like every other mutation so a version-checked store
                # (SQL) accepts the save instead of rejecting it as stale.
                "version": self.version + 1,
            }
        )

    @property
    def awaiting_resources(self) -> bool:
        """True while the create flow has not yet recorded anything to poll.

        Such a request is still owned by the in-flight create: there is no
        provider resource or machine to ask about, so a status sync has nothing
        to fetch and must not write the request.
        """
        return (
            self.status in (RequestStatus.PENDING, RequestStatus.ACQUIRING)
            and not self.resource_ids
            and not self.machine_ids
        )

    def needs_machine_id_population(self) -> bool:
        """Check if request needs machine ID population."""
        return bool(
            not self.machine_ids and self.resource_ids and self.request_type != RequestType.RETURN
        )

    @property
    def is_complete(self) -> bool:
        """Check if request is complete."""
        return self.status in [
            RequestStatus.COMPLETED,
            RequestStatus.FAILED,
            RequestStatus.CANCELLED,
            RequestStatus.PARTIAL,
        ]

    @property
    def is_successful(self) -> bool:
        """Check if request was successful."""
        return self.status == RequestStatus.COMPLETED

    @property
    def success_rate(self) -> float:
        """Get success rate as percentage."""
        if self.requested_count == 0:
            return 0.0
        return (self.successful_count / self.requested_count) * 100

    @property
    def duration(self) -> Optional[int]:
        """Get request duration in seconds."""
        if self.started_at and self.completed_at:
            return int((self.completed_at - self.started_at).total_seconds())
        elif self.started_at:
            return int((datetime.now(timezone.utc) - self.started_at).total_seconds())
        return None

    def to_provider_format(self, provider_type: str) -> dict[str, Any]:
        """Convert request to provider-specific format."""
        base_format = {
            "request_id": self.request_id,
            "request_type": self.request_type.value,
            "provider_type": self.provider_type,
            "template_id": self.template_id,
            "requested_count": self.requested_count,
            "desired_capacity": self.desired_capacity,
            "status": self.status.value,
            "status_message": self.status_message,
            "successful_count": self.successful_count,
            "failed_count": self.failed_count,
            "created_at": self.created_at.isoformat()
            if self.created_at
            else datetime.now(timezone.utc).isoformat(),
            "metadata": self.metadata,
            "error_details": self.error_details,
            "provider_data": self.provider_data,
            "version": self.version,
        }

        # Add optional timestamps
        if self.started_at:
            base_format["started_at"] = self.started_at.isoformat()
        if self.completed_at:
            base_format["completed_at"] = self.completed_at.isoformat()

        return base_format

    @classmethod
    def create_new_request(
        cls,
        request_type: RequestType,
        template_id: str,
        machine_count: int,
        provider_type: str,  # Provider type must be explicitly specified
        provider_name: Optional[str] = None,  # Specific provider instance
        provider_api: Optional[str] = None,  # Provider API/service used
        metadata: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,  # Allow external ID to be provided
    ) -> "Request":
        """
        Create a new request with domain event generation.

        Args:
            request_type: Type of request (CREATE, TERMINATE, etc.)
            template_id: Template identifier
            machine_count: Number of machines requested
            provider_type: Cloud provider type
            provider_instance: Specific provider instance name (optional)
            metadata: Optional metadata
            request_id: Optional external request ID (if not provided, will be generated)

        Returns:
            New Request instance with creation event
        """
        # Use provided request_id or generate one if not provided
        if request_id:
            # If request_id doesn't have prefix, add it based on request_type
            if not request_id.startswith((REQUEST_ID_PREFIX_ACQUIRE, REQUEST_ID_PREFIX_RETURN)):
                prefix = (
                    REQUEST_ID_PREFIX_ACQUIRE
                    if request_type == RequestType.ACQUIRE
                    else REQUEST_ID_PREFIX_RETURN
                )
                request_id_obj = RequestId(value=f"{prefix}{request_id}")
            else:
                # Validate that existing prefix matches request_type
                expected_prefix = (
                    REQUEST_ID_PREFIX_ACQUIRE
                    if request_type == RequestType.ACQUIRE
                    else REQUEST_ID_PREFIX_RETURN
                )
                if not request_id.startswith(expected_prefix):
                    raise RequestValidationError(
                        f"Request ID prefix mismatch: ID '{request_id}' has wrong prefix for "
                        f"request_type '{request_type.value}'. Expected prefix: '{expected_prefix}'"
                    )
                request_id_obj = RequestId(value=request_id)
        else:
            request_id_obj = RequestId.generate(request_type)

        # Create request
        request = cls(
            request_id=request_id_obj,
            request_type=request_type,
            template_id=template_id,
            requested_count=machine_count,
            desired_capacity=machine_count,  # Initially set to same as requested_count
            provider_type=provider_type,
            provider_name=provider_name,
            provider_api=provider_api,
            status=RequestStatus.PENDING,
            metadata=metadata or {},
            created_at=datetime.now(timezone.utc),
            version=0,
        )

        # Add domain event
        creation_event = RequestCreatedEvent(
            # DomainEvent required fields
            aggregate_id=str(request_id_obj.value),  # Use .value for string representation
            aggregate_type="Request",
            # RequestEvent required fields
            request_id=str(request_id_obj.value),  # Use .value for string representation
            request_type=request_type.value,
            provider_type=provider_type,
            # RequestCreatedEvent specific fields
            template_id=template_id,
            machine_count=machine_count,
            timeout=metadata.get("timeout") if metadata else None,
            tags=metadata.get("tags", {}) if metadata else {},
        )
        request.add_domain_event(creation_event)

        return request

    @classmethod
    def create_return_request(
        cls,
        machine_ids: list[str],
        provider_type: str,
        provider_name: str,
        provider_api: str,
        metadata: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> "Request":
        """Create a return/terminate request with machine IDs.

        ``provider_api`` is REQUIRED — return requests must carry the same
        per-API discriminator the original acquire used (EC2Fleet, ASG,
        SpotFleet, RunInstances). Without it the deprovisioning orchestrator
        cannot route the terminate call to the correct handler.

        Callers grouping a return across multiple APIs must split into one
        return request per API; see MachineGroupingService.group_by_provider.
        """
        if request_id:
            request_id_obj = RequestId(value=request_id)
        else:
            request_id_obj = RequestId.generate(RequestType.RETURN)

        request = cls(
            request_id=request_id_obj,
            request_type=RequestType.RETURN,
            template_id="return-request",
            requested_count=len(machine_ids),
            desired_capacity=len(machine_ids),
            provider_type=provider_type,
            provider_name=provider_name,
            provider_api=provider_api,
            machine_ids=machine_ids,
            status=RequestStatus.PENDING,
            metadata=metadata or {},
            created_at=datetime.now(timezone.utc),
            version=0,
        )

        # Add domain event
        creation_event = RequestCreatedEvent(
            aggregate_id=str(request_id_obj.value),
            aggregate_type="Request",
            request_id=str(request_id_obj.value),
            request_type=RequestType.RETURN.value,
            provider_type=provider_type,
            template_id="return-request",
            machine_count=len(machine_ids),
            timeout=metadata.get("timeout") if metadata else None,
            tags=metadata.get("tags", {}) if metadata else {},
        )
        request.add_domain_event(creation_event)

        return request

    @classmethod
    def from_provider_format(cls, data: dict[str, Any], provider_type: str) -> "Request":
        """Create request from provider-specific format."""
        core_data = {
            "request_id": data.get("request_id"),
            "request_type": RequestType(data.get("request_type", RequestType.ACQUIRE.value)),
            "provider_type": provider_type,
            "template_id": data.get("template_id"),
            "requested_count": data.get("requested_count", 1),
            "desired_capacity": data.get("desired_capacity", data.get("requested_count", 1)),
            "status": RequestStatus(data.get("status", RequestStatus.PENDING.value)),
            "status_message": data.get("status_message"),
            "successful_count": data.get("successful_count", 0),
            "failed_count": data.get("failed_count", 0),
            "created_at": datetime.fromisoformat(
                data.get("created_at") or datetime.now(timezone.utc).isoformat()
            ),
            "metadata": data.get("metadata", {}),
            "error_details": data.get("error_details", {}),
            "provider_data": data.get("provider_data", {}),
            "version": data.get("version", 0),
        }

        # Handle optional timestamps
        if data.get("started_at"):
            core_data["started_at"] = datetime.fromisoformat(data["started_at"])
        if data.get("completed_at"):
            core_data["completed_at"] = datetime.fromisoformat(data["completed_at"])

        return cls.model_validate(core_data)

    def update_with_provisioning_result(self, provisioning_result: dict[str, Any]) -> "Request":
        """
        Update request with provider provisioning results.

        Args:
            provisioning_result: Results from provider provisioning operation

        Returns:
            Updated Request instance
        """
        fields = self.model_dump()

        # Update successful count from provisioning result
        if "instance_ids" in provisioning_result:
            fields["successful_count"] = self.successful_count + len(
                provisioning_result["instance_ids"]
            )

        # Update provider data
        if "provider_data" in provisioning_result:
            current_provider_data = dict(self.provider_data)
            current_provider_data.update(provisioning_result["provider_data"])
            fields["provider_data"] = current_provider_data

        # Update status if provisioning was successful
        if provisioning_result.get("success", False):
            fields["status"] = RequestStatus.IN_PROGRESS
            if not self.started_at:
                fields["started_at"] = datetime.now(timezone.utc)

        fields["version"] = self.version + 1

        return Request.model_validate(fields)

    def update_status(
        self, status: RequestStatus, message: Optional[str] = None, force: bool = False
    ) -> "Request":
        """
        Update request status.

        Args:
            status: New status
            message: Optional status message
            force: If True, bypass state machine guard (admin operations only)

        Returns:
            Updated Request instance

        Raises:
            InvalidRequestStateError: If the transition is not valid and force is False
        """
        if not force and not self.status.can_transition_to(status):
            raise InvalidRequestStateError(self.status.value, status.value)

        fields = self.model_dump()
        fields["status"] = status
        fields["status_message"] = message
        fields["version"] = self.version + 1

        # Stamp ``started_at`` on first non-PENDING transition so the
        # request always has a "provisioning started" timestamp once it
        # leaves the queue. Covers every path that calls ``update_status``
        # — provider sync, status management service, lifecycle handler —
        # without each caller needing to remember.
        now = datetime.now(timezone.utc)
        if status != RequestStatus.PENDING and self.started_at is None:
            fields["started_at"] = now

        if status in [
            RequestStatus.COMPLETED,
            RequestStatus.FAILED,
            RequestStatus.CANCELLED,
            RequestStatus.PARTIAL,
            RequestStatus.TIMEOUT,
        ]:
            fields["completed_at"] = now

        return self._rebuild_with_status_event(fields)

    def set_fulfilment_diagnostic(self, diagnostic: FulfilmentDiagnostic) -> "Request":
        """Attach (merge-on-write) a fulfilment diagnostic.

        Idempotent-merge semantics: the first diagnostic is stored verbatim;
        subsequent diagnostics are merged with the stored one via
        ``FulfilmentDiagnostic.merge`` (most-severe category wins, provider
        errors deduplicated).  Returns a new Request; does not change status.
        """
        merged = (
            diagnostic
            if self.fulfilment_diagnostic is None
            else FulfilmentDiagnostic.merge(self.fulfilment_diagnostic, diagnostic)
        )
        fields = self.model_dump()
        fields["fulfilment_diagnostic"] = merged.model_dump()
        fields["version"] = self.version + 1
        return self._rebuild_preserving_events(fields)

    def _transition(
        self,
        new_status: RequestStatus,
        *,
        now: datetime,
        message: Optional[str] = None,
        diagnostic: Optional[FulfilmentDiagnostic] = None,
        deadline_at: Optional[datetime] = None,
        clear_diagnostic: bool = False,
        metadata_updates: Optional[dict[str, Any]] = None,
    ) -> "Request":
        """Apply a single validated status transition.

        This is the low-level mutation the ``FulfilmentStateMachine`` drives.
        It performs NO transition-table validation itself — the state machine
        owns that policy — but it centralises every field side-effect that a
        status change implies so no caller has to remember them:

        - ``status`` / ``status_message`` / ``last_transition_at`` / ``version``
        - ``started_at`` stamped on the first non-PENDING transition
        - ``completed_at`` stamped when entering a terminal state
        - ``partial_since`` stamped on first entry to PARTIAL_PENDING
        - ``deadline_at`` set once (when supplied and not already set)
        - ``fulfilment_diagnostic`` merged when a diagnostic is supplied, or
          cleared when ``clear_diagnostic`` is set (a clean success has nothing
          to explain, so a prior shortfall diagnostic must not carry forward)
        - emits ``RequestStatusChangedEvent`` (+ ``RequestCompletedEvent`` on
          COMPLETED)

        ``clear_diagnostic`` and a non-None ``diagnostic`` are mutually
        exclusive by intent: the state machine only requests a clear when
        transitioning to a clean success terminal with no diagnostic supplied.
        A supplied diagnostic always wins (it is explicit new detail).

        ``metadata_updates`` are merged into ``metadata`` in the same step, so a
        marker that belongs to the outcome is saved atomically with it.
        """
        fields = self.model_dump()
        fields["status"] = new_status
        if message is not None:
            fields["status_message"] = message
        fields["last_transition_at"] = now
        fields["version"] = self.version + 1

        if new_status != RequestStatus.PENDING and self.started_at is None:
            fields["started_at"] = now

        if new_status.is_terminal():
            fields["completed_at"] = now

        if new_status == RequestStatus.PARTIAL_PENDING and self.partial_since is None:
            fields["partial_since"] = now

        if deadline_at is not None and self.deadline_at is None:
            fields["deadline_at"] = deadline_at

        if metadata_updates:
            fields["metadata"] = {**self.metadata, **metadata_updates}

        if diagnostic is not None:
            existing = self.fulfilment_diagnostic
            merged = (
                diagnostic if existing is None else FulfilmentDiagnostic.merge(existing, diagnostic)
            )
            fields["fulfilment_diagnostic"] = merged.model_dump()
        elif clear_diagnostic:
            # Clean success: drop any stale shortfall diagnostic (e.g. a
            # CAPACITY "Partially fulfilled 2/3" carried on the row from an
            # earlier PARTIAL_PENDING poll) so a fully-completed request never
            # surfaces a self-contradicting shortfall explanation.
            fields["fulfilment_diagnostic"] = None

        updated_request = Request.model_validate(fields)

        updated_request.add_domain_event(self._status_event(new_status, message))

        if new_status == RequestStatus.COMPLETED:
            completion_event = RequestCompletedEvent(
                aggregate_id=str(self.request_id),
                aggregate_type="Request",
                request_id=str(self.request_id),
                request_type=self.request_type.value,
                provider_type=self.provider_type,
                completion_status=RequestStatus.COMPLETED.value,
                machine_ids=self.machine_ids,
            )
            updated_request.add_domain_event(completion_event)

        return updated_request
