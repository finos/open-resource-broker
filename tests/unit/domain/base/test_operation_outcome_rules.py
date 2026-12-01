"""Unit tests for the shared operation outcome decision rules."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

from orb.domain.base import operation_outcome_rules as rules
from orb.domain.base.operation_outcome import Accepted, Completed, Failed
from orb.domain.base.operation_outcome_rules import (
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
