"""Unit tests for the partial-terminate rule and the group collector."""

from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from orb.providers.aws.exceptions.aws_exceptions import AWSInfrastructureError
from orb.providers.aws.infrastructure.handlers.fleet_release_lock import FleetReleaseBusyError
from orb.providers.aws.utilities.partial_terminate import (
    GroupOutcomes,
    PartialTerminateError,
    raise_if_unaccepted,
    unaccepted_ids,
)

pytestmark = pytest.mark.unit


class TestUnacceptedIds:
    def test_client_shape(self):
        result = {"TerminatingInstances": [{"InstanceId": "i-1"}], "already_terminated": []}
        assert unaccepted_ids(["i-1", "i-2"], result) == ["i-2"]

    def test_adapter_shape_with_dict_and_str_items(self):
        result = {"terminated_instances": [{"instance_id": "i-1"}, "i-2"]}
        assert unaccepted_ids(["i-1", "i-2", "i-3"], result) == ["i-3"]

    def test_not_found_counts_as_accepted_and_duplicates_collapse(self):
        result = {"TerminatingInstances": [], "already_terminated": ["i-1"]}
        assert unaccepted_ids(["i-1", "i-1"], result) == []

    def test_recognised_empty_result_accepts_none(self):
        assert unaccepted_ids(["i-1"], {"terminated_instances": []}) == ["i-1"]

    @pytest.mark.parametrize("result", [MagicMock(), {"status": "success"}])
    def test_unrecognised_shape_is_accepted_with_a_warning(self, result):
        logger = MagicMock()
        raise_if_unaccepted(["i-1"], result, logger)
        logger.warning.assert_called_once()


class TestGroupOutcomes:
    def test_all_groups_ok_returns(self):
        outcomes = GroupOutcomes()
        outcomes.run(["i-1"], lambda: None)
        outcomes.finish(["i-1"])

    def test_partial_and_ok_groups_merge(self):
        outcomes = GroupOutcomes()
        outcomes.run(["i-1", "i-2"], MagicMock(side_effect=PartialTerminateError(["i-1"], ["i-2"])))
        outcomes.run(["i-3"], lambda: None)
        with pytest.raises(PartialTerminateError) as raised:
            outcomes.finish(["i-1", "i-2", "i-3"])
        assert raised.value.successful_ids == ["i-1", "i-3"]
        assert raised.value.failed_ids == ["i-2"]

    def test_error_and_ok_groups_do_not_mark_the_failed_group_terminated(self):
        outcomes = GroupOutcomes()
        outcomes.run(["i-1"], MagicMock(side_effect=AWSInfrastructureError("boom")))
        outcomes.run(["i-2"], lambda: None)
        with pytest.raises(PartialTerminateError) as raised:
            outcomes.finish(["i-1", "i-2"])
        assert raised.value.successful_ids == ["i-2"]
        assert raised.value.failed_ids == ["i-1"]
        assert "boom" in str(raised.value)

    def test_id_in_no_group_is_failed(self):
        outcomes = GroupOutcomes()
        outcomes.run(["i-1"], lambda: None)
        with pytest.raises(PartialTerminateError) as raised:
            outcomes.finish(["i-1", "i-2"])
        assert raised.value.failed_ids == ["i-2"]

    def test_single_failing_group_reraises_the_original_error(self):
        error = ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "Op")
        outcomes = GroupOutcomes()
        outcomes.run(["i-1"], MagicMock(side_effect=error))
        with pytest.raises(ClientError) as raised:
            outcomes.finish(["i-1"])
        assert raised.value is error

    def test_two_groups_both_failing_keep_both_messages(self):
        outcomes = GroupOutcomes()
        outcomes.run(["i-1"], MagicMock(side_effect=AWSInfrastructureError("first broke")))
        outcomes.run(["i-2"], MagicMock(side_effect=FleetReleaseBusyError("second busy")))
        with pytest.raises(AWSInfrastructureError) as raised:
            outcomes.finish(["i-1", "i-2"])
        assert "first broke" in str(raised.value)
        assert "second busy" in str(raised.value)

    def test_empty_partial_and_another_groups_error_keep_every_failed_id(self):
        outcomes = GroupOutcomes()
        outcomes.run(
            ["i-1", "i-2"], MagicMock(side_effect=PartialTerminateError([], ["i-1", "i-2"]))
        )
        outcomes.run(["i-3"], MagicMock(side_effect=AWSInfrastructureError("other group broke")))
        with pytest.raises(PartialTerminateError) as raised:
            outcomes.finish(["i-1", "i-2", "i-3"])
        assert raised.value.successful_ids == []
        assert raised.value.failed_ids == ["i-1", "i-2", "i-3"]
