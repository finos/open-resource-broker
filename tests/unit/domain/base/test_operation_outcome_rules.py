"""Unit tests for the shared operation outcome decision rules."""

from __future__ import annotations

import ast
import asyncio
import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from orb.domain.base import operation_outcome_rules as rules
from orb.domain.base.exceptions import (
    DomainException,
    OperationNotSupportedError,
    ProviderNotReadyError,
    QuotaError,
    QuotaExceededError,
)
from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.operation_outcome_rules import (
    create_exception_failure,
    create_failure,
    create_outcome,
    decide_termination,
    decide_termination_exception,
    reconcile_ids,
    termination_outcome,
)


def _create(**kw: Any):
    args: dict[str, Any] = {
        "request_id": "req-1",
        "resource_ids": ["f-1"],
        "metadata": {},
        "data_provider_data": None,
        "routing_info": None,
    }
    args.update(kw)
    return create_outcome(**args)


@pytest.mark.unit
class TestCreateOutcome:
    def test_sync_is_completed(self):
        assert _create() == Completed(
            resource_ids=["f-1"], metadata={"capacity_constrained": False}
        )

    def test_async_polling_is_accepted(self):
        out = _create(metadata={"requires_async_polling": True})
        assert out == Accepted(
            request_id="req-1",
            pending_resource_ids=["f-1"],
            metadata={"requires_async_polling": True, "capacity_constrained": False},
        )

    def test_empty_resource_ids_still_completed(self):
        assert isinstance(_create(resource_ids=[]), Completed)

    def test_metadata_beats_data_provider_data_and_routing_beats_both(self):
        out = _create(
            metadata={"a": "meta", "b": "meta"},
            data_provider_data={"a": "data", "b": "data", "c": "data"},
            routing_info={"a": "route"},
        )
        assert out.metadata == {
            "a": "route",
            "b": "meta",
            "c": "data",
            "capacity_constrained": False,
        }

    def test_capacity_constrained_defaults_false_and_is_coerced(self):
        assert _create().metadata["capacity_constrained"] is False
        assert (
            _create(metadata={"capacity_constrained": 1}).metadata["capacity_constrained"] is True
        )

    @pytest.mark.parametrize("raw", ["text", ["x"], 5, None, {}])
    def test_non_dict_data_provider_data_is_ignored(self, raw):
        assert _create(data_provider_data=raw).metadata == {"capacity_constrained": False}

    def test_none_metadata_is_tolerated(self):
        assert _create(metadata=None).metadata == {"capacity_constrained": False}

    def test_inputs_are_not_mutated(self):
        meta = {"a": 1}
        _create(metadata=meta, routing_info={"b": 2})
        assert meta == {"a": 1}

    def test_metadata_is_json_safe(self):
        json.dumps(_create(metadata={"requires_async_polling": True, "n": [1]}).metadata)


@pytest.mark.unit
class TestCreateFailure:
    def test_carries_message(self):
        assert create_failure("no capacity") == Failed(error="no capacity", recoverable=False)

    @pytest.mark.parametrize("empty", [None, ""])
    def test_default_message(self, empty):
        assert create_failure(empty).error == "Provider returned failure"


def _decide(requested, success=False, error="e", metadata=None):
    return decide_termination(requested, success, error, metadata)


def _pd(**kw):
    return {"provider_data": kw}


@pytest.mark.unit
class TestDecideTermination:
    def test_success_marks_every_requested_id_verbatim(self):
        d = _decide(["i-1", "i-1", "i-2"], success=True)
        assert (d.success, d.partial) == (True, False)
        assert d.successful_ids == ["i-1", "i-1", "i-2"]
        assert d.failed_ids == []

    def test_nothing_reported_fails_everything(self):
        d = _decide(["i-1", "i-2"], metadata={})
        assert (d.success, d.partial) == (False, False)
        assert d.successful_ids == []
        assert d.failed_ids == ["i-1", "i-2"]
        assert d.assumed_all_failed is False

    def test_non_dict_metadata_is_tolerated(self):
        assert _decide(["i-1"], metadata=object()).failed_ids == ["i-1"]  # type: ignore[arg-type]

    def test_partial(self):
        d = _decide(
            ["a", "b"], metadata=_pd(successful_instance_ids=["a"], failed_instance_ids=["b"])
        )
        assert d.partial is True
        assert (d.successful_ids, d.failed_ids) == (["a"], ["b"])
        assert d.assumed_all_failed is False

    def test_only_failed_reported_infers_the_rest_succeeded(self):
        d = _decide(["a", "b", "c"], metadata=_pd(failed_instance_ids=["b"]))
        assert d.partial is True
        assert (d.successful_ids, d.failed_ids) == (["a", "c"], ["b"])

    def test_reported_all_ok_but_failure_is_trusted_as_failure(self):
        d = _decide(["a", "b"], metadata=_pd(successful_instance_ids=["a", "b"]))
        assert (d.success, d.partial) == (False, False)
        assert d.successful_ids == []
        assert d.failed_ids == ["a", "b"]
        assert d.assumed_all_failed is True

    def test_foreign_ids_are_reported_and_ignored(self):
        d = _decide(
            ["a", "b"],
            metadata=_pd(successful_instance_ids=["a", "zzz"], failed_instance_ids=["b", "yyy"]),
        )
        assert sorted(d.foreign_ids) == ["yyy", "zzz"]
        assert (d.successful_ids, d.failed_ids) == (["a"], ["b"])

    def test_only_foreign_failed_id_fails_everything(self):
        d = _decide(["a"], metadata=_pd(failed_instance_ids=["zzz"]))
        assert d.failed_ids == ["a"]
        assert d.successful_ids == []

    def test_all_failed_ids_are_deduplicated(self):
        assert _decide(["a", "a"], metadata={}).failed_ids == ["a"]

    def test_decision_is_frozen(self):
        with pytest.raises(AttributeError):
            _decide(["a"]).success = True  # type: ignore[misc]


@pytest.mark.unit
class TestDecideTerminationException:
    def test_every_requested_id_failed(self):
        d = decide_termination_exception(["a", "a", "b"])
        assert (d.success, d.partial) == (False, False)
        assert d.successful_ids == []
        assert d.failed_ids == ["a", "a", "b"]
        assert d.foreign_ids == []


@pytest.mark.unit
class TestTerminationOutcome:
    def test_success_is_accepted_with_the_terminating_ids(self):
        out = termination_outcome(
            decide_termination(["a", "b"], True, None, {}), "req-1", None, {"method": "x"}
        )
        assert out == Accepted(
            request_id="req-1", pending_resource_ids=["a", "b"], metadata={"method": "x"}
        )

    def test_failure_lists_succeeded_and_failed_ids(self):
        d = decide_termination(
            ["a", "b"],
            False,
            "partial",
            _pd(successful_instance_ids=["a"], failed_instance_ids=["b"]),
        )
        out = termination_outcome(d, "req-1", "partial", {})
        assert out == Failed(
            error="partial",
            recoverable=False,
            metadata={
                "successful_instance_ids": ["a"],
                "failed_instance_ids": ["b"],
                "partial": True,
            },
        )
        json.dumps(out.metadata)

    def test_failure_default_message(self):
        d = decide_termination_exception(["a"])
        assert termination_outcome(d, "req-1", None, {}).error == "Termination failed"  # type: ignore[union-attr]


def test_rules_never_name_a_terminal_machine_state():
    """Return success is Accepted: no code token in the rules says terminated/stopped."""
    tree = ast.parse(Path(rules.__file__).read_text())
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    banned = {"terminated", "stopped", "shutting-down"}
    used = {
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings
    }
    assert not used & banned


@pytest.mark.unit
class TestReconcileIds:
    def test_id_in_both_lists_is_failed_only(self):
        ok, failed = reconcile_ids(["a", "b"], ["a", "b"], ["b"])
        assert ok == ["a"]
        assert failed == ["b"]

    def test_foreign_ids_are_dropped(self):
        ok, failed = reconcile_ids(["a", "b"], ["a", "zzz"], ["b", "yyy"])
        assert ok == ["a"]
        assert failed == ["b"]

    def test_duplicates_are_collapsed_in_requested_order(self):
        ok, failed = reconcile_ids(["a", "b", "c"], ["c", "a", "a", "c"], None)
        assert ok == ["a", "c"]
        assert failed == ["b"]

    def test_failed_list_naming_only_foreign_ids_fails_everything(self):
        ok, failed = reconcile_ids(["a", "b"], None, ["foreign"])
        assert ok == []
        assert failed == ["a", "b"]

    def test_failed_list_with_requested_id_infers_remaining_succeeded(self):
        ok, failed = reconcile_ids(["a", "b", "c"], None, ["b", "foreign"])
        assert ok == ["a", "c"]
        assert failed == ["b"]

    def test_matching_is_exact(self):
        ok, failed = reconcile_ids(["i-ABC"], ["i-abc"], [])
        assert ok == []
        assert failed == ["i-ABC"]

    def test_unreported_requested_ids_are_failed(self):
        ok, failed = reconcile_ids(["a", "b", "c"], ["a"], ["b"])
        assert ok == ["a"]
        assert failed == ["b", "c"]


class TestCreateExceptionFailure:
    @pytest.mark.parametrize(
        ("exc", "error", "recoverable"),
        [
            (TimeoutError("x"), "Dispatch timed out", True),
            (asyncio.TimeoutError(), "Dispatch timed out", True),
            (
                ProviderNotReadyError("aws"),
                "Provider not ready: Provider 'aws' is not ready",
                True,
            ),
            (
                OperationNotSupportedError("aws", "create"),
                "Operation not supported: Provider 'aws' does not support operation 'create'",
                False,
            ),
            (QuotaError("vcpu limit"), "Quota exceeded: vcpu limit", False),
            (QuotaExceededError("fleet limit"), "Quota exceeded: fleet limit", False),
            (RuntimeError("kaput"), "Provisioning failed: kaput", False),
            (ValueError(), "Provisioning failed: ", False),
        ],
    )
    def test_mapping(self, exc, error, recoverable):
        assert create_exception_failure(exc) == Failed(error=error, recoverable=recoverable)

    @pytest.mark.parametrize(
        ("seconds", "text"), [(None, "Dispatch timed out"), (12.4, "Dispatch timed out after 12s")]
    )
    def test_timeout_text_uses_the_limit_only_when_given(self, seconds, text):
        assert create_exception_failure(TimeoutError(), seconds).error == text

    def test_metadata_is_kept_and_copied(self):
        meta = {"resource_ids": ["f-1"]}
        failure = create_exception_failure(RuntimeError("x"), metadata=meta)
        assert failure.metadata == meta
        assert failure.metadata is not meta

    def test_the_rule_does_not_import_application_layer_types(self):
        assert "CircuitBreakerOpenError" not in Path(rules.__file__).read_text()


_PROVIDER_EXCEPTION_MODULES = [
    "orb.domain.machine.exceptions",
    "orb.domain.request.exceptions",
    "orb.domain.template.exceptions",
    "orb.domain.exceptions.image_resolution_error",
    "orb.providers.base.exceptions",
    "orb.providers.aws.exceptions",
    "orb.providers.azure.exceptions",
    "orb.providers.gcp.exceptions",
    "orb.providers.k8s.exceptions",
]


def _domain_exception_classes() -> list[type[DomainException]]:
    for module in _PROVIDER_EXCEPTION_MODULES:
        try:
            importlib.import_module(module)
        except ImportError:
            continue  # optional provider extra not installed
    found: dict[type, None] = {}
    stack: list[type] = [DomainException]
    while stack:
        for sub in stack.pop().__subclasses__():
            if sub not in found:
                found[sub] = None
                stack.append(sub)
    return list(found)


class TestExceptionTextGuard:
    """The rule reads ``e.message`` for not-ready and unsupported, and ``f"{e}"`` otherwise.

    Both orchestrator and strategy used these forms before the rule existed; they stay
    interchangeable only while no DomainException subclass overrides ``__str__``.
    """

    def test_no_domain_exception_subclass_overrides_str(self):
        classes = _domain_exception_classes()
        assert QuotaExceededError in classes
        overriding = [c.__qualname__ for c in classes if c.__str__ is not BaseException.__str__]
        assert overriding == []

    @pytest.mark.parametrize(
        "exc",
        [ProviderNotReadyError("aws", "create"), OperationNotSupportedError("aws", "create")],
    )
    def test_str_equals_message(self, exc):
        assert str(exc) == exc.message


@pytest.mark.unit
class TestCreateFailureMetadata:
    def test_metadata_is_carried_and_copied(self):
        meta = {"k": 1}
        out = create_failure("x", meta)
        assert out.metadata == {"k": 1}
        assert out.metadata is not meta

    def test_metadata_defaults_to_empty(self):
        assert create_failure("x").metadata == {}


@pytest.mark.unit
class TestCancelOutcome:
    def test_success_is_accepted_with_the_resource_pending(self):
        out = rules.cancel_outcome("f-1", "req-1", "success", "m", {"k": 1})
        assert out == Accepted(request_id="req-1", pending_resource_ids=["f-1"], metadata={"k": 1})

    @pytest.mark.parametrize("status", ["error", "weird", "", None, 1, True])
    def test_every_other_status_fails(self, status):
        out = rules.cancel_outcome("f-1", "req-1", status, "denied", {"k": 1})
        assert out == Failed(error="denied", recoverable=False, metadata={"k": 1})

    @pytest.mark.parametrize("message", ["", None, 5, ["x"]])
    def test_fallback_error_text(self, message):
        assert rules.cancel_outcome("f", "r", "error", message, None).error == "Cancel failed"


@pytest.mark.unit
class TestReleaseOutcome:
    def test_ids_are_pending_and_the_caller_request_id_is_kept(self):
        assert rules.release_outcome(["i-1", "i-2"], "req-1") == Accepted(
            request_id="req-1", pending_resource_ids=["i-1", "i-2"], metadata={}
        )

    def test_empty_request_id_is_allowed(self):
        assert rules.release_outcome(["i-1"], "").request_id == ""  # type: ignore[union-attr]

    def test_nothing_to_release_is_completed(self):
        assert rules.release_outcome([], "req-1") == Completed(resource_ids=[])


@pytest.mark.unit
class TestStatusOutcome:
    @staticmethod
    def _f(state, message="msg", final=False):
        from orb.domain.base.provider_fulfilment import ProviderFulfilment

        return ProviderFulfilment(state=state, message=message, final=final)

    def test_fulfilled_is_completed_with_the_resource_ids(self):
        out = rules.status_outcome("r", ["fleet-1"], self._f("fulfilled"), {"k": 1})
        assert out == Completed(resource_ids=["fleet-1"], metadata={"k": 1})

    def test_fulfilled_with_no_resource_ids(self):
        assert rules.status_outcome("r", [], self._f("fulfilled"), None) == Completed()

    @pytest.mark.parametrize(
        "state,final", [("in_progress", False), ("partial", False), ("partial", True)]
    )
    def test_unfinished_states_are_accepted(self, state, final):
        out = rules.status_outcome("req-1", ["fleet-1"], self._f(state, final=final), None)
        assert out == Accepted(request_id="req-1", pending_resource_ids=["fleet-1"])

    def test_failed_carries_the_message(self):
        out = rules.status_outcome("r", ["f"], self._f("failed", "no capacity"), None)
        assert out == Failed(error="no capacity", recoverable=False)

    def test_failed_with_empty_message_uses_the_fallback(self):
        out = rules.status_outcome("r", ["f"], self._f("failed", ""), None)
        assert (
            out.error == rules.STATUS_FAILED_FALLBACK == "Provider reported the request as failed"
        )  # type: ignore[union-attr]

    def test_inputs_are_not_aliased(self):
        ids = ["f"]
        out = rules.status_outcome("r", ids, self._f("fulfilled"), None)
        assert out.resource_ids == ids and out.resource_ids is not ids  # type: ignore[union-attr]
