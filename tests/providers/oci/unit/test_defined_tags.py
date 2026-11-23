"""OCI namespaced tag validation, ownership boundaries and wire behavior."""

from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from orb.providers.oci.configuration.template_extension import OCITemplateExtensionConfig
from orb.providers.oci.handlers.oci_compute_handler import OCIComputeHandler
from orb.providers.oci.mapping.template_mapper import OCITemplateMapper


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"Namespace": []},
        {"Namespace": "BadValue"},
        {1: {"Key": "Value"}},
        {"Namespace": {b"Key": "Value"}},
        {"Namespace": {"Key": {1: True}}},
        {"Namespace": {"Key": [float("nan")]}},
        {"Namespace": {"Key": object()}},
    ],
)
def test_invalid_tag_structure_rejected_by_model_and_raw_launch(bad):
    data = {"definedTags": bad}
    with pytest.raises(ValidationError):
        OCITemplateExtensionConfig.model_validate(data)
    with pytest.raises(ValidationError):
        OCITemplateMapper.build_launch_payload(data, "worker")


def test_each_worker_owns_an_independent_tree_of_json_values():
    tags = {"MixedCase": {"TagKey": ["abc", None, 4, 7.5, False, {"NestedKey": True}]}}
    row = {"provider_config": {"definedTags": tags}, "tags": {"owner": "run"}}
    original = deepcopy(row)
    first = OCITemplateMapper.build_launch_payload(row, "worker-1")
    second = OCITemplateMapper.build_launch_payload(row, "worker-2")
    assert first["defined_tags"] == second["defined_tags"] == tags
    first["defined_tags"]["MixedCase"]["TagKey"][-1]["NestedKey"] = False
    assert second["defined_tags"] == tags
    assert row == original


@pytest.mark.parametrize("physical_tag", [None, "other-request"])
def test_defined_marker_does_not_grant_ownership(monkeypatch, physical_tag):
    monkeypatch.setattr("orb.providers.oci.handlers.oci_compute_handler.time.sleep", lambda _: None)
    handler = OCIComputeHandler(MagicMock(), "us-phoenix-1", run_command=MagicMock())
    instance = {
        "id": "foreign",
        "display-name": "same-name",
        "freeform-tags": {"orb_launch_id": physical_tag},
        "defined-tags": {"Namespace": {"orb_launch_id": "expected-token"}},
    }
    handler._run_oci = MagicMock(return_value={"data": [instance]})
    request = {"compartment_id": "c", "display_name": "same-name", "retry_token": "expected-token"}
    assert handler._reconcile_launch(request) is None
    instance["freeform-tags"]["orb_launch_id"] = "expected-token"
    assert handler._reconcile_launch(request) == {"data": instance}
