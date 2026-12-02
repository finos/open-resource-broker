"""Unit tests for AWSOperations.

All AWS client calls are mocked — no real AWS connections are made.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from orb.infrastructure.resilience.exceptions import CircuitBreakerOpenError
from orb.providers.aws.exceptions.aws_exceptions import (
    AWSEntityNotFoundError,
    AWSInfrastructureError,
    AWSValidationError,
)
from orb.providers.aws.utilities.aws_operations import AWSOperations
from orb.providers.aws.utilities.partial_terminate import PartialTerminateError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_ops() -> AWSOperations:
    """Create an AWSOperations instance with all dependencies mocked."""
    aws_client = MagicMock()
    logger = MagicMock()
    ops = AWSOperations(aws_client=aws_client, logger=logger)
    return ops


def _client_error(code: str, message: str = "some message") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": message}}, "Op")


# ---------------------------------------------------------------------------
# terminate_instances_with_fallback
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTerminateInstancesWithFallback:
    def test_empty_ids_returns_empty_result(self):
        ops = _make_ops()
        result = ops.terminate_instances_with_fallback([])
        assert result == {"terminated_instances": []}

    def test_uses_request_adapter_when_provided(self):
        ops = _make_ops()
        adapter = MagicMock()
        adapter.terminate_instances.return_value = {"terminated_instances": ["i-111"]}
        result = ops.terminate_instances_with_fallback(["i-111"], request_adapter=adapter)
        adapter.terminate_instances.assert_called_once_with(["i-111"])
        assert result == {"terminated_instances": ["i-111"]}

    def test_adapter_error_status_raises(self):
        ops = _make_ops()
        adapter = MagicMock()
        adapter.terminate_instances.return_value = {
            "status": "error",
            "message": "Failed to terminate instances: denied",
        }
        with pytest.raises(AWSInfrastructureError, match="denied"):
            ops.terminate_instances_with_fallback(["i-111"], request_adapter=adapter)

    def test_adapter_success_status_returned(self):
        ops = _make_ops()
        adapter = MagicMock()
        adapter.terminate_instances.return_value = {
            "status": "success",
            "terminated_instances": [{"instance_id": "i-111"}],
        }
        result = ops.terminate_instances_with_fallback(["i-111"], request_adapter=adapter)
        assert result["status"] == "success"

    def test_falls_back_to_ec2_client_without_adapter(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"TerminatingInstances": [{"InstanceId": "i-abc"}]})
        ops.set_retry_method(retry)
        ops.terminate_instances_with_fallback(["i-abc"])
        retry.assert_called_once()

    def test_client_branch_short_echo_raises_partial_with_both_lists(self):
        ops = _make_ops()
        ops.set_retry_method(
            MagicMock(return_value={"TerminatingInstances": [{"InstanceId": "i-1"}]})
        )
        with pytest.raises(PartialTerminateError) as raised:
            ops.terminate_instances_with_fallback(["i-1", "i-2", "i-3"])
        assert raised.value.successful_ids == ["i-1"]
        assert raised.value.failed_ids == ["i-2", "i-3"]

    def test_adapter_branch_short_result_raises_partial(self):
        ops = _make_ops()
        adapter = MagicMock()
        adapter.terminate_instances.return_value = {
            "status": "success",
            "terminated_instances": [{"instance_id": "i-1"}],
        }
        with pytest.raises(PartialTerminateError) as raised:
            ops.terminate_instances_with_fallback(["i-1", "i-2"], request_adapter=adapter)
        assert raised.value.failed_ids == ["i-2"]

    def test_result_accepting_none_of_the_request_raises_partial(self):
        ops = _make_ops()
        ops.set_retry_method(MagicMock(return_value={"TerminatingInstances": []}))
        with pytest.raises(PartialTerminateError) as raised:
            ops.terminate_instances_with_fallback(["i-1"])
        assert raised.value.successful_ids == []
        assert raised.value.failed_ids == ["i-1"]

    def test_mock_adapter_result_is_accepted_and_does_not_raise(self):
        ops = _make_ops()
        adapter = MagicMock()
        ops.terminate_instances_with_fallback(["i-1"], request_adapter=adapter)
        ops._logger.warning.assert_called()

    def test_raises_when_retry_not_set_and_no_adapter(self):
        ops = _make_ops()
        with pytest.raises(ValueError, match="Retry method not set"):
            ops.terminate_instances_with_fallback(["i-abc"])

    def test_invalid_instance_id_returns_empty(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=_client_error("InvalidInstanceID.NotFound"))
        ops.set_retry_method(retry)
        result = ops.terminate_instances_with_fallback(["i-gone"])
        assert result == {"TerminatingInstances": [], "already_terminated": ["i-gone"]}

    def test_other_client_error_is_reraised(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=_client_error("AccessDenied"))
        ops.set_retry_method(retry)
        with pytest.raises(ClientError):
            ops.terminate_instances_with_fallback(["i-abc"])

    def test_generic_exception_is_reraised(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=RuntimeError("boom"))
        ops.set_retry_method(retry)
        with pytest.raises(RuntimeError):
            ops.terminate_instances_with_fallback(["i-abc"])


# ---------------------------------------------------------------------------
# execute_operation_with_standard_handling
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestExecuteOperationWithStandardHandling:
    def test_successful_operation_returns_result(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"ok": True})
        ops.set_retry_method(retry)
        result = ops.execute_operation_with_standard_handling(MagicMock(), "describe-things")
        assert result == {"ok": True}

    def test_raises_when_retry_not_set(self):
        """ValueError inside execute_operation_with_standard_handling is wrapped
        in AWSInfrastructureError by the except-Exception branch."""
        ops = _make_ops()
        with pytest.raises(AWSInfrastructureError):
            ops.execute_operation_with_standard_handling(MagicMock(), "op")

    def test_circuit_breaker_error_is_reraised(self):
        ops = _make_ops()
        cb_error = CircuitBreakerOpenError(
            service_name="ec2", failure_count=5, last_failure_time=0.0
        )
        retry = MagicMock(side_effect=cb_error)
        ops.set_retry_method(retry)
        with pytest.raises(CircuitBreakerOpenError):
            ops.execute_operation_with_standard_handling(MagicMock(), "op")

    def test_client_error_is_reraised_as_is(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=_client_error("ValidationException"))
        ops.set_retry_method(retry)
        with pytest.raises(ClientError):
            ops.execute_operation_with_standard_handling(MagicMock(), "op")

    def test_generic_exception_wrapped_in_aws_infrastructure_error(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=RuntimeError("unexpected"))
        ops.set_retry_method(retry)
        with pytest.raises(AWSInfrastructureError):
            ops.execute_operation_with_standard_handling(MagicMock(), "op")


# ---------------------------------------------------------------------------
# _convert_client_error
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestConvertClientError:
    def test_invalid_parameter_value_returns_validation_error(self):
        ops = _make_ops()
        err = _client_error("InvalidParameterValue")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSValidationError)

    def test_resource_not_found_returns_entity_not_found(self):
        ops = _make_ops()
        err = _client_error("ResourceNotFound")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSEntityNotFoundError)

    def test_invalid_instance_id_not_found_returns_entity_not_found(self):
        ops = _make_ops()
        err = _client_error("InvalidInstanceID.NotFound")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSEntityNotFoundError)

    def test_throttling_returns_infrastructure_error(self):
        ops = _make_ops()
        err = _client_error("Throttling")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSInfrastructureError)

    def test_unauthorized_operation_returns_infrastructure_error(self):
        ops = _make_ops()
        err = _client_error("UnauthorizedOperation")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSInfrastructureError)

    def test_unknown_error_code_returns_infrastructure_error(self):
        ops = _make_ops()
        err = _client_error("SomeOtherCode")
        result = ops._convert_client_error(err, "some-op")
        assert isinstance(result, AWSInfrastructureError)

    def test_error_message_included_in_result(self):
        ops = _make_ops()
        err = _client_error("InvalidParameterValue", "bad value given")
        result = ops._convert_client_error(err, "create-fleet")
        assert "bad value given" in str(result)


# ---------------------------------------------------------------------------
# log_operation_* methods
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestLogOperationMethods:
    def test_log_operation_start_with_resource_id(self):
        ops = _make_ops()
        ops.log_operation_start("create", "EC2Fleet", resource_id="fleet-123")
        ops._logger.info.assert_called()  # type: ignore[attr-defined]

    def test_log_operation_start_without_resource_id(self):
        ops = _make_ops()
        ops.log_operation_start("list", "EC2Fleet")
        ops._logger.info.assert_called()  # type: ignore[attr-defined]

    def test_log_operation_start_with_context(self):
        ops = _make_ops()
        ops.log_operation_start("describe", "ASG", extra_key="val")
        ops._logger.debug.assert_called()  # type: ignore[attr-defined]

    def test_log_operation_success(self):
        ops = _make_ops()
        ops.log_operation_success("delete", "EC2Fleet", "fleet-abc")
        ops._logger.info.assert_called()  # type: ignore[attr-defined]

    def test_log_operation_failure_with_resource_id(self):
        ops = _make_ops()
        ops.log_operation_failure("terminate", "instance", RuntimeError("boom"), "i-1")
        ops._logger.error.assert_called()  # type: ignore[attr-defined]

    def test_log_operation_failure_without_resource_id(self):
        ops = _make_ops()
        ops.log_operation_failure("terminate", "instance", RuntimeError("boom"))
        ops._logger.error.assert_called()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# get_resource_instances
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestGetResourceInstances:
    def test_returns_instance_ids_from_dict_list(self):
        ops = _make_ops()
        retry = MagicMock(
            return_value={"ActiveInstances": [{"InstanceId": "i-a"}, {"InstanceId": "i-b"}]}
        )
        ops.set_retry_method(retry)
        result = ops.get_resource_instances(
            "EC2Fleet", "fleet-1", MagicMock(), "ActiveInstances", FleetId="fleet-1"
        )
        assert result == ["i-a", "i-b"]

    def test_returns_string_instances_directly(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"Instances": ["i-x", "i-y"]})
        ops.set_retry_method(retry)
        result = ops.get_resource_instances("Fleet", "f-1", MagicMock(), "Instances")
        assert result == ["i-x", "i-y"]

    def test_returns_empty_list_on_exception(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=RuntimeError("fail"))
        ops.set_retry_method(retry)
        result = ops.get_resource_instances("Fleet", "f-1", MagicMock(), "Instances")
        assert result == []

    def test_returns_empty_list_when_retry_not_set(self):
        """get_resource_instances catches all exceptions and returns []."""
        ops = _make_ops()
        result = ops.get_resource_instances("Fleet", "f-1", MagicMock(), "Instances")
        assert result == []


# ---------------------------------------------------------------------------
# _get_package_name
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestGetPackageName:
    def test_returns_package_name_from_config_port(self):
        ops = _make_ops()
        config_port = MagicMock()
        config_port.get_package_info.return_value = {"name": "my-broker"}
        ops._config_port = config_port
        assert ops._get_package_name() == "my-broker"

    def test_returns_default_when_no_config_port(self):
        ops = _make_ops()
        ops._config_port = None
        assert ops._get_package_name() == "open-resource-broker"

    def test_returns_default_when_config_port_raises(self):
        ops = _make_ops()
        config_port = MagicMock()
        config_port.get_package_info.side_effect = RuntimeError("error")
        ops._config_port = config_port
        assert ops._get_package_name() == "open-resource-broker"


# ---------------------------------------------------------------------------
# describe_with_pagination_and_retry / _paginate_method
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDescribeWithPaginationAndRetry:
    def test_raises_when_retry_not_set(self):
        ops = _make_ops()
        with pytest.raises(ValueError, match="Retry method not set"):
            ops.describe_with_pagination_and_retry(MagicMock(), "Items", "describe-things")

    def test_uses_pagination_func_when_set(self):
        ops = _make_ops()
        # retry_with_backoff simply invokes the callable passed to it.
        ops.set_retry_method(lambda fn, operation_type=None: fn())
        paginate_func = MagicMock(return_value=[{"InstanceId": "i-1"}, {"InstanceId": "i-2"}])
        ops.set_pagination_method(paginate_func)

        result = ops.describe_with_pagination_and_retry(
            MagicMock(), "Items", "describe-things", Filter="x"
        )

        assert result == [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]
        paginate_func.assert_called_once()

    def test_propagates_exception_from_retry(self):
        ops = _make_ops()
        ops.set_retry_method(MagicMock(side_effect=RuntimeError("boom")))
        with pytest.raises(RuntimeError, match="boom"):
            ops.describe_with_pagination_and_retry(MagicMock(), "Items", "describe-things")


@pytest.mark.unit
class TestPaginateMethod:
    def test_falls_back_to_simple_call_without_pagination_func(self):
        ops = _make_ops()
        client_method = MagicMock(return_value={"Items": [{"InstanceId": "i-1"}]})

        result = ops._paginate_method(client_method, "Items", Filter="x")

        assert result == [{"InstanceId": "i-1"}]
        client_method.assert_called_once_with(Filter="x")

    def test_fallback_returns_empty_list_when_key_missing(self):
        ops = _make_ops()
        client_method = MagicMock(return_value={})

        result = ops._paginate_method(client_method, "Items")

        assert result == []

    def test_delegates_to_configured_pagination_func(self):
        ops = _make_ops()
        paginate_func = MagicMock(return_value=["a", "b"])
        ops.set_pagination_method(paginate_func)

        client_method = MagicMock()
        result = ops._paginate_method(client_method, "Items", Filter="y")

        assert result == ["a", "b"]
        paginate_func.assert_called_once_with(client_method, "Items", Filter="y")


# ---------------------------------------------------------------------------
# check_resource_status
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCheckResourceStatus:
    def test_returns_status_from_dict_response(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"FleetState": "active"})
        ops.set_retry_method(retry)

        status = ops.check_resource_status("EC2Fleet", "fleet-1", MagicMock(), "FleetState")

        assert status == "active"

    def test_navigates_nested_status_path(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"Group": {"LifecycleState": "InService"}})
        ops.set_retry_method(retry)

        status = ops.check_resource_status("ASG", "asg-1", MagicMock(), "Group.LifecycleState")

        assert status == "InService"

    def test_navigates_status_path_through_list_response(self):
        ops = _make_ops()
        retry = MagicMock(return_value=[{"FleetState": "active"}])
        ops.set_retry_method(retry)

        status = ops.check_resource_status("EC2Fleet", "fleet-1", MagicMock(), "FleetState")

        assert status == "active"

    def test_warns_when_status_does_not_match_expected(self):
        ops = _make_ops()
        retry = MagicMock(return_value={"FleetState": "modifying"})
        ops.set_retry_method(retry)

        status = ops.check_resource_status(
            "EC2Fleet", "fleet-1", MagicMock(), "FleetState", expected_status="active"
        )

        assert status == "modifying"
        ops._logger.warning.assert_called()  # type: ignore[attr-defined]

    def test_returns_unknown_when_retry_not_set(self):
        ops = _make_ops()
        status = ops.check_resource_status("EC2Fleet", "fleet-1", MagicMock(), "FleetState")
        assert status == "unknown"

    def test_returns_unknown_on_exception(self):
        ops = _make_ops()
        retry = MagicMock(side_effect=RuntimeError("boom"))
        ops.set_retry_method(retry)

        status = ops.check_resource_status("EC2Fleet", "fleet-1", MagicMock(), "FleetState")

        assert status == "unknown"


# ---------------------------------------------------------------------------
# Tagging operations: apply_base_tags_to_resource, discover_and_tag_fleet_instances
# ---------------------------------------------------------------------------


def _make_request_and_template():
    request = MagicMock()
    request.request_id = "req-123"
    template = MagicMock()
    template.template_id = "tmpl-456"
    return request, template


@pytest.mark.unit
class TestApplyBaseTagsToResource:
    def test_tags_resource_successfully(self):
        ops = _make_ops()
        request, template = _make_request_and_template()

        result = ops.apply_base_tags_to_resource("i-abc", request, template)

        assert result is True
        ops.aws_client.ec2_client.create_tags.assert_called_once()
        _, kwargs = ops.aws_client.ec2_client.create_tags.call_args
        assert kwargs["Resources"] == ["i-abc"]

    def test_applied_tags_carry_no_resource_id(self):
        ops = _make_ops()
        request, template = _make_request_and_template()

        ops.apply_base_tags_to_resource("i-abc", request, template)

        _, kwargs = ops.aws_client.ec2_client.create_tags.call_args
        keys = {t["Key"] for t in kwargs["Tags"]}
        assert "orb:request-id" in keys
        assert "orb:resource-id" not in keys

    def test_returns_false_and_logs_warning_on_failure(self):
        ops = _make_ops()
        request, template = _make_request_and_template()
        ops.aws_client.ec2_client.create_tags.side_effect = RuntimeError("boom")

        result = ops.apply_base_tags_to_resource("i-abc", request, template)

        assert result is False
        ops._logger.warning.assert_called()  # type: ignore[attr-defined]


@pytest.mark.unit
class TestDiscoverAndTagFleetInstances:
    def test_tags_ec2_fleet_instances(self):
        ops = _make_ops()
        request, template = _make_request_and_template()
        ops.aws_client.ec2_client.describe_fleet_instances.return_value = {
            "ActiveInstances": [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]
        }

        count = ops.discover_and_tag_fleet_instances("fleet-1", request, template, "EC2Fleet")

        assert count == 2
        assert ops.aws_client.ec2_client.create_tags.call_count == 2

    def test_tags_spot_fleet_instances(self):
        ops = _make_ops()
        request, template = _make_request_and_template()
        ops.aws_client.ec2_client.describe_spot_fleet_instances.return_value = {
            "ActiveInstances": [{"InstanceId": "i-1"}]
        }

        count = ops.discover_and_tag_fleet_instances("spot-fleet-1", request, template, "SpotFleet")

        assert count == 1

    def test_unknown_provider_api_returns_zero(self):
        ops = _make_ops()
        request, template = _make_request_and_template()

        count = ops.discover_and_tag_fleet_instances("fleet-1", request, template, "Unknown")

        assert count == 0
        ops._logger.warning.assert_called()  # type: ignore[attr-defined]

    def test_no_instances_found_returns_zero(self):
        ops = _make_ops()
        request, template = _make_request_and_template()
        ops.aws_client.ec2_client.describe_fleet_instances.return_value = {"ActiveInstances": []}

        count = ops.discover_and_tag_fleet_instances("fleet-1", request, template, "EC2Fleet")

        assert count == 0

    def test_exception_during_discovery_returns_zero(self):
        ops = _make_ops()
        request, template = _make_request_and_template()
        ops.aws_client.ec2_client.describe_fleet_instances.side_effect = RuntimeError("boom")

        # _get_ec2_fleet_instances swallows the exception and returns [],
        # so discover_and_tag_fleet_instances short-circuits via "no instances found".
        count = ops.discover_and_tag_fleet_instances("fleet-1", request, template, "EC2Fleet")

        assert count == 0


@pytest.mark.unit
class TestGetFleetInstancesHelpers:
    def test_get_ec2_fleet_instances_returns_ids(self):
        ops = _make_ops()
        ops.aws_client.ec2_client.describe_fleet_instances.return_value = {
            "ActiveInstances": [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]
        }

        result = ops._get_ec2_fleet_instances("fleet-1")

        assert result == ["i-1", "i-2"]

    def test_get_ec2_fleet_instances_returns_empty_on_error(self):
        ops = _make_ops()
        ops.aws_client.ec2_client.describe_fleet_instances.side_effect = RuntimeError("boom")

        result = ops._get_ec2_fleet_instances("fleet-1")

        assert result == []

    def test_get_spot_fleet_instances_returns_ids(self):
        ops = _make_ops()
        ops.aws_client.ec2_client.describe_spot_fleet_instances.return_value = {
            "ActiveInstances": [{"InstanceId": "i-9"}]
        }

        result = ops._get_spot_fleet_instances("spot-fleet-1")

        assert result == ["i-9"]

    def test_get_spot_fleet_instances_returns_empty_on_error(self):
        ops = _make_ops()
        ops.aws_client.ec2_client.describe_spot_fleet_instances.side_effect = RuntimeError("boom")

        result = ops._get_spot_fleet_instances("spot-fleet-1")

        assert result == []


# ---------------------------------------------------------------------------
# execute_with_standard_error_handling
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestExecuteWithStandardErrorHandling:
    def test_successful_operation_returns_result(self):
        ops = _make_ops()
        operation = MagicMock(return_value={"FleetId": "fleet-1"})

        result = ops.execute_with_standard_error_handling(
            operation, "create-fleet", context="EC2Fleet", DryRun=False
        )

        assert result == {"FleetId": "fleet-1"}
        operation.assert_called_once_with(DryRun=False)

    def test_client_error_converted_and_reraised(self):
        ops = _make_ops()
        operation = MagicMock(side_effect=_client_error("InvalidParameterValue"))

        with pytest.raises(AWSValidationError):
            ops.execute_with_standard_error_handling(operation, "create-fleet")

    def test_generic_exception_wrapped_in_aws_infrastructure_error(self):
        ops = _make_ops()
        operation = MagicMock(side_effect=RuntimeError("unexpected failure"))

        with pytest.raises(AWSInfrastructureError, match="Failed to create-fleet"):
            ops.execute_with_standard_error_handling(operation, "create-fleet")
