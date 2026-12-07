"""Template wrappers that give the AWS handler operations typed outcomes.

Handlers implement the ``_..._internal`` methods and keep returning (or raising) what
they always did; the public methods wrap that in an ``OperationOutcome`` built only
through ``handler_outcomes``. Failures still travel as raised exceptions.

Do not add ``from __future__ import annotations``: handler signature tests read the
real annotation objects.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from orb.domain.base.operation_outcome import OperationOutcome
from orb.domain.base.operation_outcome_rules import release_outcome
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.domain.request.aggregate import Request
from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import (
    acquire_outcome,
    cancel_outcome_from_dict,
    status_outcome_for,
)


class OutcomeTemplateMixin(ABC):
    """Public handler operations returning ``OperationOutcome``."""

    @abstractmethod
    def _validate_prerequisites(self, template: AWSTemplate) -> None:
        """Validate AWS template prerequisites."""

    def acquire_hosts(self, request: Request, aws_template: AWSTemplate) -> OperationOutcome:
        """
        Acquire hosts using the specified AWS template.

        Validates common prerequisites then delegates to _acquire_hosts_internal.

        Args:
            request: The request to fulfill
            aws_template: The AWS template to use

        Returns:
            OperationOutcome: Completed or Accepted for a result, Failed for a result
            dict reporting ``success`` False. The handler's dict (resource IDs and
            instance data) is at ``handler_result_of(outcome)``.

        Raises:
            AWSValidationError: If the template is invalid
            QuotaExceededError: If AWS quotas would be exceeded
            InfrastructureError: For other AWS API errors
        """
        self._validate_prerequisites(aws_template)
        return acquire_outcome(
            str(request.request_id), self._acquire_hosts_internal(request, aws_template)
        )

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

    def check_hosts_status(self, request: Request) -> OperationOutcome:
        """Check the status of hosts for a request.

        The outcome is a coarse view of the provider's verdict: ``partial`` and
        ``in_progress`` are both Accepted, so read the fulfilment state and ``final``
        flag from the ``CheckHostsStatusResult`` at ``handler_result_of(outcome)``
        and never poll on Accepted alone.

        Every concrete handler MUST emit a ``ProviderFulfilment`` — no
        fallback to count-based logic is permitted.  The application layer
        raises ``ProviderContractError`` if fulfilment is absent.

        Args:
            request: The request to check

        Raises:
            AWSEntityNotFoundError: If the AWS resource is not found
            InfrastructureError: For other AWS API errors
        """
        return status_outcome_for(request, self._check_hosts_status_internal(request))

    @abstractmethod
    def _check_hosts_status_internal(self, request: Request) -> CheckHostsStatusResult:
        """Handler-specific status check returning instances and the fulfilment verdict."""

    def release_hosts(
        self,
        machine_ids: list[str],
        resource_mapping: Optional[dict[str, tuple[Optional[str], int]]] = None,
        request_id: str = "",
    ) -> OperationOutcome:
        """
        Release hosts by instance ID.

        A release that fails raises, so a returned outcome means every id is
        terminating (Accepted), or there was nothing to release (Completed).

        Args:
            machine_ids: List of instance IDs to terminate
            resource_mapping: Optional mapping of instance_id to (resource_id, desired_capacity)
                              for intelligent resource management (e.g. ASG/fleet capacity reduction)
            request_id: Original provisioning request ID, used for launch template cleanup

        Raises:
            AWSEntityNotFoundError: If the AWS resource is not found
            InfrastructureError: For other AWS API errors
        """
        self._release_hosts_internal(machine_ids, resource_mapping, request_id)
        return release_outcome(machine_ids, request_id)

    @abstractmethod
    def _release_hosts_internal(
        self,
        machine_ids: list[str],
        resource_mapping: Optional[dict[str, tuple[Optional[str], int]]] = None,
        request_id: str = "",
    ) -> None:
        """Handler-specific release; returns nothing and raises on failure."""

    def cancel_resource(self, resource_id: str, request_id: str) -> OperationOutcome:
        """
        Cancel the AWS resource associated with a request.

        Called when a request needs to be cancelled before instances are
        assigned. Each handler implements the appropriate teardown for its
        resource type (delete fleet, cancel spot fleet, delete ASG, etc.).

        Args:
            resource_id: The AWS resource ID (fleet ID, ASG name, etc.)
            request_id: The ORB request ID, used for launch template cleanup

        Returns:
            Accepted when the handler reports ``status`` ``"success"``, Failed for
            anything else. The handler's dict (``status``, ``message``, optional
            ``already_gone``) is at ``handler_result_of(outcome)``.
        """
        return cancel_outcome_from_dict(
            resource_id, request_id, self._cancel_resource_internal(resource_id, request_id)
        )

    @abstractmethod
    def _cancel_resource_internal(self, resource_id: str, request_id: str) -> dict[str, Any]:
        """Handler-specific teardown; returns a dict with ``status`` and ``message``."""

    def cancel_resource_with_members(
        self, resource_id: str, request_id: str, instance_ids: list[str]
    ) -> OperationOutcome:
        """Cancel a resource, given the instances created for it.

        Fleet and group handlers abort the resource itself and ignore the ids;
        handlers that launch instances directly override the internal form to
        terminate them.
        """
        return cancel_outcome_from_dict(
            resource_id,
            request_id,
            self._cancel_resource_with_members_internal(resource_id, request_id, instance_ids),
        )

    def _cancel_resource_with_members_internal(
        self, resource_id: str, request_id: str, instance_ids: list[str]
    ) -> dict[str, Any]:
        return self._cancel_resource_internal(resource_id, request_id)
