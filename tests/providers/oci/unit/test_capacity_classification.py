"""An exact "Out of host capacity" 500 is a capacity failure; nothing else widens."""

import json
import logging
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from orb.providers.oci.cli_client import OCICommandError, run_oci, service_error_details
from orb.providers.oci.handlers.oci_compute_handler import OCIComputeHandler
from tests.providers.oci.unit.test_command_execution import make_operation

CAPTURED = json.loads((Path(__file__).parent / "fixtures" / "host_capacity_500.json").read_text())
MESSAGE = CAPTURED["data"]["message"]


def _raw(status: int, data) -> subprocess.CompletedProcess:
    body = {"status": f"{status} Error", "data": data}
    return subprocess.CompletedProcess([], 0, json.dumps(body))


def _stderr(**fields) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], 1, "", "ServiceError:\n" + json.dumps(fields))


def _raw_error(status: int, data) -> OCICommandError:
    runner = MagicMock(return_value=_raw(status, data))
    with pytest.raises(OCICommandError) as error:
        run_oci(["raw-request"], region="us-phoenix-1", runner=runner)
    return error.value


def _stderr_error(**fields) -> OCICommandError:
    runner = MagicMock(return_value=_stderr(**fields))
    with pytest.raises(OCICommandError) as error:
        run_oci(["compute", "instance", "get"], region="us-phoenix-1", runner=runner)
    return error.value


def test_captured_response_on_raw_path_sets_flag_and_stays_ambiguous():
    err = _raw_error(500, CAPTURED["data"])
    assert err.message_capacity is True
    assert err.ambiguous is True
    assert err.code == "InternalError"


def test_captured_response_on_stderr_path_sets_flag():
    err = _stderr_error(**CAPTURED["data"], status=500)
    assert err.message_capacity is True
    assert err.ambiguous is True


@pytest.mark.parametrize("status", [400, 502])
def test_raw_path_flag_needs_outer_status_500(status):
    assert _raw_error(status, CAPTURED["data"]).message_capacity is False


@pytest.mark.parametrize("status", [None, 400, 502])
def test_stderr_path_flag_needs_status_500(status):
    fields = {**CAPTURED["data"], **({} if status is None else {"status": status})}
    assert _stderr_error(**fields).message_capacity is False


@pytest.mark.parametrize("message", [123, ["Out of host capacity"], {"a": 1}, None, "x" * 201])
def test_non_matching_message_values_do_not_set_flag(message):
    assert _raw_error(500, {"code": "InternalError", "message": message}).message_capacity is False
    assert (
        _stderr_error(code="InternalError", message=message, status=500).message_capacity is False
    )


def test_missing_message_and_other_message_do_not_set_flag():
    assert _raw_error(500, {"code": "InternalError"}).message_capacity is False
    other = {"code": "InternalError", "message": "Internal error"}
    assert _raw_error(500, other).message_capacity is False


def test_timeout_does_not_set_flag():
    runner = MagicMock(side_effect=subprocess.TimeoutExpired("oci", 120))
    with pytest.raises(OCICommandError) as error:
        run_oci(["raw-request"], region="us-phoenix-1", runner=runner)
    assert error.value.message_capacity is False


@pytest.mark.parametrize("data", ["Out of host capacity.", None, ["Out of host capacity."]])
def test_non_dict_body_returns_false_without_raising(data):
    assert service_error_details(json.dumps(data), status=500) == (None, None, False)
    assert _raw_error(500, data).message_capacity is False


def test_bad_json_returns_false():
    assert service_error_details("not json") == (None, None, False)


def test_message_text_never_reaches_error_text_or_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        errors = [_raw_error(500, CAPTURED["data"]), _stderr_error(**CAPTURED["data"], status=500)]
    for err in errors:
        assert MESSAGE not in str(err)
        assert MESSAGE not in repr(err)
    assert MESSAGE not in caplog.text


def _handler(first: subprocess.CompletedProcess):
    ok = subprocess.CompletedProcess(
        [], 0, '{"status":"200 OK","data":{"id":"inst","lifecycleState":"PROVISIONING"}}'
    )
    launches = [first, ok]
    calls: list[str] = []

    def runner(cmd, **kwargs):
        calls.append(cmd[1])
        if cmd[1] == "raw-request":
            return launches.pop(0)
        return subprocess.CompletedProcess(cmd, 0, '{"data": []}')  # reconcile search

    return OCIComputeHandler(MagicMock(), "us-phoenix-1", run_command=runner), calls


def _operation():
    operation = make_operation()
    operation.parameters.update(capacity_type="preemptible", fallback_to_ondemand=True)
    return operation


@pytest.mark.asyncio
async def test_handler_reconciles_then_falls_back_to_ondemand(monkeypatch):
    monkeypatch.setattr("orb.providers.oci.handlers.oci_compute_handler.time.sleep", lambda _: None)
    handler, calls = _handler(_raw(500, CAPTURED["data"]))
    result = await handler.create_instances(_operation())
    assert result.success, result.error_message
    first_search = next(i for i, name in enumerate(calls) if name != "raw-request")
    assert calls[0] == "raw-request" and calls.count("raw-request") == 2
    assert first_search < len(calls) - 1  # a search ran before the on-demand launch
    assert result.data["instance_ids"] == ["inst"]


@pytest.mark.asyncio
async def test_other_500_still_reconciles_and_does_not_fall_back(monkeypatch):
    monkeypatch.setattr("orb.providers.oci.handlers.oci_compute_handler.time.sleep", lambda _: None)
    handler, calls = _handler(_raw(500, {"code": "InternalError", "message": "boom"}))
    result = await handler.create_instances(_operation())
    assert not result.success
    assert calls.count("raw-request") == 1
    assert any(name != "raw-request" for name in calls)
