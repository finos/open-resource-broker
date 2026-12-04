"""Post-create ``orb:resource-id`` tagging of fleets, instances and spot requests."""

from typing import cast
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler
from orb.providers.aws.infrastructure.handlers.shared import resource_id_tags
from orb.providers.aws.infrastructure.handlers.shared.resource_id_tags import tag_after_launch

SLEEP = "orb.infrastructure.resilience.retry_decorator.time.sleep"


def _error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, "CreateTags")


def _handler(on_tag_failure: str = "warn") -> RunInstancesHandler:
    config_port = MagicMock()
    config_port.get_provider_config.return_value.tagging.on_tag_failure = on_tag_failure
    handler = RunInstancesHandler(
        aws_client=MagicMock(),
        logger=MagicMock(),
        aws_ops=MagicMock(),
        launch_template_manager=MagicMock(),
        config_port=config_port,
    )
    return handler


def _create_tags(handler) -> MagicMock:
    return handler.aws_client.ec2_client.create_tags


def test_tags_ids_with_the_resource_id():
    handler = _handler()
    assert tag_after_launch(handler, ["i-1", "sir-1"], "r-1") is None
    _create_tags(handler).assert_called_once_with(
        Resources=["i-1", "sir-1"], Tags=[{"Key": "orb:resource-id", "Value": "r-1"}]
    )


@pytest.mark.parametrize("ids", [[], [None], [None, ""]])
def test_empty_input_makes_no_call(ids):
    handler = _handler()
    assert tag_after_launch(handler, ids, "r-1") is None
    _create_tags(handler).assert_not_called()


def test_ids_are_deduplicated_and_missing_values_skipped():
    handler = _handler()
    tag_after_launch(handler, ["i-1", None, "i-1", "i-2"], "r-1")
    assert _create_tags(handler).call_args.kwargs["Resources"] == ["i-1", "i-2"]


def test_chunks_calls_and_keeps_going_after_a_failed_chunk(monkeypatch):
    monkeypatch.setattr(resource_id_tags, "CREATE_TAGS_BATCH_SIZE", 2)
    handler = _handler()
    _create_tags(handler).side_effect = [None, _error("AccessDenied"), None]

    result = tag_after_launch(handler, ["a", "b", "c", "d", "e"], "r-1")

    calls = [c.kwargs["Resources"] for c in _create_tags(handler).call_args_list]
    assert calls == [["a", "b"], ["c", "d"], ["e"]]
    assert result == {"resource_ids": ["c", "d"], "error": "AccessDenied"}


@pytest.mark.parametrize("mode", ["warn", "fail"])
def test_failure_never_raises_in_either_mode(mode):
    handler = _handler(mode)
    _create_tags(handler).side_effect = _error("UnauthorizedOperation")

    result = tag_after_launch(handler, ["i-1"], "r-1")

    assert result == {"resource_ids": ["i-1"], "error": "UnauthorizedOperation"}
    logged = cast(MagicMock, handler._logger).error if mode == "fail" else handler._logger.warning
    cast(MagicMock, logged).assert_called_once()


def test_missing_permission_fails_on_the_first_attempt():
    handler = _handler()
    _create_tags(handler).side_effect = _error("UnauthorizedOperation")
    with patch(SLEEP) as sleep:
        tag_after_launch(handler, ["i-1"], "r-1")
    assert _create_tags(handler).call_count == 1
    sleep.assert_not_called()


@pytest.mark.parametrize(
    "code", ["InvalidInstanceID.NotFound", "InvalidSpotInstanceRequestID.NotFound"]
)
def test_not_found_is_retried_until_the_id_is_visible(code):
    handler = _handler()
    _create_tags(handler).side_effect = [_error(code), None]
    with patch(SLEEP):
        assert tag_after_launch(handler, ["i-1"], "r-1") is None
    assert _create_tags(handler).call_count == 2


def test_persistent_not_found_is_bounded_and_recorded():
    handler = _handler()
    _create_tags(handler).side_effect = _error("InvalidInstanceID.NotFound")
    with patch(SLEEP) as sleep:
        result = tag_after_launch(handler, ["i-1"], "r-1")
    assert result == {"resource_ids": ["i-1"], "error": "InvalidInstanceID.NotFound"}
    attempts = _create_tags(handler).call_count
    assert attempts == sleep.call_count + 1
    assert attempts <= 3


def test_non_client_error_is_recorded_by_type():
    handler = _handler()
    _create_tags(handler).side_effect = RuntimeError("boom")
    result = tag_after_launch(handler, ["i-1"], "r-1")
    assert result is not None
    assert result["error"] == "RuntimeError"
