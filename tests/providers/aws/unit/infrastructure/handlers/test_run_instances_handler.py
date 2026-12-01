"""Unit tests for RunInstancesHandler.check_hosts_status and ProviderFulfilment."""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from orb.domain.base.provider_fulfilment import CheckHostsStatusResult
from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError, AWSValidationError
from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import handler_result_of
from orb.providers.aws.infrastructure.launch_template.manager import (
    LTInspection,
    LTNetworkingState,
)


def _make_handler() -> Any:
    aws_client = MagicMock()
    logger = MagicMock()
    aws_ops = MagicMock()
    launch_template_manager = MagicMock()
    handler: Any = RunInstancesHandler(aws_client, logger, aws_ops, launch_template_manager)
    handler._machine_adapter = None
    return handler


def _make_request(
    resource_ids=None, instance_ids=None, provider_data=None, metadata=None, requested_count=2
):
    request = MagicMock()
    request.request_id = "req-ri-123"
    request.resource_ids = resource_ids or []
    request.provider_api = "RunInstances"
    request.provider_data = provider_data if provider_data is not None else {}
    request.metadata = metadata if metadata is not None else {}
    request.requested_count = requested_count
    return request


def _make_client_error(code="InternalError"):
    return ClientError({"Error": {"Code": code, "Message": "boom"}}, "DescribeInstances")


def _formatted_instances(instance_ids, resource_id="r-test"):
    """Return already-formatted instance dicts (as _format_instance_data returns them)."""
    return [
        {
            "instance_id": iid,
            "resource_id": resource_id,
            "status": "running",
            "private_ip": f"10.0.3.{i}",
            "public_ip": None,
            "launch_time": None,
            "instance_type": "t3.medium",
            "image_id": "ami-run",
            "subnet_id": None,
            "security_group_ids": [],
            "vpc_id": None,
        }
        for i, iid in enumerate(instance_ids)
    ]


class TestRunInstancesHandlerCheckHostsStatus:
    def test_check_hosts_status_returns_check_hosts_status_result(self):
        """check_hosts_status returns CheckHostsStatusResult (not a plain list)."""
        handler = _make_handler()
        instance_ids = ["i-run1", "i-run2"]
        request = _make_request(
            resource_ids=["r-res1"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-res1"},
            requested_count=2,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-res1"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))
        assert isinstance(result, CheckHostsStatusResult)

    def test_check_hosts_status_all_running_fulfilled(self):
        """All running instances → fulfilment state == 'fulfilled'."""
        handler = _make_handler()
        instance_ids = ["i-run1", "i-run2"]
        request = _make_request(
            resource_ids=["r-res1"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-res1"},
            requested_count=2,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-res1"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 2
        assert result.fulfilment.state == "fulfilled"
        assert result.fulfilment.running_count == 2

    def test_check_hosts_status_all_running_instances_ids(self):
        """All running instances → instance IDs present."""
        handler = _make_handler()
        instance_ids = ["i-run1", "i-run2"]
        request = _make_request(
            resource_ids=["r-res1"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-res1"},
            requested_count=2,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-res1"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        returned_ids = {r["instance_id"] for r in result.instances}
        assert returned_ids == set(instance_ids)

    def test_check_hosts_status_mixed_states(self):
        """Handler returns whatever _get_instance_details gives — no state filtering."""
        handler = _make_handler()
        instance_ids = ["i-running1", "i-stopped1", "i-terminated1"]
        request = _make_request(
            resource_ids=["r-mixed"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-mixed"},
            requested_count=3,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-mixed"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 3

    def test_check_hosts_status_empty_resource_ids(self):
        """No resource_ids and no instance_ids → returns in_progress fulfilment."""
        handler = _make_handler()
        request = _make_request(resource_ids=[], provider_data={}, metadata={})

        with patch.object(handler, "_get_instance_details") as mock_get:
            result = handler_result_of(handler.check_hosts_status(request))

        assert isinstance(result, CheckHostsStatusResult)
        assert result.instances == []
        assert result.fulfilment.state == "in_progress"
        mock_get.assert_not_called()

    def test_check_hosts_status_aws_error(self):
        """Exception from _get_instance_details → raises AWSInfrastructureError."""
        handler = _make_handler()
        instance_ids = ["i-err1"]
        request = _make_request(
            resource_ids=["r-err"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-err"},
        )
        with patch.object(
            handler, "_get_instance_details", side_effect=_make_client_error("InternalError")
        ):
            with pytest.raises(AWSInfrastructureError):
                handler.check_hosts_status(request)

    def test_check_hosts_status_falls_back_to_metadata_instance_ids(self):
        """No provider_data → falls back to metadata instance_ids."""
        handler = _make_handler()
        instance_ids = ["i-meta1", "i-meta2"]
        request = _make_request(
            resource_ids=["r-meta"],
            provider_data={},
            metadata={"instance_ids": instance_ids},
            requested_count=2,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-meta"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 2

    def test_check_hosts_status_returns_correct_count(self):
        """Verify instance count in result matches instances returned."""
        handler = _make_handler()
        instance_ids = ["i-r1", "i-r2", "i-r3", "i-r4"]
        request = _make_request(
            resource_ids=["r-cnt"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-cnt"},
            requested_count=4,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-cnt"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 4

    def test_check_hosts_status_preserves_instance_ids(self):
        """Instance IDs in result match input."""
        handler = _make_handler()
        instance_ids = ["i-ri-preserve1", "i-ri-preserve2"]
        request = _make_request(
            resource_ids=["r-ids"],
            provider_data={"instance_ids": instance_ids, "reservation_id": "r-ids"},
            requested_count=2,
        )
        with patch.object(
            handler,
            "_get_instance_details",
            return_value=_formatted_instances(instance_ids, "r-ids"),
        ):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        returned_ids = {r["instance_id"] for r in result.instances}
        assert returned_ids == set(instance_ids)

    def test_check_hosts_status_state_filtering_is_strict(self):
        """Only instances returned by _get_instance_details appear in result."""
        handler = _make_handler()
        launched_ids = ["i-strict1", "i-strict2"]
        returned_by_aws = _formatted_instances(["i-strict1"], "r-strict")
        request = _make_request(
            resource_ids=["r-strict"],
            provider_data={"instance_ids": launched_ids, "reservation_id": "r-strict"},
            requested_count=2,
        )
        with patch.object(handler, "_get_instance_details", return_value=returned_by_aws):
            with patch.object(
                handler, "_format_instance_data", side_effect=lambda insts, rid, api_val: insts
            ):
                result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 1
        assert result.instances[0]["instance_id"] == "i-strict1"

    def test_check_hosts_status_uses_resource_ids_when_no_instance_ids(self):
        """Falls back to _find_instances_by_resource_ids when no instance_ids anywhere."""
        handler = _make_handler()
        request = _make_request(resource_ids=["r-fallback"], provider_data={}, metadata={})
        from orb.domain.base.provider_fulfilment import ProviderFulfilment

        fallback_result = CheckHostsStatusResult(
            instances=_formatted_instances(["i-fb1"], "r-fallback"),
            fulfilment=ProviderFulfilment(state="in_progress", message="test"),
        )
        with patch.object(handler, "_find_instances_by_resource_ids", return_value=fallback_result):
            result = handler_result_of(handler.check_hosts_status(request))

        assert len(result.instances) == 1
        assert result.instances[0]["instance_id"] == "i-fb1"


class TestRunInstancesProviderFulfilment:
    """Unit tests for RunInstances fulfilment computation."""

    def _run(self, instances, requested_count):
        handler = _make_handler()
        return handler._compute_run_instances_fulfilment(instances, requested_count)

    def _inst(self, status):
        return {"instance_id": "i-x", "status": status}

    def test_all_running_at_target_is_fulfilled(self):
        instances = [self._inst("running"), self._inst("running")]
        f = self._run(instances, 2)
        assert f.state == "fulfilled"
        assert f.running_count == 2

    def test_running_exceeds_target_is_fulfilled(self):
        instances = [self._inst("running")] * 3
        f = self._run(instances, 2)
        assert f.state == "fulfilled"

    def test_pending_instances_is_in_progress(self):
        instances = [self._inst("running"), self._inst("pending")]
        f = self._run(instances, 2)
        assert f.state == "in_progress"
        assert f.pending_count == 1

    def test_no_instances_is_in_progress(self):
        f = self._run([], 2)
        assert f.state == "in_progress"

    def test_some_running_below_target_is_in_progress(self):
        instances = [self._inst("running")]
        f = self._run(instances, 2)
        # 1 running, no pending → partial. RunInstances is synchronous, so the
        # shortfall is settled: the verdict is final and must terminalise.
        assert f.state == "partial"
        assert f.final is True

    def test_all_failed_is_failed(self):
        instances = [self._inst("failed"), self._inst("failed")]
        f = self._run(instances, 2)
        assert f.state == "failed"


class TestRunInstancesHandlerMachineAdapterContext:
    def test_check_hosts_status_passes_context_to_get_instance_details(self):
        """check_hosts_status passes request_id and resource_id to _get_instance_details."""
        handler = _make_handler()
        instance_ids = ["i-ctx1", "i-ctx2"]
        resource_id = "r-ctx-res"
        request = _make_request(
            resource_ids=[resource_id],
            provider_data={"instance_ids": instance_ids, "reservation_id": resource_id},
            requested_count=2,
        )

        with patch.object(handler, "_get_instance_details", return_value=[]) as mock_details:
            with patch.object(handler, "_format_instance_data", return_value=[]):
                handler.check_hosts_status(request)

        mock_details.assert_called_once_with(
            instance_ids,
            request_id=str(request.request_id),
            resource_id=resource_id,
            provider_api="RunInstances",
        )

    def test_find_instances_by_resource_ids_passes_context(self):
        """_find_instances_by_resource_ids passes request_id and resource_id to _get_instance_details."""
        handler = _make_handler()
        resource_id = "r-find-res"
        request = _make_request(resource_ids=[resource_id])

        handler.aws_client.ec2_client.configure_mock(
            describe_instances=MagicMock(
                return_value={
                    "Reservations": [
                        {
                            "ReservationId": resource_id,
                            "Instances": [{"InstanceId": "i-find1"}],
                        }
                    ]
                }
            )
        )

        with patch.object(handler, "_get_instance_details", return_value=[]) as mock_details:
            with patch.object(handler, "_format_instance_data", return_value=[]):
                handler._find_instances_by_resource_ids(request, [resource_id])

        mock_details.assert_called_once_with(
            ["i-find1"],
            request_id=str(request.request_id),
            resource_id=resource_id,
            provider_api="RunInstances",
        )

    def test_find_instances_by_resource_ids_raises_on_unsupported_filter(self):
        """An unsupported reservation-id filter is a real failure, not a retry."""
        handler = _make_handler()
        request = _make_request(resource_ids=["r-1"])
        describe = MagicMock(
            side_effect=ClientError(
                {
                    "Error": {
                        "Code": "NotImplemented",
                        "Message": "Filter dicts have not been implemented in Moto for 'reservation-id'",
                    }
                },
                "DescribeInstances",
            )
        )
        handler.aws_client.ec2_client.configure_mock(describe_instances=describe)

        with pytest.raises(AWSInfrastructureError):
            handler._find_instances_by_resource_ids(request, ["r-1"])

        assert describe.call_count == 1
        describe.assert_called_once_with(Filters=[{"Name": "reservation-id", "Values": ["r-1"]}])

    def test_find_instances_by_resource_ids_reads_every_page(self):
        """Instances on later NextToken pages are included."""
        handler = _make_handler()
        request = _make_request(resource_ids=["r-1"])
        pages = [
            {
                "Reservations": [{"ReservationId": "r-1", "Instances": [{"InstanceId": "i-1"}]}],
                "NextToken": "page-2",
            },
            {"Reservations": [{"ReservationId": "r-1", "Instances": [{"InstanceId": "i-2"}]}]},
        ]
        describe = MagicMock(side_effect=pages)
        handler.aws_client.ec2_client.configure_mock(describe_instances=describe)

        with patch.object(handler, "_get_instance_details", return_value=[]) as mock_details:
            with patch.object(handler, "_format_instance_data", return_value=[]):
                handler._find_instances_by_resource_ids(request, ["r-1"])

        assert describe.call_count == 2
        assert describe.call_args_list[1].kwargs["NextToken"] == "page-2"
        assert mock_details.call_args.args[0] == ["i-1", "i-2"]

    def test_lookup_reservation_instance_ids_returns_empty_for_unknown_reservation(self):
        """An unknown reservation on the cancel path yields no instances, not an error."""
        handler = _make_handler()
        handler.aws_client.ec2_client.configure_mock(
            describe_instances=MagicMock(
                side_effect=ClientError(
                    {"Error": {"Code": "InvalidReservationID.NotFound", "Message": "gone"}},
                    "DescribeInstances",
                )
            )
        )

        assert handler._lookup_reservation_instance_ids("r-gone") == []

    def test_find_instances_by_resource_ids_skips_unknown_reservation(self):
        """A reservation AWS no longer knows about is skipped, not fatal."""
        handler = _make_handler()
        request = _make_request(resource_ids=["r-gone"])
        handler.aws_client.ec2_client.configure_mock(
            describe_instances=MagicMock(
                side_effect=ClientError(
                    {"Error": {"Code": "InvalidReservationID.NotFound", "Message": "gone"}},
                    "DescribeInstances",
                )
            )
        )

        result = handler._find_instances_by_resource_ids(request, ["r-gone"])

        assert result.instances == []


def _make_aws_template(*, subnet_ids=None, security_group_ids=None, launch_template_id="lt-abc"):
    """Build a minimal AWSTemplate-like mock for legacy params builder."""
    tmpl = MagicMock()
    tmpl.template_id = "tmpl-1"
    tmpl.launch_template_id = launch_template_id
    tmpl.subnet_ids = subnet_ids or []
    tmpl.security_group_ids = security_group_ids or []
    tmpl.subnet_id = None
    tmpl.machine_types = None
    tmpl.price_type = "ondemand"
    tmpl.max_price = None
    tmpl.tags = None
    return tmpl


def _make_request_for_params(request_id="req-1", count=1):
    request = MagicMock()
    request.request_id = request_id
    request.requested_count = count
    return request


def _handler_with_config_port():
    handler = _make_handler()
    handler.config_port = MagicMock()
    handler.config_sections_port = MagicMock()
    handler.config_sections_port.get_resource_prefix.return_value = "orb-"
    return handler


class TestRunInstancesHandlerNetworkingInject:
    """Regression: networking inject must respect LTNetworkingState.

    Resolves docs/bug-runinstances-unknown-unauthorized-injects-networking.md
    UNKNOWN_UNAUTHORIZED row is the regression.
    """

    @pytest.mark.parametrize(
        "lt_state,expect_subnet,expect_sgs,expect_raises",
        [
            (LTNetworkingState.HAS_NETWORKING, False, False, True),
            (LTNetworkingState.NO_NETWORKING, True, True, False),
            (LTNetworkingState.UNKNOWN_UNAUTHORIZED, False, False, False),
        ],
    )
    def test_inject_respects_lt_state(self, lt_state, expect_subnet, expect_sgs, expect_raises):
        handler = _handler_with_config_port()
        handler.launch_template_manager.inspect_launch_template.return_value = LTInspection(
            networking=lt_state, sets_market_options=False
        )

        aws_template = _make_aws_template(
            subnet_ids=["subnet-1"],
            security_group_ids=["sg-1"],
            launch_template_id="lt-abc",
        )
        request = _make_request_for_params()

        if expect_raises:
            with pytest.raises(AWSValidationError):
                handler._create_run_instances_params_legacy(
                    aws_template, request, "lt-abc", "$Latest"
                )
            return

        params = handler._create_run_instances_params_legacy(
            aws_template, request, "lt-abc", "$Latest"
        )

        assert ("SubnetId" in params) is expect_subnet
        assert ("SecurityGroupIds" in params) is expect_sgs
        if expect_subnet:
            assert params["SubnetId"] == "subnet-1"
        if expect_sgs:
            assert params["SecurityGroupIds"] == ["sg-1"]


class TestRunInstancesTags:
    def test_legacy_params_carry_no_resource_id_tag(self):
        handler = _handler_with_config_port()
        handler.launch_template_manager.inspect_launch_template.return_value = LTInspection(
            networking=LTNetworkingState.NO_NETWORKING, sets_market_options=False
        )
        aws_template = _make_aws_template(subnet_ids=["subnet-1"], security_group_ids=["sg-1"])

        params = handler._create_run_instances_params_legacy(
            aws_template, _make_request_for_params(), "lt-abc", "$Latest"
        )

        tag_specs = params["TagSpecifications"]
        assert tag_specs
        for spec in tag_specs:
            keys = {t["Key"] for t in spec["Tags"]}
            assert "orb:request-id" in keys
            assert "orb:resource-id" not in keys


class TestRunInstancesTeardownClassification:
    """Intentional teardown is not a launch failure."""

    def _run(self, statuses, requested_count):
        handler = _make_handler()
        instances = [{"instance_id": f"i-{n}", "status": s} for n, s in enumerate(statuses)]
        return handler._compute_run_instances_fulfilment(instances, requested_count)

    def _run_with_reason(self, statuses, requested_count, reason):
        handler = _make_handler()
        instances = [
            {"instance_id": f"i-{n}", "status": s, "status_reason": reason}
            for n, s in enumerate(statuses)
        ]
        return handler._compute_run_instances_fulfilment(instances, requested_count)

    @pytest.mark.parametrize("gone", ["shutting-down", "terminated", "stopping", "stopped"])
    def test_target_met_then_requested_teardown_stays_fulfilled(self, gone):
        instances = [
            {"instance_id": "i-0", "status": "running"},
            {
                "instance_id": "i-1",
                "status": gone,
                "status_reason": "Client.UserInitiatedShutdown: User initiated shutdown",
            },
        ]
        f = _make_handler()._compute_run_instances_fulfilment(instances, 2)
        assert f.state == "fulfilled"
        assert f.failed_count == 0
        assert f.running_count == 1

    @pytest.mark.parametrize("gone", ["shutting-down", "terminated"])
    def test_all_instances_gone_is_terminal(self, gone):
        f = self._run_with_reason(
            [gone, gone], 2, "Client.UserInitiatedShutdown: User initiated shutdown"
        )
        assert f.state == "failed"
        assert f.final is True
        assert f.failed_count == 0

    @pytest.mark.parametrize("gone", ["shutting-down", "terminated"])
    def test_ending_without_reason_after_target_reached_stays_fulfilled(self, gone):
        """Every requested instance exists, so a reasonless ending is a later teardown."""
        f = self._run(["running", gone], 2)
        assert f.state == "fulfilled"
        assert f.failed_count == 0

    @pytest.mark.parametrize("gone", ["shutting-down", "terminated"])
    def test_ending_without_reason_with_missing_instances_is_not_fulfilled(self, gone):
        """Fewer instances than requested: the reasonless ending may be a launch failure."""
        f = self._run(["running", gone], 3)
        assert f.state == "partial"
        assert f.final is True
        assert f.failed_count == 1

    @pytest.mark.parametrize("gone", ["shutting-down", "terminated"])
    def test_ending_without_reason_above_target_is_intentional(self, gone):
        f = self._run(["running", "running", gone], 2)
        assert f.state == "fulfilled"
        assert f.failed_count == 0

    def test_all_ending_without_reason_is_failed_and_final(self):
        f = self._run(["terminated", "terminated"], 2)
        assert f.state == "failed"
        assert f.final is True

    def test_teardown_with_launch_shortfall_is_partial(self):
        f = self._run(["running", "terminated"], 3)
        assert f.state == "partial"
        assert f.final is True

    def test_launch_failure_still_counts_as_failed(self):
        f = self._run(["failed", "failed"], 2)
        assert f.state == "failed"
        assert f.failed_count == 2

    @pytest.mark.parametrize("status", ["error", "starting"])
    def test_non_machine_statuses_are_not_classified(self, status):
        f = self._run([status, status], 2)
        assert f.state == "in_progress"
        assert f.failed_count == 0
        assert f.pending_count == 0

    def test_pending_beats_teardown(self):
        f = self._run(["running", "pending", "terminated"], 3)
        assert f.state == "in_progress"


class TestRunInstancesTeardownReasons:
    """State reasons tell AWS-ended instances apart from requested teardown."""

    def _run(self, instances, requested_count):
        return _make_handler()._compute_run_instances_fulfilment(instances, requested_count)

    @staticmethod
    def _inst(status, reason=None):
        return {"instance_id": "i-x", "status": status, "status_reason": reason}

    @pytest.mark.parametrize(
        "reason",
        [
            "Client.InternalError: Client error on launch",
            "Client.VolumeLimitExceeded: Volume limit exceeded",
            "Server.InsufficientInstanceCapacity: Insufficient capacity",
            "Server.SpotInstanceTermination: Spot instance termination",
        ],
    )
    def test_one_running_two_terminated_at_launch_stays_partial(self, reason):
        instances = [
            self._inst("running"),
            self._inst("terminated", reason),
            self._inst("terminated", reason),
        ]
        f = self._run(instances, 3)
        assert f.state == "partial"
        assert f.final is True
        assert f.failed_count == 2

    @pytest.mark.parametrize(
        "reason",
        [
            "Client.UserInitiatedShutdown: User initiated shutdown",
            "Client.InstanceInitiatedShutdown: Instance initiated shutdown",
            "User initiated (2026-01-01 00:00:00 GMT)",
        ],
    )
    def test_requested_teardown_after_target_met_stays_fulfilled(self, reason):
        instances = [self._inst("running"), self._inst("terminated", reason)]
        f = self._run(instances, 2)
        assert f.state == "fulfilled"
        assert f.failed_count == 0

    def test_all_terminated_at_launch_is_failed(self):
        reason = "Client.InternalError: Client error on launch"
        f = self._run([self._inst("terminated", reason)] * 2, 2)
        assert f.state == "failed"
        assert f.failed_count == 2


class TestReasonlessEndingIsWarned:
    def test_intentional_treatment_of_a_reasonless_ending_is_logged(self):
        handler = _make_handler()
        instances = [
            {"instance_id": "i-ok", "status": "running"},
            {"instance_id": "i-gone", "status": "terminated"},
        ]

        handler._compute_run_instances_fulfilment(instances, 2, "req-77")

        args = handler._logger.warning.call_args.args
        assert "i-gone" in args
        assert "req-77" in args

    def test_no_warning_when_the_ending_has_a_reason(self):
        handler = _make_handler()
        instances = [
            {"instance_id": "i-ok", "status": "running"},
            {
                "instance_id": "i-gone",
                "status": "terminated",
                "status_reason": "Client.UserInitiatedShutdown: User initiated shutdown",
            },
        ]

        handler._compute_run_instances_fulfilment(instances, 2, "req-77")

        handler._logger.warning.assert_not_called()

    def test_no_warning_when_instances_are_missing(self):
        handler = _make_handler()
        instances = [{"instance_id": "i-gone", "status": "terminated"}]

        handler._compute_run_instances_fulfilment(instances, 2, "req-77")

        handler._logger.warning.assert_not_called()


def _launch_template_result(override_version="4"):
    from orb.providers.aws.infrastructure.launch_template.manager import LaunchTemplateResult

    return LaunchTemplateResult(
        template_id="lt-user",
        version=override_version or "1",
        template_name="user-lt",
        is_new_version=override_version is not None,
        override_version=override_version,
    )


def _handler_failing_run_instances(error: Exception, override_version="4"):
    handler = _handler_with_config_port()
    handler.launch_template_manager.create_or_update_launch_template.return_value = (
        _launch_template_result(override_version)
    )
    handler._create_run_instances_params = MagicMock(  # type: ignore[method-assign]
        return_value={"MinCount": 1, "MaxCount": 1}
    )
    handler._retry_with_backoff = MagicMock(side_effect=error)  # type: ignore[method-assign]
    handler._lt_cleanup = MagicMock()
    return handler


class TestRunInstancesOverrideVersionCleanup:
    """A version added for a launch that AWS rejected is removed; an unknown outcome keeps it."""

    def test_definitive_rejection_deletes_the_recorded_version_once(self):
        error = ClientError(
            {"Error": {"Code": "InvalidParameterValue", "Message": "bad"}}, "RunInstances"
        )
        handler = _handler_failing_run_instances(error)

        with pytest.raises(Exception) as raised:
            handler._create_instances_with_response(_make_request(), _make_aws_template())

        assert raised.value.__cause__ is error
        handler._lt_cleanup.delete_override_version.assert_called_once_with(
            "lt-user", "4", "req-ri-123"
        )

    @pytest.mark.parametrize(
        "code", ["InternalError", "RequestLimitExceeded", "ServiceUnavailable"]
    )
    def test_transient_error_keeps_the_version(self, code):
        error = ClientError({"Error": {"Code": code, "Message": "m"}}, "RunInstances")
        handler = _handler_failing_run_instances(error)

        with pytest.raises(Exception):
            handler._create_instances_with_response(_make_request(), _make_aws_template())

        handler._lt_cleanup.delete_override_version.assert_not_called()

    def test_timeout_keeps_the_version(self):
        from botocore.exceptions import ReadTimeoutError

        handler = _handler_failing_run_instances(
            ReadTimeoutError(endpoint_url="https://ec2.example")
        )

        with pytest.raises(ReadTimeoutError):
            handler._create_instances_with_response(_make_request(), _make_aws_template())

        handler._lt_cleanup.delete_override_version.assert_not_called()

    def test_without_an_override_version_nothing_is_recorded_to_delete(self):
        error = ClientError(
            {"Error": {"Code": "InvalidParameterValue", "Message": "bad"}}, "RunInstances"
        )
        handler = _handler_failing_run_instances(error, override_version=None)

        with pytest.raises(Exception):
            handler._create_instances_with_response(_make_request(), _make_aws_template())

        handler._lt_cleanup.delete_override_version.assert_called_once_with(
            "lt-user", "", "req-ri-123"
        )


class TestDeleteOverrideVersion:
    def _service(self, *, description="Override for request req-1", default=False, enabled=True):
        from orb.config.schemas.cleanup_schema import CleanupConfig
        from orb.providers.aws.infrastructure.handlers.launch_template_cleanup import (
            LaunchTemplateCleanupService,
        )

        aws_client = MagicMock()
        ec2 = aws_client.ec2_client
        ec2.describe_launch_template_versions.return_value = {
            "LaunchTemplateVersions": [
                {"VersionDescription": description, "DefaultVersion": default}
            ]
        }
        ec2.delete_launch_template_versions.return_value = {}
        service = LaunchTemplateCleanupService(
            aws_client, MagicMock(), MagicMock(), config_sections_port=MagicMock()
        )
        service.get_cleanup_config = lambda: CleanupConfig(  # type: ignore[method-assign]
            enabled=enabled
        )
        return service, ec2

    def test_deletes_the_recorded_version_of_this_request(self):
        service, ec2 = self._service()

        service.delete_override_version("lt-user", "4", "req-1")

        ec2.delete_launch_template_versions.assert_called_once_with(
            LaunchTemplateId="lt-user", Versions=["4"]
        )

    def test_another_requests_version_is_untouched(self):
        service, ec2 = self._service(description="Override for request req-2")

        service.delete_override_version("lt-user", "4", "req-1")

        ec2.delete_launch_template_versions.assert_not_called()

    def test_default_version_is_untouched(self):
        service, ec2 = self._service(default=True)

        service.delete_override_version("lt-user", "4", "req-1")

        ec2.delete_launch_template_versions.assert_not_called()

    @pytest.mark.parametrize("version", ["1", "", "abc"])
    def test_first_and_unrecorded_versions_are_untouched(self, version):
        service, ec2 = self._service()

        service.delete_override_version("lt-user", version, "req-1")

        ec2.delete_launch_template_versions.assert_not_called()

    def test_cleanup_disabled_deletes_nothing(self):
        service, ec2 = self._service(enabled=False)

        service.delete_override_version("lt-user", "4", "req-1")

        ec2.delete_launch_template_versions.assert_not_called()

    def test_a_failing_delete_is_swallowed(self):
        service, ec2 = self._service()
        ec2.delete_launch_template_versions.side_effect = ClientError(
            {"Error": {"Code": "UnauthorizedOperation", "Message": "no"}}, "Delete"
        )

        service.delete_override_version("lt-user", "4", "req-1")
