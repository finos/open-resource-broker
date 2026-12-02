"""Runtime tests for the GCP provider infrastructure and strategy."""

from __future__ import annotations

import asyncio
import re
import threading
import uuid
from concurrent.futures import TimeoutError as FutureTimeoutError
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from google.api_core import exceptions as google_exceptions

from orb.application.dto.template import TemplateDTO
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestType
from orb.infrastructure.mocking.dry_run_context import is_dry_run_active
from orb.providers.base.strategy import ProviderOperation, ProviderOperationType
from orb.providers.base.strategy.provider_strategy import ProviderResult
from orb.providers.gcp.configuration.config import GCPProviderConfig
from orb.providers.gcp.domain.template.gcp_template_aggregate import GCPTemplate
from orb.providers.gcp.exceptions import (
    GCPEntityNotFoundError,
    GCPError,
    GCPNetworkError,
    GCPRateLimitError,
    GCPValidationError,
)
from orb.providers.gcp.infrastructure.gcp_handler_factory import GCPHandlerFactory
from orb.providers.gcp.infrastructure.handlers.mig_handler import GCPManagedInstanceGroupHandler
from orb.providers.gcp.infrastructure.handlers.single_vm_handler import GCPSingleVMHandler
from orb.providers.gcp.services.inventory_service import GCPInventoryService
from orb.providers.gcp.services.operation_context import GCPCreateOperationContext
from orb.providers.gcp.services.provisioning_service import GCPProvisioningService
from orb.providers.gcp.strategy.gcp_provider_strategy import GCPProviderStrategy
from orb.providers.gcp.types import (
    GCPCreateOutcome,
    GCPFailedOperation,
    GCPInstanceRecord,
    GCPMutationOutcome,
)

_FILTER_CLAUSE_RE = re.compile(r'\(instance eq "([^"]+)"\)')


def _apply_instance_filter(members: list[object], instance_filter: str | None) -> list[object]:
    """Simulate GCP's server-side ``instance eq <regex>`` filter evaluation.

    Real GCP applies the filter server-side before returning results; the
    production handlers build it from untrusted-ish instance names, so the
    mock must actually evaluate it (rather than ignore it, as it previously
    did) for a wrong-filter bug to be caught by these tests.
    """
    if not instance_filter:
        return members
    patterns = [re.compile(clause) for clause in _FILTER_CLAUSE_RE.findall(instance_filter)]
    return [
        member
        for member in members
        if any(pattern.search(str(member.instance_url)) for pattern in patterns)
    ]


class _ComputeClientStub:
    def __init__(self) -> None:
        self.created_instances: list[tuple[str, dict]] = []
        self.created_templates: list[tuple[str, dict]] = []
        self.created_migs: list[tuple[str, str, dict]] = []
        self.deleted_regional_migs: list[tuple[str, str]] = []
        self.deleted_regional_managed_instances: list[tuple[str, str, list[str]]] = []
        self.regional_managed_instances: dict[str, list[object]] = {}
        self.fail_create_instance_for: set[str] = set()
        self.fail_start_instance_for: set[str] = set()
        self.fail_stop_instance_for: set[str] = set()
        self.fail_delete_instance_for: set[str] = set()
        self.fail_get_instance_for: set[str] = set()
        self.fail_create_regional_mig = False
        self.fail_regional_mig_operation = False
        self.fail_delete_regional_mig = False
        self.fail_delete_instance_template = False
        self.timeout_regional_mig_operation = False
        self.template_operation_result_called = False
        self.mig_operation_result_called = False
        self.deleted_templates: list[str] = []
        self.instances: dict[str, GCPInstanceRecord] = {}

    class _OperationStub(SimpleNamespace):
        def __init__(
            self,
            owner: _ComputeClientStub,
            *,
            result_flag: str,
            result_failure: Exception | None = None,
            **kwargs,
        ) -> None:
            super().__init__(**kwargs)
            self._owner = owner
            self._result_flag = result_flag
            self._result_failure = result_failure

        def result(self, timeout: float | None = None) -> _ComputeClientStub._OperationStub:
            _ = timeout
            setattr(self._owner, self._result_flag, True)
            if self._result_failure is not None:
                raise self._result_failure
            return self

        def done(self) -> bool:
            return True

    def create_instance(self, *, zone: str, body: object) -> object:
        if body.name in self.fail_create_instance_for:
            raise google_exceptions.ResourceExhausted("quota exhausted")
        self.created_instances.append((zone, body))
        return SimpleNamespace(name=f"op-{body.name}", status="PENDING", target_link=None)

    def create_instance_template(self, *, template_name: str, body: object) -> object:
        self.created_templates.append((template_name, body))
        return self._OperationStub(
            self,
            result_flag="template_operation_result_called",
            name=f"template-op-{template_name}",
            status="PENDING",
            target_link=None,
        )

    def create_regional_mig(
        self,
        *,
        region: str,
        mig_name: str,
        body: object,
    ) -> object:
        if self.fail_create_regional_mig:
            raise RuntimeError("regional mig create failed")
        self.created_migs.append((region, mig_name, body))
        result_failure: Exception | None = None
        if self.fail_regional_mig_operation:
            result_failure = RuntimeError("regional mig operation failed")
        if self.timeout_regional_mig_operation:
            result_failure = FutureTimeoutError("regional mig operation timed out")
        return self._OperationStub(
            self,
            result_flag="mig_operation_result_called",
            result_failure=result_failure,
            name=f"mig-op-{mig_name}",
            status="PENDING",
            target_link=None,
        )

    def delete_instance_template(self, *, template_name: str) -> object:
        if self.fail_delete_instance_template:
            raise RuntimeError("instance template delete failed")
        self.deleted_templates.append(template_name)
        return self._OperationStub(
            self, result_flag="template_delete_completed", name=f"delete-template-{template_name}"
        )

    def get_image_from_family(self, *, image_project: str, family: str) -> object:
        return SimpleNamespace(
            self_link=f"projects/{image_project}/global/images/family/{family}",
            name=family,
        )

    def delete_regional_mig(self, *, region: str, mig_name: str) -> object:
        if self.fail_delete_regional_mig:
            raise RuntimeError("regional mig delete failed")
        self.deleted_regional_migs.append((region, mig_name))
        return self._OperationStub(
            self, result_flag="mig_delete_completed", name=f"delete-{mig_name}"
        )

    def delete_regional_managed_instances(
        self,
        *,
        region: str,
        mig_name: str,
        instance_urls: list[str],
    ) -> object:
        self.deleted_regional_managed_instances.append((region, mig_name, instance_urls))
        return SimpleNamespace(name=f"delete-instances-{mig_name}")

    def list_regional_managed_instances(
        self,
        *,
        region: str,
        mig_name: str,
        instance_filter: str | None = None,
    ) -> list[object]:
        _ = region
        return _apply_instance_filter(
            self.regional_managed_instances.get(mig_name, []), instance_filter
        )

    def start_instance(self, *, zone: str, instance_name: str) -> object:
        _ = zone
        if instance_name in self.fail_start_instance_for:
            raise google_exceptions.ServiceUnavailable("service unavailable")
        return SimpleNamespace(name=f"start-{instance_name}")

    def stop_instance(self, *, zone: str, instance_name: str) -> object:
        _ = zone
        if instance_name in self.fail_stop_instance_for:
            raise google_exceptions.ServiceUnavailable("service unavailable")
        return SimpleNamespace(name=f"stop-{instance_name}")

    def delete_instance(self, *, zone: str, instance_name: str) -> object:
        _ = zone
        if instance_name in self.fail_delete_instance_for:
            raise google_exceptions.NotFound("instance was not found")
        return SimpleNamespace(name=f"delete-{instance_name}")

    def get_instance(self, *, zone: str, instance_name: str) -> GCPInstanceRecord:
        _ = zone
        if instance_name in self.fail_get_instance_for:
            raise google_exceptions.NotFound("instance was not found")
        return self.instances[instance_name]


def _config(**overrides: object) -> GCPProviderConfig:
    payload: dict[str, object] = {
        "project_id": "orb-example-12345",
        "region": "us-central1",
        "zones": ["us-central1-a", "us-central1-b"],
    }
    payload.update(overrides)
    return GCPProviderConfig(**payload)


def _mig_request() -> Request:
    return Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )


def _regional_mig_template() -> GCPTemplate:
    return GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )


def test_handler_factory_rejects_invalid_handler_type_with_gcp_validation_error() -> None:
    factory = GCPHandlerFactory(
        compute_client=_ComputeClientStub(),
        config=_config(),
        logger=MagicMock(),
    )

    with pytest.raises(GCPValidationError, match="Invalid GCP handler type"):
        factory.create_handler("Bogus")


@pytest.mark.asyncio
async def test_single_vm_handler_acquire_hosts_submits_instance_creation() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-single",
        machine_count=1,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-single",
            "provider_type": "gcp",
            "provider_api": "SingleVM",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
            "instance_type": "e2-standard-4",
            "max_instances": 1,
            "public_ip_assignment": True,
            "user_data": "#!/bin/sh\necho ready",
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    result = await handler.acquire_hosts(request, template)

    assert len(result.resource_ids) == 1
    assert result.provider_data["zone"] == "us-central1-a"
    assert compute_client.created_instances[0][0] == "us-central1-a"
    instance = compute_client.created_instances[0][1]
    assert instance.network_interfaces[0].access_configs[0].name == "External NAT"
    assert instance.network_interfaces[0].access_configs[0].type_ == "ONE_TO_ONE_NAT"
    assert [(item.key, item.value) for item in instance.metadata.items] == [
        ("startup-script", "#!/bin/sh\necho ready")
    ]


def test_single_vm_handler_status_normalizes_compute_instance_record() -> None:
    compute_client = _ComputeClientStub()
    compute_client.instances["vm-a"] = GCPInstanceRecord(
        name="vm-a",
        status="RUNNING",
        self_link="projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
        instance_id="123456789",
        machine_type="e2-standard-4",
        creation_timestamp="2026-06-02T14:07:18.000Z",
        private_ip="10.128.0.10",
        public_ip="203.0.113.10",
        subnet_id="subnet-a",
        vpc_id="default",
        labels={"orb-template": "gcp-single"},
        provisioning_model="STANDARD",
    )
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.check_hosts_status(
        resource_ids=["vm-a"],
        instance_ids=[],
        context={"zone": "us-central1-a"},
    )

    assert result == [
        {
            "instance_id": "vm-a",
            "name": "vm-a",
            "status": "running",
            "private_ip": "10.128.0.10",
            "public_ip": "203.0.113.10",
            "launch_time": "2026-06-02T14:07:18.000Z",
            "instance_type": "e2-standard-4",
            "subnet_id": "subnet-a",
            "vpc_id": "default",
            "tags": {"orb-template": "gcp-single"},
            "price_type": "ondemand",
            "provider_data": {
                "cloud_host_id": "123456789",
                "resource_id": "projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
                "zone": "us-central1-a",
                "subnet_id": "subnet-a",
                "vpc_id": "default",
            },
        }
    ]


def test_single_vm_handler_status_omits_missing_instances() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_get_instance_for = {"vm-deleted"}
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.check_hosts_status(
        resource_ids=["vm-deleted"],
        instance_ids=[],
        context={"zone": "us-central1-a"},
    )

    assert result == []


@pytest.mark.asyncio
async def test_single_vm_handler_acquire_hosts_tracks_partial_failures() -> None:
    compute_client = _ComputeClientStub()
    logger = MagicMock()
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=logger,
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-single",
        machine_count=2,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-single",
            "provider_type": "gcp",
            "provider_api": "SingleVM",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
            "instance_type": "e2-standard-4",
            "max_instances": 1,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )
    failing_name = "gcp-gcp-single-deadbeef"
    compute_client.fail_create_instance_for = {failing_name}
    generated = [
        SimpleNamespace(hex="deadbeefcafebabe"),
        SimpleNamespace(hex="cafebabedeadbeef"),
    ]

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            uuid,
            "uuid4",
            lambda: generated.pop(0) if generated else SimpleNamespace(hex="feedfacecafebeef"),
        )
        result = await handler.acquire_hosts(request, template)

    assert result.provider_data["partial_failure"] is True
    assert result.provider_data["submitted_count"] == 1
    assert result.failed_operations[0].target_id == failing_name
    assert result.failed_operations[0].error_code == "GCPQuotaExceededError"
    assert len(result.resource_ids) == 1


@pytest.mark.asyncio
async def test_single_vm_handler_acquire_hosts_creates_instances_concurrently() -> None:
    """Regression test: creates must fan out, not run one at a time.

    Each create blocks on a 3-party barrier before returning; if the handler
    still created instances sequentially, only one thread would ever reach
    the barrier at a time and this test would time out.
    """
    compute_client = _ComputeClientStub()
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-single",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-single",
            "provider_type": "gcp",
            "provider_api": "SingleVM",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
            "instance_type": "e2-standard-4",
            "max_instances": 1,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )
    barrier = threading.Barrier(3, timeout=2)
    original_create_instance = compute_client.create_instance

    def blocking_create_instance(*, zone: str, body: object) -> object:
        barrier.wait()
        return original_create_instance(zone=zone, body=body)

    with patch.object(compute_client, "create_instance", side_effect=blocking_create_instance):
        result = await handler.acquire_hosts(request, template)

    assert len(result.resource_ids) == 3
    assert len(compute_client.created_instances) == 3


def test_single_vm_handler_start_instances_tracks_partial_failures() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_start_instance_for = {"vm-b"}
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.start_instances(
        instance_ids=["vm-a", "vm-b"],
        context={"zone": "us-central1-a"},
    )

    assert result.attempted_ids == ["vm-a", "vm-b"]
    assert result.successful_ids == ["vm-a"]
    assert [
        (f.target_id, f.error_code, f.error_message, f.operation) for f in result.failed_operations
    ] == [("vm-b", "GCPNetworkError", "503 service unavailable", "start_instance")]


def test_single_vm_handler_start_instances_runs_mutations_concurrently() -> None:
    """Regression test: per-instance mutations must fan out, not run serially.

    Each start blocks on a 3-party barrier before returning; if the handler
    still ran them one at a time, only one thread would ever reach the
    barrier at a time and this test would time out.
    """
    compute_client = _ComputeClientStub()
    handler = GCPSingleVMHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    barrier = threading.Barrier(3, timeout=2)
    original_start_instance = compute_client.start_instance

    def blocking_start_instance(*, zone: str, instance_name: str) -> object:
        barrier.wait()
        return original_start_instance(zone=zone, instance_name=instance_name)

    with patch.object(compute_client, "start_instance", side_effect=blocking_start_instance):
        result = handler.start_instances(
            instance_ids=["vm-a", "vm-b", "vm-c"],
            context={"zone": "us-central1-a"},
        )

    assert result.attempted_ids == ["vm-a", "vm-b", "vm-c"]
    assert result.successful_ids == ["vm-a", "vm-b", "vm-c"]


def test_mig_handler_start_instances_returns_failed_results_for_unsupported_targets() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.start_instances(
        instance_ids=["vm-a", "vm-b"],
        context={"region": "us-central1", "scope": "regional"},
    )

    assert result.attempted_ids == ["vm-a", "vm-b"]
    assert result.successful_ids == []
    assert result.warning is not None
    assert result.warning.startswith("MIG-managed instances follow group policy")


@pytest.mark.asyncio
async def test_mig_handler_acquire_hosts_submits_template_and_group() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "public_ip_assignment": True,
            "user_data": "#!/bin/sh\necho ready",
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    result = await handler.acquire_hosts(request, template)

    assert len(result.resource_ids) == 1
    assert result.provider_data["target_size"] == 3
    assert result.provider_data["operation_status"] == "completed"
    assert len(compute_client.created_templates) == 1
    assert compute_client.template_operation_result_called is True
    assert compute_client.mig_operation_result_called is True
    assert len(compute_client.created_migs) == 1
    instance_properties = compute_client.created_templates[0][1].properties
    assert instance_properties.network_interfaces[0].access_configs[0].name == "External NAT"
    assert [(item.key, item.value) for item in instance_properties.metadata.items] == [
        ("startup-script", "#!/bin/sh\necho ready")
    ]


@pytest.mark.asyncio
async def test_mig_handler_acquire_hosts_times_out_waiting_for_template_operation() -> None:
    compute_client = _ComputeClientStub()

    class _TimeoutOperationStub(compute_client._OperationStub):
        def result(self, timeout: float | None = None) -> object:
            self._owner.template_operation_result_called = True
            raise FutureTimeoutError(f"timed out after {timeout}")

    def _create_timeout_template(*, template_name: str, body: object) -> object:
        compute_client.created_templates.append((template_name, body))
        return _TimeoutOperationStub(
            compute_client,
            result_flag="template_operation_result_called",
            name=f"template-op-{template_name}",
            status="PENDING",
            target_link=None,
        )

    compute_client.create_instance_template = _create_timeout_template  # type: ignore[method-assign]
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(connect_timeout=7, read_timeout=11, max_retries=2),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    with pytest.raises(
        GCPNetworkError,
        match="Timed out waiting for GCP instance template creation to finish",
    ) as exc_info:
        await handler.acquire_hosts(request, template)

    assert exc_info.value.details == {
        "operation": "create_instance_template",
        "template_name": compute_client.created_templates[0][0],
        "operation_name": f"template-op-{compute_client.created_templates[0][0]}",
        "timeout_seconds": 36,
    }
    assert compute_client.template_operation_result_called is True
    assert compute_client.created_migs == []
    assert compute_client.deleted_templates == [compute_client.created_templates[0][0]]


@pytest.mark.asyncio
async def test_mig_handler_rolls_back_instance_template_when_mig_create_fails() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_create_regional_mig = True
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    with pytest.raises(RuntimeError, match="regional mig create failed"):
        await handler.acquire_hosts(request, template)

    assert compute_client.deleted_regional_migs == []
    assert compute_client.deleted_templates == [compute_client.created_templates[0][0]]


@pytest.mark.asyncio
async def test_mig_handler_rolls_back_instance_template_when_mig_operation_fails() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_regional_mig_operation = True
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    with pytest.raises(RuntimeError, match="regional mig operation failed"):
        await handler.acquire_hosts(request, template)

    assert compute_client.mig_operation_result_called is True
    assert compute_client.deleted_regional_migs == [compute_client.created_migs[0][:2]]
    assert compute_client.deleted_templates == [compute_client.created_templates[0][0]]


@pytest.mark.asyncio
async def test_mig_handler_rolls_back_template_when_mig_operation_times_out() -> None:
    compute_client = _ComputeClientStub()
    compute_client.timeout_regional_mig_operation = True
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(connect_timeout=7, read_timeout=11, max_retries=2),
        logger=MagicMock(),
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=3,
        provider_type="gcp",
    )
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 3,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )

    with pytest.raises(
        GCPNetworkError,
        match="Timed out waiting for GCP managed instance group creation to finish",
    ) as exc_info:
        await handler.acquire_hosts(request, template)

    assert compute_client.mig_operation_result_called is True
    assert compute_client.deleted_regional_migs == [compute_client.created_migs[0][:2]]
    assert compute_client.deleted_templates == [compute_client.created_templates[0][0]]
    assert exc_info.value.details["operation"] == "create_mig"
    assert exc_info.value.details["timeout_seconds"] == 36


@pytest.mark.asyncio
async def test_mig_create_cancellation_deletes_accepted_mig_before_template() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(compute_client, _config(), MagicMock())
    request = _mig_request()
    template = _regional_mig_template()
    mig_wait_started = asyncio.Event()
    delete_order: list[str] = []
    original_delete_mig = compute_client.delete_regional_mig
    original_delete_template = compute_client.delete_instance_template

    def delete_mig(*, region: str, mig_name: str) -> object:
        delete_order.append("mig")
        return original_delete_mig(region=region, mig_name=mig_name)

    def delete_template(*, template_name: str) -> object:
        delete_order.append("template")
        return original_delete_template(template_name=template_name)

    async def wait_for_operation(operation: object, *, timeout_seconds: float) -> None:
        _ = timeout_seconds
        if operation.name.startswith("mig-op-"):
            mig_wait_started.set()
            await asyncio.Event().wait()

    with (
        patch.object(handler, "_wait_for_operation", side_effect=wait_for_operation),
        patch.object(compute_client, "delete_regional_mig", side_effect=delete_mig),
        patch.object(compute_client, "delete_instance_template", side_effect=delete_template),
    ):
        create_task = asyncio.create_task(handler.acquire_hosts(request, template))
        await asyncio.wait_for(mig_wait_started.wait(), 1)
        create_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await create_task

    assert delete_order == ["mig", "template"]


@pytest.mark.asyncio
async def test_mig_rollback_keeps_template_when_mig_delete_fails() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_regional_mig_operation = True
    compute_client.fail_delete_regional_mig = True
    logger = MagicMock()
    handler = GCPManagedInstanceGroupHandler(compute_client, _config(), logger)
    request = _mig_request()
    template = _regional_mig_template()

    # The error surfaced to the request must be the rollback failure, with
    # enough detail (mig_name/instance_template_name/region) to find and
    # manually clean up the leaked MIG; the original create failure that
    # triggered the rollback is preserved as the exception's cause.
    with pytest.raises(GCPError, match="regional mig delete failed") as exc_info:
        await handler.acquire_hosts(request, template)

    error = exc_info.value
    assert error.details["mig_name"]
    assert error.details["instance_template_name"]
    assert error.details["region"] == "us-central1"
    assert isinstance(error.__cause__, RuntimeError)
    assert str(error.__cause__) == "regional mig operation failed"

    assert compute_client.deleted_templates == []
    logger.error.assert_called_once()


@pytest.mark.asyncio
async def test_mig_rollback_surfaces_template_delete_failure() -> None:
    compute_client = _ComputeClientStub()
    compute_client.fail_regional_mig_operation = True
    compute_client.fail_delete_instance_template = True
    logger = MagicMock()
    handler = GCPManagedInstanceGroupHandler(compute_client, _config(), logger)
    request = _mig_request()
    template = _regional_mig_template()

    # The MIG delete succeeds (so it is not leaked), but the instance
    # template delete fails; that failure must still be surfaced with its
    # own identifying details rather than only logged.
    with pytest.raises(GCPError, match="instance template delete failed") as exc_info:
        await handler.acquire_hosts(request, template)

    error = exc_info.value
    assert error.details["mig_name"]
    assert error.details["instance_template_name"]
    assert error.details["region"] == "us-central1"
    assert isinstance(error.__cause__, RuntimeError)
    assert str(error.__cause__) == "regional mig operation failed"

    assert compute_client.deleted_regional_migs != []


@pytest.mark.asyncio
async def test_mig_insert_that_finishes_after_cancellation_is_rolled_back() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(compute_client, _config(), MagicMock())
    request = _mig_request()
    template = _regional_mig_template()
    insert_started = asyncio.Event()
    release_insert = threading.Event()
    loop = asyncio.get_running_loop()
    original_insert = compute_client.create_regional_mig

    def delayed_insert(*, region: str, mig_name: str, body: object) -> object:
        loop.call_soon_threadsafe(insert_started.set)
        if not release_insert.wait(2):
            raise AssertionError("test did not release the MIG insert")
        return original_insert(region=region, mig_name=mig_name, body=body)

    with patch.object(compute_client, "create_regional_mig", side_effect=delayed_insert):
        create_task = asyncio.create_task(handler.acquire_hosts(request, template))
        await asyncio.wait_for(insert_started.wait(), 1)
        create_task.cancel()
        release_insert.set()
        with pytest.raises(asyncio.CancelledError):
            await create_task

    assert compute_client.deleted_regional_migs == [compute_client.created_migs[0][:2]]
    assert compute_client.deleted_templates == [compute_client.created_templates[0][0]]


@pytest.mark.asyncio
async def test_mig_operation_polling_stops_when_cancelled() -> None:
    poll_started = asyncio.Event()
    event_loop = asyncio.get_running_loop()

    class _PendingOperation:
        name = "pending-operation"
        poll_count = 0

        def done(self) -> bool:
            self.poll_count += 1
            event_loop.call_soon_threadsafe(poll_started.set)
            return False

        def result(self, timeout: float | None = None) -> object:
            raise AssertionError(f"result should not be called with timeout={timeout}")

    operation = _PendingOperation()
    wait_task = asyncio.create_task(
        GCPManagedInstanceGroupHandler._wait_for_operation(
            operation,
            timeout_seconds=270,
        )
    )
    await asyncio.wait_for(poll_started.wait(), timeout=1)

    wait_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await wait_task

    poll_count_after_cancellation = operation.poll_count
    await asyncio.sleep(0.01)
    assert operation.poll_count == poll_count_after_cancellation


@pytest.mark.asyncio
async def test_mig_operation_wait_times_out_while_the_operation_stays_pending() -> None:
    class _NeverDone:
        name = "never-done"

        def done(self) -> bool:
            return False

        def result(self, timeout: float | None = None) -> object:
            raise AssertionError("result should not be called")

    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(FutureTimeoutError):
        # The outer limit only stops a broken wait from hanging the suite; on
        # Python 3.11+ it raises the same error type, so elapsed time tells them apart.
        await asyncio.wait_for(
            GCPManagedInstanceGroupHandler._wait_for_operation(
                _NeverDone(),
                timeout_seconds=0.05,
            ),
            timeout=3,
        )
    assert loop.time() - started < 2


def test_provisioning_service_projects_failed_operations_into_fleet_errors() -> None:
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-single",
            "provider_type": "gcp",
            "provider_api": "SingleVM",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
            "instance_type": "e2-standard-4",
            "max_instances": 1,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-single",
        machine_count=1,
        provider_type="gcp",
    )
    context = GCPCreateOperationContext(
        template=template,
        request=request,
        handler=MagicMock(),
        count=1,
    )
    result = GCPProvisioningService.build_provider_result(
        context=context,
        outcome=GCPCreateOutcome(
            resource_ids=[],
            instances=[],
            provider_data={"submitted_count": 0},
            failed_operations=[
                GCPFailedOperation(
                    target_id="vm-a",
                    error_code="GCPQuotaExceededError",
                    error_message="Quota exceeded",
                    operation="create_instance",
                )
            ],
        ),
    )

    assert result.success is False
    assert result.error_code == "GCPQuotaExceededError"
    assert result.metadata["fleet_errors"] == [
        {
            "instance_id": "vm-a",
            "error_code": "GCPQuotaExceededError",
            "error_message": "Quota exceeded",
        }
    ]


def test_provisioning_service_single_vm_create_result_waits_for_status_sync() -> None:
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-single",
            "provider_type": "gcp",
            "provider_api": "SingleVM",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a"],
            "instance_type": "e2-standard-4",
            "max_instances": 1,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-single",
        machine_count=1,
        provider_type="gcp",
    )
    context = GCPCreateOperationContext(
        template=template,
        request=request,
        handler=MagicMock(),
        count=1,
    )

    result = GCPProvisioningService.build_provider_result(
        context=context,
        outcome=GCPCreateOutcome(
            resource_ids=["vm-a"],
            instances=[
                {
                    "instance_id": "vm-a",
                    "status": "PROVISIONING",
                    "provider_data": {"zone": "us-central1-a", "operation_name": "op-vm-a"},
                }
            ],
            provider_data={
                "zone": "us-central1-a",
                "requested_count": 1,
                "submitted_count": 1,
                "operation_status": "submitted",
            },
        ),
    )

    assert result.data["resource_ids"] == ["vm-a"]
    assert result.data["instance_ids"] == ["vm-a"]
    assert result.data["instances"] == []
    assert result.data["results"] == {"vm-a": True}
    assert result.metadata["operation_status"] == "submitted"
    assert result.metadata["requires_async_polling"] is True


def test_provisioning_service_mig_create_result_tracks_resource_not_machine_id() -> None:
    template = GCPTemplate.model_validate(
        {
            "template_id": "gcp-mig",
            "provider_type": "gcp",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "zones": ["us-central1-a", "us-central1-b"],
            "mig_scope": "regional",
            "instance_type": "e2-standard-4",
            "max_instances": 5,
            "source_image_family": "debian-12",
            "source_image_project": "debian-cloud",
        }
    )
    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=1,
        provider_type="gcp",
    )
    context = GCPCreateOperationContext(
        template=template,
        request=request,
        handler=MagicMock(),
        count=1,
    )

    result = GCPProvisioningService.build_provider_result(
        context=context,
        outcome=GCPCreateOutcome(
            resource_ids=["orb-gcp-mig-12345678"],
            instances=[],
            provider_data={
                "mig_name": "orb-gcp-mig-12345678",
                "scope": "regional",
                "region": "us-central1",
                "target_size": 1,
            },
        ),
    )

    assert result.data["resource_ids"] == ["orb-gcp-mig-12345678"]
    assert result.data["instance_ids"] == []
    assert result.data["instances"] == []
    assert result.data["results"] == {"orb-gcp-mig-12345678": True}
    assert result.metadata["provider_api"] == "MIG"
    assert result.metadata["requires_async_polling"] is True


def test_status_parameters_use_persisted_request_provider_context() -> None:
    from orb.providers.gcp.services.operation_parameters import GCPMutationParameters

    request = Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="gcp-mig",
        machine_count=1,
        provider_type="gcp",
    )
    request.provider_api = "MIG"
    request = request.set_provider_data({"scope": "zonal", "zone": "us-central1-a"})

    params = GCPMutationParameters.from_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "instance_ids": ["vm-a"],
            },
            request=request,
        )
    )

    assert params.provider_api_name == "MIG"
    assert params.request_metadata.scope == "zonal"
    assert params.request_metadata.zone == "us-central1-a"


def test_inventory_service_emits_fulfilment_for_running_instances() -> None:
    result = GCPInventoryService.build_status_result(
        operation_name="describe_resource_instances",
        requested_count=1,
        instances=[
            {
                "instance_id": "vm-a",
                "status": "running",
                "provider_data": {"resource_id": "mig-a"},
            }
        ],
    )

    fulfilment = result.metadata["provider_fulfilment"]
    assert fulfilment.state == "fulfilled"
    assert fulfilment.target_units == 1
    assert fulfilment.fulfilled_units == 1
    assert fulfilment.running_count == 1


def test_inventory_service_emits_in_progress_fulfilment_before_mig_members_are_visible() -> None:
    result = GCPInventoryService.build_status_result(
        operation_name="describe_resource_instances",
        requested_count=1,
        instances=[],
    )

    fulfilment = result.metadata["provider_fulfilment"]
    assert fulfilment.state == "in_progress"
    assert fulfilment.target_units == 1
    assert fulfilment.fulfilled_units == 0
    assert fulfilment.running_count == 0


def test_mig_handler_terminates_multiple_resource_ids() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.terminate_hosts(
        resource_ids=["mig-a", "mig-b"],
        instance_ids=[],
        context={"region": "us-central1", "scope": "regional"},
    )

    assert result.attempted_ids == ["mig-a", "mig-b"]
    assert result.successful_ids == []
    assert result.warning is not None
    assert "completion must be confirmed" in result.warning
    assert compute_client.deleted_regional_migs == [
        ("us-central1", "mig-a"),
        ("us-central1", "mig-b"),
    ]


def test_mig_handler_status_checks_multiple_resource_ids() -> None:
    compute_client = _ComputeClientStub()
    compute_client.regional_managed_instances = {
        "mig-a": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
                instance_status="RUNNING",
                current_action="NONE",
            )
        ],
        "mig-b": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-b/instances/vm-b",
                instance_status="STAGING",
                current_action="CREATING",
            )
        ],
    }
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.check_hosts_status(
        resource_ids=["mig-a", "mig-b"],
        instance_ids=[],
        context={"region": "us-central1", "scope": "regional"},
    )

    assert [item["instance_id"] for item in result] == ["vm-a", "vm-b"]
    assert [item["status"] for item in result] == ["running", "launching"]
    assert [item["provider_data"]["resource_id"] for item in result] == ["mig-a", "mig-b"]
    assert result[0]["provider_data"]["gcp_instance_status"] == "RUNNING"
    assert result[1]["provider_data"]["gcp_current_action"] == "CREATING"


def test_mig_handler_status_uses_current_action_when_instance_status_missing() -> None:
    compute_client = _ComputeClientStub()
    compute_client.regional_managed_instances = {
        "mig-a": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
                instance_status=None,
                current_action="CREATING",
            )
        ],
    }
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.check_hosts_status(
        resource_ids=["mig-a"],
        instance_ids=[],
        context={"region": "us-central1", "scope": "regional"},
    )

    assert result[0]["status"] == "pending"


def test_mig_handler_terminates_instances_across_multiple_resource_ids() -> None:
    compute_client = _ComputeClientStub()
    compute_client.regional_managed_instances = {
        "mig-a": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
                instance_status="RUNNING",
                current_action="NONE",
            )
        ],
        "mig-b": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-b/instances/vm-b",
                instance_status="RUNNING",
                current_action="NONE",
            )
        ],
    }
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.terminate_hosts(
        resource_ids=["mig-a", "mig-b"],
        instance_ids=["vm-a", "vm-b"],
        context={
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "scope": "regional",
            "instance_template_name": "orb-template-a",
        },
    )

    assert result.attempted_ids == ["vm-a", "vm-b"]
    assert result.successful_ids == []
    assert result.warning is not None
    assert "completion must be confirmed" in result.warning
    assert compute_client.deleted_regional_migs == [
        ("us-central1", "mig-a"),
        ("us-central1", "mig-b"),
    ]
    assert compute_client.deleted_regional_managed_instances == []
    assert compute_client.deleted_templates == ["orb-template-a"]


def test_mig_handler_terminates_subset_with_delete_managed_instances() -> None:
    compute_client = _ComputeClientStub()
    compute_client.regional_managed_instances = {
        "mig-a": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-a",
                instance_status="RUNNING",
                current_action="NONE",
            ),
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-b/instances/vm-b",
                instance_status="RUNNING",
                current_action="NONE",
            ),
        ],
    }
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.terminate_hosts(
        resource_ids=["mig-a"],
        instance_ids=["vm-a"],
        context={
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "scope": "regional",
            "instance_template_name": "orb-template-a",
        },
    )

    assert result.attempted_ids == ["vm-a"]
    assert result.successful_ids == []
    assert compute_client.deleted_regional_migs == []
    assert compute_client.deleted_regional_managed_instances == [
        (
            "us-central1",
            "mig-a",
            ["projects/orb-example-12345/zones/us-central1-a/instances/vm-a"],
        )
    ]
    assert compute_client.deleted_templates == []


def test_build_instance_filter_builds_exact_escaped_and_anchored_clauses() -> None:
    result = GCPManagedInstanceGroupHandler._build_instance_filter(["vm-a", "vm-b"])

    assert result == '(instance eq ".*/vm\\-a$") OR (instance eq ".*/vm\\-b$")'


def test_build_instance_filter_accepts_full_urls_and_uses_the_trailing_name() -> None:
    result = GCPManagedInstanceGroupHandler._build_instance_filter(
        ["projects/orb-example-12345/zones/us-central1-a/instances/vm-a"]
    )

    assert result == '(instance eq ".*/vm\\-a$")'


def test_build_instance_filter_rejects_a_name_outside_gcp_naming_rules() -> None:
    with pytest.raises(GCPValidationError, match="RFC1035"):
        GCPManagedInstanceGroupHandler._build_instance_filter(["Not_A_Valid_Name"])


def test_mig_handler_terminate_filter_excludes_similarly_named_sibling() -> None:
    """Regression test for the unanchored filter matching extra instances.

    Without the trailing ``$`` anchor, a filter built for "vm-1" also
    matches "vm-10" because GCP's filter evaluates the value as a regex
    search rather than an exact match. The targeted delete must only ever
    include the requested instance.
    """
    compute_client = _ComputeClientStub()
    compute_client.regional_managed_instances = {
        "mig-a": [
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-1",
                instance_status="RUNNING",
                current_action="NONE",
            ),
            SimpleNamespace(
                instance_url="projects/orb-example-12345/zones/us-central1-a/instances/vm-10",
                instance_status="RUNNING",
                current_action="NONE",
            ),
        ],
    }
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.terminate_hosts(
        resource_ids=["mig-a"],
        instance_ids=["vm-1"],
        context={
            "project_id": "orb-example-12345",
            "region": "us-central1",
            "scope": "regional",
            "instance_template_name": "orb-template-a",
        },
    )

    assert result.attempted_ids == ["vm-1"]
    assert compute_client.deleted_regional_managed_instances == [
        (
            "us-central1",
            "mig-a",
            ["projects/orb-example-12345/zones/us-central1-a/instances/vm-1"],
        )
    ]


def test_mig_handler_status_treats_missing_mig_as_empty() -> None:
    class _MissingMigComputeClient(_ComputeClientStub):
        def list_regional_managed_instances(
            self,
            *,
            region: str,
            mig_name: str,
            instance_filter: str | None = None,
        ) -> list[object]:
            _ = region, mig_name, instance_filter
            raise google_exceptions.NotFound("managed instance group was not found")

    handler = GCPManagedInstanceGroupHandler(
        compute_client=_MissingMigComputeClient(),
        config=_config(),
        logger=MagicMock(),
    )

    result = handler.check_hosts_status(
        resource_ids=["mig-a"],
        instance_ids=["vm-a"],
        context={"region": "us-central1", "scope": "regional"},
    )

    assert result == []


def test_mig_handler_check_hosts_status_requires_explicit_scope() -> None:
    """A zonal MIG queried without scope must raise, not report zero instances."""
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    with pytest.raises(GCPValidationError, match="explicit scope"):
        handler.check_hosts_status(
            resource_ids=["mig-a"],
            instance_ids=[],
            context={"region": "us-central1"},
        )


def test_mig_handler_check_hosts_status_rejects_unknown_scope_value() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    with pytest.raises(GCPValidationError, match="explicit scope"):
        handler.check_hosts_status(
            resource_ids=["mig-a"],
            instance_ids=[],
            context={"region": "us-central1", "scope": "global"},
        )


def test_mig_handler_terminate_hosts_requires_explicit_scope() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    with pytest.raises(GCPValidationError, match="explicit scope"):
        handler.terminate_hosts(
            resource_ids=["mig-a"],
            instance_ids=[],
            context={"region": "us-central1"},
        )


@pytest.mark.asyncio
async def test_strategy_create_instances_delegates_to_handler() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts = AsyncMock(
        return_value=GCPCreateOutcome(
            resource_ids=["mig-demo"],
            instances=[],
            provider_data={"scope": "regional"},
        )
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 2,
                "template_config": {
                    "template_id": "gcp-mig",
                    "provider_type": "gcp",
                    "provider_api": "MIG",
                    "project_id": "orb-example-12345",
                    "region": "us-central1",
                    "zones": ["us-central1-a", "us-central1-b"],
                    "mig_scope": "regional",
                    "instance_type": "e2-standard-4",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                },
            },
        )
    )

    assert result.success is True
    assert result.data["resource_ids"] == ["mig-demo"]
    assert {
        key: result.metadata[key] for key in ("scope", "provider_api", "requires_async_polling")
    } == {
        "scope": "regional",
        "provider_api": "MIG",
        "requires_async_polling": True,
    }


@pytest.mark.asyncio
async def test_strategy_create_instances_normalizes_legacy_template_aliases() -> None:
    strategy = GCPProviderStrategy(config=_config(), logger=MagicMock())
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts = AsyncMock(
        return_value=GCPCreateOutcome(
            resource_ids=["vm-a"],
            instances=[],
            provider_data={"zone": "us-central1-a"},
        )
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 1,
                "template_config": {
                    "template_id": "gcp-single",
                    "provider_api": "SingleVM",
                    "project_id": "orb-example-12345",
                    "region": "us-central1",
                    "zones": ["us-central1-a"],
                    "machine_type": "e2-standard-8",
                    "root_device_volume_size": 50,
                    "volume_type": "pd-ssd",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                },
            },
        )
    )

    assert result.success is True
    template = handler.acquire_hosts.call_args.args[1]
    assert template.machine_type == "e2-standard-8"
    assert template.boot_disk_size_gb == 50
    assert template.boot_disk_type.value == "pd-ssd"


@pytest.mark.asyncio
async def test_strategy_describe_resource_instances_emits_provider_fulfilment() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.return_value = [
        {
            "instance_id": "vm-a",
            "status": "running",
            "provider_data": {"resource_id": "mig-demo"},
        }
    ]
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.DESCRIBE_RESOURCE_INSTANCES,
            parameters={
                "resource_ids": ["mig-demo"],
                "provider_api": "MIG",
                "requested_count": 1,
                "request_metadata": {
                    "scope": "regional",
                    "region": "us-central1",
                    "provider_api": "MIG",
                },
            },
        )
    )

    assert result.success is True
    assert result.data["instances"][0]["instance_id"] == "vm-a"
    fulfilment = result.metadata["provider_fulfilment"]
    assert fulfilment.state == "fulfilled"
    assert fulfilment.target_units == 1
    assert fulfilment.running_count == 1
    handler.check_hosts_status.assert_called_once_with(
        resource_ids=["mig-demo"],
        instance_ids=[],
        context={
            "region": "us-central1",
            "scope": "regional",
            "provider_api": "MIG",
            "project_id": "orb-example-12345",
            "zone": "us-central1-a",
            "mig_name": "mig-demo",
        },
    )


@pytest.mark.asyncio
async def test_strategy_create_instances_dry_run_short_circuits_handler_calls() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts.side_effect = AssertionError("dry-run should not reach acquire_hosts")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 2,
                "template_config": {
                    "template_id": "gcp-mig",
                    "provider_type": "gcp",
                    "provider_api": "MIG",
                    "project_id": "orb-example-12345",
                    "region": "us-central1",
                    "zones": ["us-central1-a", "us-central1-b"],
                    "mig_scope": "regional",
                    "instance_type": "e2-standard-4",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                },
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.metadata["dry_run"] is True
    assert result.metadata["method"] == "dry_run"
    assert result.data["provider_api"] == "MIG"
    assert result.data["resource_ids"] == ["dry-run-gcp-mig"]
    assert result.metadata["dry_run"] is True
    assert result.metadata["requires_async_polling"] is False
    assert is_dry_run_active() is False


@pytest.mark.asyncio
async def test_strategy_create_single_vm_uses_provider_zone_when_template_dto_has_empty_zones() -> (
    None
):
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts.side_effect = AssertionError("dry-run should not reach acquire_hosts")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 1,
                "template_config": {
                    "template_id": "gcp-single",
                    "provider_type": "gcp",
                    "provider_api": "SingleVM",
                    "zones": [],
                    "instance_type": "e2-micro",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                    "provider_config": {
                        "provider_api": "SingleVM",
                        "zones": [],
                        "instance_template_name_prefix": "orb",
                    },
                },
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.data["provider_api"] == "SingleVM"
    assert result.metadata["zone"] == "us-central1-a"


@pytest.mark.asyncio
async def test_strategy_create_single_vm_from_standard_template_dto() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts.side_effect = AssertionError("dry-run should not reach acquire_hosts")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)
    template = TemplateDTO(
        template_id="gcp-standard",
        provider_type="gcp",
        provider_api="SingleVM",
        image_id="projects/debian-cloud/global/images/debian-12-v1",
        machine_types={"e2-micro": 1},
        network_zones=["us-central1-b"],
    )

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={"count": 1, "template_config": template.model_dump(exclude_none=True)},
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.metadata["zone"] == "us-central1-b"
    assert result.data["provider_api"] == "SingleVM"


@pytest.mark.asyncio
async def test_strategy_create_spot_template_accepts_neutral_price_type() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts.side_effect = AssertionError("dry-run should not reach acquire_hosts")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 2,
                "template_config": {
                    "template_id": "gcp-mig-spot",
                    "provider_type": "gcp",
                    "provider_api": "MIG",
                    "mig_scope": "regional",
                    "price_type": "spot",
                    "instance_type": "e2-standard-4",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                    "provider_config": {
                        "provider_api": "MIG",
                    },
                },
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.data["provider_api"] == "MIG"
    assert result.data["resource_ids"] == ["dry-run-gcp-mig-spot"]


@pytest.mark.asyncio
async def test_strategy_execute_operation_preserves_dry_run_context_inside_to_thread() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    observed: dict[str, bool] = {}

    def fake_execute(operation):
        _ = operation
        observed["dry_run_active"] = is_dry_run_active()
        return ProviderResult.success_result({})

    strategy._execute_operation_internal_sync = fake_execute

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.HEALTH_CHECK,
            parameters={},
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert observed["dry_run_active"] is True
    assert result.metadata["dry_run"] is True
    assert is_dry_run_active() is False


@pytest.mark.asyncio
async def test_strategy_create_singlevm_rejects_missing_zone() -> None:
    strategy = GCPProviderStrategy(
        config=_config(zones=[]), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 1,
                "template_config": {
                    "template_id": "gcp-single",
                    "provider_type": "gcp",
                    "provider_api": "SingleVM",
                    "project_id": "orb-example-12345",
                    "region": "us-central1",
                    "instance_type": "e2-standard-4",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                },
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPValidationError"
    assert "SingleVM templates require exactly one explicit zone" in result.error_message


@pytest.mark.asyncio
async def test_strategy_preserves_direct_gcp_errors() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.acquire_hosts = AsyncMock(
        side_effect=GCPRateLimitError("rate limit exceeded", details={"quota": "api"})
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.CREATE_INSTANCES,
            parameters={
                "count": 1,
                "template_config": {
                    "template_id": "gcp-single",
                    "provider_type": "gcp",
                    "provider_api": "SingleVM",
                    "project_id": "orb-example-12345",
                    "region": "us-central1",
                    "zones": ["us-central1-a"],
                    "instance_type": "e2-standard-4",
                    "source_image_family": "debian-12",
                    "source_image_project": "debian-cloud",
                },
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPRateLimitError"
    assert result.metadata["details"] == {"quota": "api"}


@pytest.mark.asyncio
async def test_strategy_translates_not_found_failures_to_gcp_entity_errors() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.side_effect = google_exceptions.NotFound("instance was not found")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "provider_api": "SingleVM",
                "resource_ids": ["vm-1"],
                "request_metadata": {"zone": "us-central1-a"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPEntityNotFoundError"
    assert result.metadata["details"]["operation"] == "get_instance_status"
    assert result.metadata["details"]["source_error_type"] == "NotFound"


@pytest.mark.asyncio
async def test_strategy_translates_resource_exhausted_to_gcp_quota_error() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.side_effect = google_exceptions.ResourceExhausted("quota exhausted")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "provider_api": "SingleVM",
                "resource_ids": ["vm-1"],
                "request_metadata": {"zone": "us-central1-a"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPQuotaExceededError"


@pytest.mark.asyncio
async def test_strategy_translates_service_unavailable_to_gcp_network_error() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.side_effect = google_exceptions.ServiceUnavailable(
        "service unavailable"
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "provider_api": "SingleVM",
                "resource_ids": ["vm-1"],
                "request_metadata": {"zone": "us-central1-a"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPNetworkError"


@pytest.mark.asyncio
async def test_strategy_terminate_instances_supports_multiple_mig_resource_ids() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True
    strategy._compute_client = _ComputeClientStub()
    strategy._handler_factory = GCPHandlerFactory(
        compute_client=strategy._compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "resource_ids": ["mig-a", "mig-b"],
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is True
    assert result.data["successful_count"] == 0
    assert result.data["successful_ids"] == []
    assert result.data["results"] == {"mig-a": False, "mig-b": False}
    assert "completion must be confirmed" in result.data["warning"]
    assert "completion must be confirmed" in result.metadata["provider_data"]["warning"]


@pytest.mark.asyncio
async def test_strategy_terminate_single_vm_derives_zone_from_instance_resource_id() -> None:
    strategy = GCPProviderStrategy(
        config=_config(zones=["us-east1-b"]),
        logger=MagicMock(),
        provider_name="gcp-default",
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.terminate_hosts.return_value = GCPMutationOutcome(
        attempted_ids=["gcp-gcp-single-12345678"],
        successful_ids=["gcp-gcp-single-12345678"],
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "SingleVM",
                "instance_ids": ["gcp-gcp-single-12345678"],
                "resource_id": (
                    "projects/orb-example-12345/zones/us-central1-a/"
                    "instances/gcp-gcp-single-12345678"
                ),
            },
        )
    )

    assert result.success is True
    call = handler.terminate_hosts.call_args.kwargs
    assert call["context"]["zone"] == "us-central1-a"


@pytest.mark.asyncio
async def test_strategy_terminate_mig_uses_resource_mapping() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.terminate_hosts.return_value = GCPMutationOutcome(
        attempted_ids=["vm-a"],
        operations=[{"operation_name": "delete-instances-mig-a", "mig_name": "mig-a"}],
        warning="Delete operation submitted to GCP; completion must be confirmed by later polling.",
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "instance_ids": ["vm-a"],
                "resource_mapping": {"vm-a": ("mig-a", 1)},
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is True
    call = handler.terminate_hosts.call_args.kwargs
    assert call["resource_ids"] == ["mig-a"]
    assert call["instance_ids"] == ["vm-a"]
    assert call["context"]["mig_name"] == "mig-a"


@pytest.mark.asyncio
async def test_strategy_status_mig_uses_scalar_resource_id() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.return_value = [
        {
            "instance_id": "vm-a",
            "status": "running",
            "provider_data": {"resource_id": "mig-a"},
        }
    ]
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "provider_api": "MIG",
                "instance_ids": ["vm-a"],
                "resource_id": "mig-a",
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is True
    call = handler.check_hosts_status.call_args.kwargs
    assert call["resource_ids"] == ["mig-a"]
    assert call["instance_ids"] == ["vm-a"]
    assert call["context"]["mig_name"] == "mig-a"


@pytest.mark.asyncio
async def test_strategy_terminate_mig_requires_resource_mapping_for_instance_ids() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "instance_ids": ["vm-a"],
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPValidationError"
    assert "resource_id, resource_ids, or resource_mapping" in result.error_message


@pytest.mark.asyncio
async def test_strategy_terminate_mig_rejects_incomplete_resource_mapping() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "instance_ids": ["vm-a", "vm-b"],
                "resource_mapping": {"vm-a": ("mig-a", 1)},
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPValidationError"
    assert "resource_mapping is missing instance 'vm-b'" in result.error_message


@pytest.mark.asyncio
async def test_strategy_terminate_mig_rejects_empty_resource_mapping_resource_id() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "instance_ids": ["vm-a"],
                "resource_mapping": {"vm-a": ("", 1)},
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
        )
    )

    assert result.success is False
    assert result.error_code == "GCPValidationError"
    assert "Invalid GCP mutation operation parameters" in result.error_message


@pytest.mark.asyncio
async def test_strategy_terminate_instances_dry_run_short_circuits_handler_calls() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.terminate_hosts.side_effect = AssertionError("dry-run should not reach terminate_hosts")
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.TERMINATE_INSTANCES,
            parameters={
                "provider_api": "MIG",
                "resource_ids": ["mig-a", "mig-b"],
                "request_metadata": {"region": "us-central1", "scope": "regional"},
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.metadata["dry_run"] is True
    assert result.metadata["method"] == "dry_run"
    assert result.data["successful_ids"] == ["mig-a", "mig-b"]
    assert result.data["results"] == {"mig-a": True, "mig-b": True}


@pytest.mark.asyncio
async def test_strategy_start_instances_surfaces_partial_results() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True
    strategy._compute_client = _ComputeClientStub()
    strategy._handler_factory = GCPHandlerFactory(
        compute_client=strategy._compute_client,
        config=_config(),
        logger=MagicMock(),
    )
    strategy._compute_client.fail_start_instance_for = {"vm-b"}

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.START_INSTANCES,
            parameters={
                "provider_api": "SingleVM",
                "instance_ids": ["vm-a", "vm-b"],
                "request_metadata": {"zone": "us-central1-a"},
            },
        )
    )

    assert result.success is True
    assert result.data["results"] == {"vm-a": True, "vm-b": False}
    assert result.metadata["partial_failure"] is True


@pytest.mark.asyncio
async def test_strategy_start_instances_uses_each_machine_zone() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True
    compute_client = _ComputeClientStub()
    compute_client.start_instance = MagicMock(wraps=compute_client.start_instance)
    strategy._compute_client = compute_client
    strategy._handler_factory = GCPHandlerFactory(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.START_INSTANCES,
            parameters={
                "instance_ids": ["vm-a", "vm-b"],
                "machine_coordinates": {
                    "vm-a": {
                        "provider_api": "SingleVM",
                        "provider_data": {"zone": "us-central1-a"},
                    },
                    "vm-b": {
                        "provider_api": "SingleVM",
                        "provider_data": {"zone": "us-central1-b"},
                    },
                },
            },
        )
    )

    assert result.data["results"] == {"vm-a": True, "vm-b": True}
    assert compute_client.start_instance.call_args_list == [
        call(zone="us-central1-a", instance_name="vm-a"),
        call(zone="us-central1-b", instance_name="vm-b"),
    ]


@pytest.mark.asyncio
async def test_strategy_get_instance_status_dry_run_short_circuits_handler_calls() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    handler = MagicMock()
    handler.check_hosts_status.side_effect = AssertionError(
        "dry-run should not reach check_hosts_status"
    )
    strategy._handler_factory = SimpleNamespace(create_handler=lambda _api: handler)

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.GET_INSTANCE_STATUS,
            parameters={
                "provider_api": "SingleVM",
                "instance_ids": ["vm-a", "vm-b"],
                "request_metadata": {"zone": "us-central1-a"},
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.metadata["dry_run"] is True
    assert result.metadata["method"] == "dry_run"
    assert result.data["instances"] == [
        {"instance_id": "vm-a", "status": "DRY_RUN", "provider_data": {"dry_run": True}},
        {"instance_id": "vm-b", "status": "DRY_RUN", "provider_data": {"dry_run": True}},
    ]


@pytest.mark.asyncio
async def test_strategy_resolve_image_uses_compute_client() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True
    strategy._compute_client = _ComputeClientStub()

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.RESOLVE_IMAGE,
            parameters={
                "source_image_family": "debian-12",
                "source_image_project": "debian-cloud",
            },
        )
    )

    assert result.success is True
    assert result.data["resolved_images"]["image_id"].endswith("/debian-12")


@pytest.mark.asyncio
async def test_strategy_resolve_image_dry_run_short_circuits_compute_client() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    compute_client = MagicMock()
    compute_client.get_image_from_family.side_effect = AssertionError(
        "dry-run should not reach get_image_from_family"
    )
    strategy._compute_client = compute_client

    result = await strategy.execute_operation(
        ProviderOperation(
            operation_type=ProviderOperationType.RESOLVE_IMAGE,
            parameters={
                "source_image_family": "debian-12",
                "source_image_project": "debian-cloud",
            },
            context={"dry_run": True},
        )
    )

    assert result.success is True
    assert result.metadata["dry_run"] is True
    assert result.metadata["method"] == "dry_run"
    assert result.data["resolved_images"]["dry_run"] is True
    assert result.data["resolved_images"]["image_id"].endswith("/debian-12")


def test_health_check_reports_healthy_in_dry_run_mode() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
        mp.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
        mp.delenv("GCP_PROJECT", raising=False)

        from orb.providers.gcp.infrastructure.dry_run_adapter import gcp_dry_run_context

        with gcp_dry_run_context():
            status = strategy.check_health()

    assert status.is_healthy is True
    assert "DRY-RUN" in status.status_message


def test_strategy_reuses_operation_context_service_until_handler_factory_changes() -> None:
    strategy = GCPProviderStrategy(
        config=_config(), logger=MagicMock(), provider_name="gcp-default"
    )
    assert strategy.initialize() is True

    first_service = strategy._get_operation_context_service()
    second_service = strategy._get_operation_context_service()

    assert second_service is first_service

    replacement_factory = GCPHandlerFactory(
        compute_client=_ComputeClientStub(),
        config=_config(),
        logger=MagicMock(),
    )
    strategy._handler_factory = replacement_factory

    refreshed_service = strategy._get_operation_context_service()

    assert refreshed_service is not first_service
    assert refreshed_service.handler_factory is replacement_factory


def test_mig_handler_missing_membership_raises_gcp_entity_not_found() -> None:
    compute_client = _ComputeClientStub()
    handler = GCPManagedInstanceGroupHandler(
        compute_client=compute_client,
        config=_config(),
        logger=MagicMock(),
    )

    with pytest.raises(GCPEntityNotFoundError, match="Could not resolve MIG membership"):
        handler.terminate_hosts(
            resource_ids=["mig-a"],
            instance_ids=["vm-missing"],
            context={
                "project_id": "orb-example-12345",
                "region": "us-central1",
                "scope": "regional",
            },
        )


def test_strategy_cleanup_closes_compute_client() -> None:
    strategy = GCPProviderStrategy(config=_config(), logger=MagicMock())
    assert strategy.initialize() is True

    fake_compute_client = MagicMock()
    strategy._compute_client = fake_compute_client

    strategy.cleanup()

    fake_compute_client.close.assert_called_once()
    assert strategy._compute_client is None
