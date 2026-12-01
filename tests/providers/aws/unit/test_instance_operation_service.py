"""Unit tests for AWSInstanceOperationService — terminate, status, start, stop."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from orb.providers.aws.services.instance_operation_service import AWSInstanceOperationService
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError
from orb.providers.base.strategy.provider_strategy import ProviderOperation, ProviderOperationType

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_service(provisioning_adapter=True) -> AWSInstanceOperationService:
    aws_client = MagicMock()
    logger = MagicMock()
    prov_adapter = MagicMock() if provisioning_adapter else None
    machine_adapter = MagicMock()
    return AWSInstanceOperationService(
        aws_client=aws_client,
        logger=logger,
        provisioning_adapter=prov_adapter,
        machine_adapter=machine_adapter,
        provider_name="test-provider",
        provider_type="aws",
    )


def _op(op_type: ProviderOperationType, params: dict) -> ProviderOperation:
    return ProviderOperation(operation_type=op_type, parameters=params)


# ---------------------------------------------------------------------------
# terminate_instances
# ---------------------------------------------------------------------------


class TestTerminateInstances:
    def test_returns_error_when_no_instance_ids(self):
        svc = _make_service()
        op = _op(ProviderOperationType.TERMINATE_INSTANCES, {"instance_ids": []})
        result = svc.terminate_instances(op)
        assert not result.success
        assert "required" in result.error_message.lower()

    def test_success_via_provisioning_adapter(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.return_value = None
        op = _op(
            ProviderOperationType.TERMINATE_INSTANCES,
            {"instance_ids": ["i-001", "i-002"], "provider_api": "RunInstances"},
        )
        result = svc.terminate_instances(op)
        assert result.success
        assert result.data["terminated_count"] == 2

    def test_fleet_resource_failure_not_falling_back(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.side_effect = RuntimeError("fleet err")
        op = _op(
            ProviderOperationType.TERMINATE_INSTANCES,
            {
                "instance_ids": ["i-001"],
                "provider_api": "EC2Fleet",
            },
        )
        result = svc.terminate_instances(op)
        assert not result.success
        assert "EC2Fleet" in result.error_message or "FLEET" in (result.error_code or "")

    def test_run_instances_failure_falls_back_to_direct_termination(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.side_effect = RuntimeError("prov err")
        svc._aws_client.ec2_client.terminate_instances.return_value = {
            "TerminatingInstances": [{"InstanceId": "i-001"}]
        }
        op = _op(
            ProviderOperationType.TERMINATE_INSTANCES,
            {"instance_ids": ["i-001"], "provider_api": "RunInstances"},
        )
        result = svc.terminate_instances(op)
        assert result.success
        assert result.data["terminated_count"] == 1

    @staticmethod
    def _direct(svc, ids, echoed, not_found=None):
        svc._aws_client.ec2_client.terminate_instances.return_value = {
            "TerminatingInstances": [{"InstanceId": i} for i in echoed]
        }
        return svc.terminate_instances(
            _op(ProviderOperationType.TERMINATE_INSTANCES, {"instance_ids": ids})
        )

    def test_short_echo_is_reported_as_partial_failure(self):
        svc = _make_service(provisioning_adapter=False)
        result = self._direct(svc, ["i-1", "i-2", "i-3"], ["i-1", "i-2"])
        assert not result.success
        assert result.metadata["provider_data"] == {
            "successful_instance_ids": ["i-1", "i-2"],
            "failed_instance_ids": ["i-3"],
        }

    def test_duplicate_requested_ids_fully_echoed_is_success(self):
        svc = _make_service(provisioning_adapter=False)
        result = self._direct(svc, ["i-1", "i-1"], ["i-1"])
        assert result.success
        assert result.data == {"success": True, "terminated_count": 1}

    def test_not_found_ids_count_as_terminated(self):
        svc = _make_service(provisioning_adapter=False)
        with patch(
            "orb.providers.aws.services.instance_operation_service.terminate_skipping_missing",
            return_value={
                "TerminatingInstances": [{"InstanceId": "i-1"}],
                "already_terminated": ["i-2"],
            },
        ):
            result = svc.terminate_instances(
                _op(ProviderOperationType.TERMINATE_INSTANCES, {"instance_ids": ["i-1", "i-2"]})
            )
        assert result.success
        assert result.data["terminated_count"] == 2

    def test_full_echo_keeps_success_result(self):
        svc = _make_service(provisioning_adapter=False)
        result = self._direct(svc, ["i-1", "i-2"], ["i-1", "i-2", "i-other"])
        assert result.success
        assert result.data == {"success": True, "terminated_count": 2}
        assert result.metadata == {"method": "direct_client"}

    def test_adapter_partial_maps_to_partial_result_without_direct_fallback(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.side_effect = PartialTerminateError(
            ["i-1"], ["i-2"]
        )
        result = svc.terminate_instances(
            _op(
                ProviderOperationType.TERMINATE_INSTANCES,
                {"instance_ids": ["i-1", "i-2"], "provider_api": "RunInstances"},
            )
        )
        assert not result.success
        assert result.error_code == "TERMINATE_INSTANCES_PARTIAL"
        assert result.metadata["method"] == "provisioning_adapter"
        assert result.metadata["provider_data"] == {
            "successful_instance_ids": ["i-1"],
            "failed_instance_ids": ["i-2"],
        }
        svc._aws_client.ec2_client.terminate_instances.assert_not_called()

    def test_adapter_partial_with_nothing_accepted_lists_the_full_request(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.side_effect = PartialTerminateError(
            [], ["i-1", "i-2"]
        )
        result = svc.terminate_instances(
            _op(
                ProviderOperationType.TERMINATE_INSTANCES,
                {"instance_ids": ["i-1", "i-2"], "provider_api": "EC2Fleet"},
            )
        )
        assert result.error_code == "TERMINATE_INSTANCES_PARTIAL"
        assert result.metadata["provider_data"] == {
            "successful_instance_ids": [],
            "failed_instance_ids": ["i-1", "i-2"],
        }

    def test_adapter_success_counts_duplicate_ids_once(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.return_value = None
        result = svc.terminate_instances(
            _op(ProviderOperationType.TERMINATE_INSTANCES, {"instance_ids": ["i-1", "i-1"]})
        )
        assert result.data["terminated_count"] == 1

    def test_returns_error_on_unexpected_exception(self):
        svc = _make_service()
        svc._provisioning_adapter.release_resources.side_effect = Exception("boom")
        # Set a fleet-based provider so it fails quickly
        svc._aws_client.ec2_client.terminate_instances.side_effect = Exception("also boom")
        op = _op(
            ProviderOperationType.TERMINATE_INSTANCES,
            {"instance_ids": ["i-001"], "provider_api": "EC2Fleet"},
        )
        result = svc.terminate_instances(op)
        assert not result.success


# ---------------------------------------------------------------------------
# get_instance_status
# ---------------------------------------------------------------------------


class TestGetInstanceStatus:
    def test_returns_error_when_no_instance_ids(self):
        svc = _make_service()
        op = _op(ProviderOperationType.GET_INSTANCE_STATUS, {"instance_ids": []})
        result = svc.get_instance_status(op)
        assert not result.success
        assert result.error_code == "MISSING_INSTANCE_IDS"

    def test_returns_instances_list_on_success(self):
        svc = _make_service()
        svc._aws_client.ec2_client.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "instance_id": "i-001",
                            "status": "running",
                        }
                    ]
                }
            ]
        }
        # machine_adapter.create_machine_from_aws_instance is a mock
        svc._machine_adapter.create_machine_from_aws_instance.return_value = {
            "instance_id": "i-001"
        }
        op = _op(
            ProviderOperationType.GET_INSTANCE_STATUS,
            {"instance_ids": ["i-001"], "provider_api": "RunInstances"},
        )
        result = svc.get_instance_status(op)
        assert result.success
        assert result.data["queried_count"] == 1
        assert len(result.data["instances"]) == 1

    def test_returns_error_on_aws_exception(self):
        svc = _make_service()
        svc._aws_client.ec2_client.describe_instances.side_effect = RuntimeError("aws err")
        op = _op(ProviderOperationType.GET_INSTANCE_STATUS, {"instance_ids": ["i-001"]})
        with patch("orb.infrastructure.resilience.retry_decorator.time.sleep"):
            result = svc.get_instance_status(op)
        assert not result.success
        assert result.error_code == "GET_INSTANCE_STATUS_ERROR"


# ---------------------------------------------------------------------------
# start_instances
# ---------------------------------------------------------------------------


class TestStartInstances:
    def test_returns_error_when_no_instance_ids(self):
        svc = _make_service()
        op = _op(ProviderOperationType.START_INSTANCES, {"instance_ids": []})
        result = svc.start_instances(op)
        assert not result.success
        assert result.error_code == "MISSING_INSTANCE_IDS"

    def test_returns_success_with_results_mapping(self):
        svc = _make_service()
        svc._aws_client.ec2_client.start_instances.return_value = {
            "StartingInstances": [{"InstanceId": "i-001", "CurrentState": {"Name": "pending"}}]
        }
        op = _op(ProviderOperationType.START_INSTANCES, {"instance_ids": ["i-001"]})
        result = svc.start_instances(op)
        assert result.success
        assert result.data["results"]["i-001"] is True

    def test_running_state_is_also_success(self):
        svc = _make_service()
        svc._aws_client.ec2_client.start_instances.return_value = {
            "StartingInstances": [{"InstanceId": "i-002", "CurrentState": {"Name": "running"}}]
        }
        op = _op(ProviderOperationType.START_INSTANCES, {"instance_ids": ["i-002"]})
        result = svc.start_instances(op)
        assert result.data["results"]["i-002"] is True

    def test_returns_false_for_unexpected_state(self):
        svc = _make_service()
        svc._aws_client.ec2_client.start_instances.return_value = {
            "StartingInstances": [{"InstanceId": "i-003", "CurrentState": {"Name": "terminated"}}]
        }
        op = _op(ProviderOperationType.START_INSTANCES, {"instance_ids": ["i-003"]})
        result = svc.start_instances(op)
        assert result.data["results"]["i-003"] is False

    def test_returns_error_on_exception(self):
        svc = _make_service()
        svc._aws_client.ec2_client.start_instances.side_effect = RuntimeError("aws err")
        op = _op(ProviderOperationType.START_INSTANCES, {"instance_ids": ["i-001"]})
        with patch("orb.infrastructure.resilience.retry_decorator.time.sleep"):
            result = svc.start_instances(op)
        assert not result.success
        assert result.error_code == "START_INSTANCES_ERROR"


# ---------------------------------------------------------------------------
# stop_instances
# ---------------------------------------------------------------------------


class TestStopInstances:
    def test_returns_error_when_no_instance_ids(self):
        svc = _make_service()
        op = _op(ProviderOperationType.STOP_INSTANCES, {"instance_ids": []})
        result = svc.stop_instances(op)
        assert not result.success
        assert result.error_code == "MISSING_INSTANCE_IDS"

    def test_returns_success_with_results_mapping_stopping_state(self):
        svc = _make_service()
        svc._aws_client.ec2_client.stop_instances.return_value = {
            "StoppingInstances": [{"InstanceId": "i-001", "CurrentState": {"Name": "stopping"}}]
        }
        op = _op(ProviderOperationType.STOP_INSTANCES, {"instance_ids": ["i-001"]})
        result = svc.stop_instances(op)
        assert result.success
        assert result.data["results"]["i-001"] is True

    def test_stopped_state_is_also_success(self):
        svc = _make_service()
        svc._aws_client.ec2_client.stop_instances.return_value = {
            "StoppingInstances": [{"InstanceId": "i-002", "CurrentState": {"Name": "stopped"}}]
        }
        op = _op(ProviderOperationType.STOP_INSTANCES, {"instance_ids": ["i-002"]})
        result = svc.stop_instances(op)
        assert result.data["results"]["i-002"] is True

    def test_returns_false_for_unexpected_state(self):
        svc = _make_service()
        svc._aws_client.ec2_client.stop_instances.return_value = {
            "StoppingInstances": [{"InstanceId": "i-003", "CurrentState": {"Name": "terminated"}}]
        }
        op = _op(ProviderOperationType.STOP_INSTANCES, {"instance_ids": ["i-003"]})
        result = svc.stop_instances(op)
        assert result.data["results"]["i-003"] is False

    def test_returns_error_on_exception(self):
        svc = _make_service()
        svc._aws_client.ec2_client.stop_instances.side_effect = RuntimeError("aws err")
        op = _op(ProviderOperationType.STOP_INSTANCES, {"instance_ids": ["i-001"]})
        with patch("orb.infrastructure.resilience.retry_decorator.time.sleep"):
            result = svc.stop_instances(op)
        assert not result.success
        assert result.error_code == "STOP_INSTANCES_ERROR"


# ---------------------------------------------------------------------------
# cleanup_machine_resources
# ---------------------------------------------------------------------------


class TestCleanupMachineResources:
    def test_returns_error_when_no_machine(self):
        svc = _make_service()
        op = _op(ProviderOperationType.CLEANUP_MACHINE_RESOURCES, {})
        result = svc.cleanup_machine_resources(op)
        assert not result.success
        assert result.error_code == "MISSING_MACHINE"

    def test_success_when_all_resources_torn_down(self):
        svc = _make_service()
        svc._machine_adapter.cleanup_machine_resources.return_value = {
            "volumes": {"success": ["vol-1"], "failed": []},
            "network_interfaces": {"success": ["eni-1"], "failed": []},
        }
        op = _op(ProviderOperationType.CLEANUP_MACHINE_RESOURCES, {"machine": MagicMock()})
        result = svc.cleanup_machine_resources(op)
        assert result.success

    def test_partial_failure_returns_error_result(self):
        # The adapter reports a per-resource delete failure inside the returned
        # dict rather than raising. That is a partial teardown leaving an
        # orphaned volume, so the service must surface it as a failure instead
        # of a success result the caller would treat as a clean teardown.
        svc = _make_service()
        svc._machine_adapter.cleanup_machine_resources.return_value = {
            "volumes": {"success": [], "failed": [{"id": "vol-1", "error": "boom"}]},
            "network_interfaces": {"success": ["eni-1"], "failed": []},
        }
        op = _op(ProviderOperationType.CLEANUP_MACHINE_RESOURCES, {"machine": MagicMock()})
        result = svc.cleanup_machine_resources(op)
        assert not result.success
        assert result.error_code == "CLEANUP_MACHINE_RESOURCES_PARTIAL_FAILURE"
        assert "volumes" in result.error_message

    def test_network_interface_failure_returns_error_result(self):
        svc = _make_service()
        svc._machine_adapter.cleanup_machine_resources.return_value = {
            "volumes": {"success": ["vol-1"], "failed": []},
            "network_interfaces": {"success": [], "failed": [{"id": "eni-1", "error": "boom"}]},
        }
        op = _op(ProviderOperationType.CLEANUP_MACHINE_RESOURCES, {"machine": MagicMock()})
        result = svc.cleanup_machine_resources(op)
        assert not result.success
        assert "network_interfaces" in result.error_message

    def test_returns_error_on_adapter_exception(self):
        svc = _make_service()
        svc._machine_adapter.cleanup_machine_resources.side_effect = RuntimeError("aws err")
        op = _op(ProviderOperationType.CLEANUP_MACHINE_RESOURCES, {"machine": MagicMock()})
        result = svc.cleanup_machine_resources(op)
        assert not result.success
        assert result.error_code == "CLEANUP_MACHINE_RESOURCES_ERROR"


# ---------------------------------------------------------------------------
# create_instances — async
# ---------------------------------------------------------------------------


class TestCreateInstances:
    def test_returns_error_when_no_template_config(self):
        svc = _make_service()
        op = _op(ProviderOperationType.CREATE_INSTANCES, {})
        result = asyncio.run(svc.create_instances(op, {}))
        assert not result.success
        assert result.error_code == "MISSING_TEMPLATE_CONFIG"

    def test_returns_error_when_no_handler_found(self):
        svc = _make_service()
        op = _op(
            ProviderOperationType.CREATE_INSTANCES,
            {
                "template_config": {
                    "provider_api": "SomeUnknownAPI",
                    "template_id": "tmpl-1",
                    "image_id": "ami-xxx",
                    "instance_type": "t2.micro",
                    "subnet_ids": [],
                    "security_group_ids": [],
                }
            },
        )
        result = asyncio.run(svc.create_instances(op, {}))
        assert not result.success
        assert result.error_code == "HANDLER_NOT_FOUND"

    def test_success_via_provisioning_adapter(self):
        svc = _make_service()
        svc._provisioning_adapter.provision_resources = AsyncMock(
            return_value={
                "resource_ids": ["fleet-001"],
                "instances": [{"instance_id": "i-001"}],
                "provider_data": {"method": "ec2fleet"},
            }
        )
        mock_handler = MagicMock()
        op = _op(
            ProviderOperationType.CREATE_INSTANCES,
            {
                "template_config": {
                    "provider_api": "EC2Fleet",
                    "template_id": "tmpl-1",
                    "image_id": "ami-xxx",
                    "instance_type": "t2.micro",
                    "subnet_ids": ["subnet-001"],
                    "security_group_ids": [],
                },
                "count": 1,
            },
        )
        result = asyncio.run(svc.create_instances(op, {"EC2Fleet": mock_handler}))
        assert result.success
        assert result.data["provider_api"] == "EC2Fleet"

    def test_metadata_fields_extracted_from_metadata_block(self):
        svc = _make_service()
        svc._provisioning_adapter.provision_resources = AsyncMock(
            return_value={
                "resource_ids": [],
                "instances": [],
                "provider_data": {},
            }
        )
        mock_handler = MagicMock()
        op = _op(
            ProviderOperationType.CREATE_INSTANCES,
            {
                "template_config": {
                    "provider_api": "RunInstances",
                    "template_id": "tmpl-2",
                    "image_id": "ami-xxx",
                    "instance_type": "t2.micro",
                    "subnet_ids": [],
                    "security_group_ids": [],
                    "metadata": {
                        "key_name": "my-key",
                        "user_data": "#!/bin/bash",
                    },
                }
            },
        )
        result = asyncio.run(svc.create_instances(op, {"RunInstances": mock_handler}))
        assert result.success

    def test_returns_error_on_provision_failure(self):
        svc = _make_service()
        svc._provisioning_adapter.provision_resources = AsyncMock(
            side_effect=RuntimeError("prov fail")
        )
        mock_handler = MagicMock()
        op = _op(
            ProviderOperationType.CREATE_INSTANCES,
            {
                "template_config": {
                    "provider_api": "EC2Fleet",
                    "template_id": "tmpl-1",
                    "image_id": "ami-xxx",
                    "instance_type": "t2.micro",
                    "subnet_ids": [],
                    "security_group_ids": [],
                }
            },
        )
        result = asyncio.run(svc.create_instances(op, {"EC2Fleet": mock_handler}))
        assert not result.success
        assert result.error_code == "CREATE_INSTANCES_ERROR"
