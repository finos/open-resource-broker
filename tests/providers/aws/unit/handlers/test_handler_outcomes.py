"""AWS handler operations return typed outcomes built only through the outcome rules."""

import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.provider_fulfilment import CheckHostsStatusResult, ProviderFulfilment
from orb.providers.aws.infrastructure.handlers.base_handler import AWSHandler
from orb.providers.aws.infrastructure.handlers.shared import (
    handler_outcomes,
    outcome_template_mixin,
)
from orb.providers.aws.infrastructure.handlers.shared.handler_outcomes import (
    HANDLER_RESULT_KEY,
    acquire_outcome,
    cancel_outcome_from_dict,
    handler_result_of,
    status_outcome_for,
)

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[5]
HANDLERS_DIR = ROOT / "src/orb/providers/aws/infrastructure/handlers"
ADAPTER = HANDLERS_DIR.parent / "adapters/aws_provisioning_adapter.py"
PUBLIC = ("acquire_hosts", "release_hosts", "cancel_resource", "cancel_resource_with_members")
PUBLIC_ALL = (*PUBLIC, "check_hosts_status")


class _Handler(AWSHandler):
    """Concrete handler returning whatever the test sets."""

    acquire_raw: Any = None
    status_raw: Any = None
    cancel_raw: Any = None

    def _validate_prerequisites(self, template):
        pass

    def _acquire_hosts_internal(self, request, aws_template):
        return self.acquire_raw

    def _check_hosts_status_internal(self, request):
        return self.status_raw

    def _release_hosts_internal(self, machine_ids, resource_mapping=None, request_id=""):
        self.released = (machine_ids, resource_mapping, request_id)

    def _cancel_resource_internal(self, resource_id, request_id):
        return self.cancel_raw

    @classmethod
    def get_example_templates(cls):
        return []


def _handler() -> _Handler:
    return _Handler(
        aws_client=MagicMock(),
        logger=MagicMock(),
        aws_ops=MagicMock(),
        launch_template_manager=MagicMock(),
        config_port=None,
    )


def _request(resource_ids=("fleet-1",)):
    return SimpleNamespace(request_id="req-1", resource_ids=list(resource_ids))


def _fulfilment(state="fulfilled", message="ok", final=False):
    return ProviderFulfilment(state=state, message=message, final=final)


class TestAcquire:
    def test_sync_success_is_completed_and_round_trips_by_identity(self):
        raw = {"success": True, "resource_ids": ["i-1"], "instances": [{"a": 1}]}
        out = acquire_outcome("req-1", raw)
        assert isinstance(out, Completed) and out.resource_ids == ["i-1"]
        assert handler_result_of(out) is raw

    def test_async_polling_is_accepted(self):
        raw = {"resource_ids": ["f-1"], "provider_data": {"requires_async_polling": True}}
        out = acquire_outcome("req-1", raw)
        assert out == Accepted(
            request_id="req-1",
            pending_resource_ids=["f-1"],
            metadata=out.metadata,  # type: ignore[union-attr]
        )
        assert handler_result_of(out) is raw

    def test_capacity_constrained_is_read_from_provider_data(self):
        raw = {"resource_ids": ["f-1"], "provider_data": {"capacity_constrained": True}}
        assert acquire_outcome("r", raw).metadata["capacity_constrained"] is True  # type: ignore[union-attr]

    @pytest.mark.parametrize(
        "raw,error",
        [
            ({"success": False, "error_message": "boom"}, "boom"),
            ({"success": False, "error_message": ""}, "Provider returned failure"),
            ({"success": False, "error_message": None}, "Provider returned failure"),
            ({"success": False}, "Provider returned failure"),
        ],
    )
    def test_failure_dict_is_failed_and_keeps_the_dict(self, raw, error):
        out = acquire_outcome("req-1", raw)
        assert isinstance(out, Failed) and out.error == error
        assert handler_result_of(out) is raw

    def test_provider_data_cannot_overwrite_the_reserved_key(self):
        raw = {
            "resource_ids": ["i-1"],
            "provider_data": {
                HANDLER_RESULT_KEY: "evil",
                "instances": ["x"],
                "resource_ids": ["y"],
                "capacity_constrained": "yes",
                "requires_async_polling": False,
            },
        }
        out = acquire_outcome("req-1", raw)
        assert handler_result_of(out) is raw
        assert out.metadata["capacity_constrained"] is True  # type: ignore[union-attr]

    def test_wrapper_validates_then_wraps_once(self):
        handler = _handler()
        handler.acquire_raw = {"success": True, "resource_ids": ["i-1"]}
        with (
            patch.object(outcome_template_mixin, "acquire_outcome", wraps=acquire_outcome) as spy,
            patch.object(handler, "_validate_prerequisites") as validate,
        ):
            out = handler.acquire_hosts(_request(), MagicMock())
        validate.assert_called_once()
        assert spy.call_count == 1
        assert handler_result_of(out) is handler.acquire_raw


class TestCancel:
    @pytest.mark.parametrize(
        "raw,cls",
        [
            ({"status": "success", "message": "m"}, Accepted),
            ({"status": "success", "already_gone": True, "message": "m"}, Accepted),
            ({"status": "success", "already_gone": "yes"}, Accepted),
            ({"status": "error", "message": "denied"}, Failed),
            ({"status": "error", "message": ""}, Failed),
            ({"message": "no status"}, Failed),
            ({"status": "weird"}, Failed),
            ({"status": "error", "message": None}, Failed),
            (None, Failed),
            ("text", Failed),
            (["x"], Failed),
        ],
    )
    def test_rows(self, raw, cls):
        out = cancel_outcome_from_dict("f-1", "req-1", raw)
        assert isinstance(out, cls)
        assert handler_result_of(out) is raw

    def test_failed_error_text(self):
        assert (
            cancel_outcome_from_dict("f", "r", {"status": "error", "message": "denied"}).error
            == "denied"
        )  # type: ignore[union-attr]
        assert (
            cancel_outcome_from_dict("f", "r", {"status": "error", "message": ""}).error
            == "Cancel failed"
        )  # type: ignore[union-attr]
        assert cancel_outcome_from_dict("f", "r", None).error == "Cancel failed"  # type: ignore[union-attr]

    @pytest.mark.parametrize("name", ["cancel_resource", "cancel_resource_with_members"])
    def test_wrappers_wrap_exactly_once(self, name):
        handler = _handler()
        handler.cancel_raw = {"status": "success", "message": "m"}
        args = ("f-1", "req-1") + (([],) if name.endswith("members") else ())
        with patch.object(
            outcome_template_mixin, "cancel_outcome_from_dict", wraps=cancel_outcome_from_dict
        ) as spy:
            out = getattr(handler, name)(*args)
        assert spy.call_count == 1
        raw = handler_result_of(out)
        assert isinstance(raw, dict) and raw is handler.cancel_raw


class TestStatus:
    def test_round_trip_keeps_the_result_and_the_fulfilment(self):
        result = CheckHostsStatusResult(instances=[{"i": 1}], fulfilment=_fulfilment("in_progress"))
        out = status_outcome_for(_request(), result)
        assert out == Accepted(
            request_id="req-1", pending_resource_ids=["fleet-1"], metadata=out.metadata
        )  # type: ignore[union-attr]
        assert handler_result_of(out) is result
        assert handler_outcomes.status_payload(out) == (result.instances, result.fulfilment)
        assert handler_outcomes.status_payload(out)[1] is result.fulfilment

    def test_failed_verdict_is_a_failed_outcome_but_keeps_the_result(self):
        result = CheckHostsStatusResult(instances=[], fulfilment=_fulfilment("failed", "dead"))
        out = status_outcome_for(_request(), result)
        assert isinstance(out, Failed) and out.error == "dead"
        assert handler_result_of(out) is result

    def test_wrapper(self):
        handler = _handler()
        handler.status_raw = CheckHostsStatusResult(instances=[], fulfilment=_fulfilment())
        out = handler.check_hosts_status(_request())
        assert isinstance(out, Completed) and out.resource_ids == ["fleet-1"]
        assert handler_result_of(out) is handler.status_raw


class TestRelease:
    def test_ids_are_pending_and_nothing_is_attached(self):
        handler = _handler()
        out = handler.release_hosts(["i-1", "i-2"], {"i-1": ("a", 1)}, request_id="req-9")
        assert out == Accepted(request_id="req-9", pending_resource_ids=["i-1", "i-2"])
        assert handler.released == (["i-1", "i-2"], {"i-1": ("a", 1)}, "req-9")
        assert HANDLER_RESULT_KEY not in out.metadata  # type: ignore[union-attr]

    def test_empty_ids_are_completed(self):
        assert _handler().release_hosts([]) == Completed(resource_ids=[])

    def test_default_request_id_is_empty(self):
        assert _handler().release_hosts(["i-1"]).request_id == ""  # type: ignore[union-attr]


class TestHandlerResultOf:
    @pytest.mark.parametrize("bad", [None, {}, "x", MagicMock(), SimpleNamespace(metadata={})])
    def test_non_outcome_raises_type_error(self, bad):
        with pytest.raises(TypeError, match="expected an operation outcome"):
            handler_result_of(bad)

    @pytest.mark.parametrize("out", [Completed(), Accepted("r"), Failed("e")])
    def test_outcome_without_the_key_raises_type_error(self, out):
        with pytest.raises(TypeError, match="no handler result"):
            handler_result_of(out)

    def test_release_outcome_is_rejected(self):
        with pytest.raises(TypeError):
            handler_result_of(_handler().release_hosts(["i-1"]))


class TestStructure:
    """The union is built only in the rules, and only the mixin defines the public methods."""

    def test_no_union_constructor_in_handlers_mixin_or_adapter(self):
        files = [*HANDLERS_DIR.rglob("*.py"), ADAPTER]
        offenders = []
        for f in files:
            for node in ast.walk(ast.parse(f.read_text())):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"Completed", "Accepted", "Failed"}
                ):
                    offenders.append(f"{f}:{node.lineno}")
        assert offenders == []

    def test_no_self_call_of_a_public_wrapper_in_handlers(self):
        offenders = []
        for f in HANDLERS_DIR.rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text())):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in PUBLIC_ALL
                    and (
                        (isinstance(node.func.value, ast.Name) and node.func.value.id == "self")
                        or (
                            isinstance(node.func.value, ast.Call)
                            and isinstance(node.func.value.func, ast.Name)
                            and node.func.value.func.id == "super"
                        )
                    )
                ):
                    offenders.append(f"{f}:{node.lineno}")
        assert offenders == []

    def test_public_methods_are_defined_only_in_the_mixin_and_return_outcomes(self):
        mixin = HANDLERS_DIR / "shared/outcome_template_mixin.py"
        for f in HANDLERS_DIR.rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text())):
                if isinstance(node, ast.FunctionDef) and node.name in PUBLIC_ALL:
                    assert f == mixin, f"{f}:{node.lineno} defines {node.name}"
                    assert ast.unparse(node.returns) == "OperationOutcome"

    def test_mixin_does_not_postpone_annotations(self):
        tree = ast.parse((HANDLERS_DIR / "shared/outcome_template_mixin.py").read_text())
        assert not any(
            isinstance(n, ast.ImportFrom) and n.module == "__future__" for n in tree.body
        )
