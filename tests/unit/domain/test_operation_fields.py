"""Typed Operation fields and their ``parameters`` compatibility mirror."""

import copy
import dataclasses
import logging

import pytest

from orb.domain.base import operation_fields as fields
from orb.domain.base.operations import Operation, OperationType
from orb.providers.oci.handlers.oci_template_row import template_row
from orb.providers.oci.mapping import OCITemplateMapper

CREATE = OperationType.CREATE_INSTANCES
TERMINATE = OperationType.TERMINATE_INSTANCES
STATUS = OperationType.GET_INSTANCE_STATUS

SAMPLES = {
    "instance_ids": ["i-1"],
    "resource_ids": ["r-1"],
    "machine_ids": ["m-1"],
    "resource_id": "r-1",
    "resource_mapping": {"i-1": ("r-1", 1)},
    "machine_coordinates": {"i-1": {"provider_api": "ASG"}},
    "machine": object(),
    "provider_api": "ASG",
    "template_id": "t-1",
    "count": 3,
    "requested_count": 4,
    "request_metadata": {"a": 1},
    "instance_tags": {"i-1": {"k": "v"}},
    "image_specifications": [{"x": 1}],
    "provider_data": {"namespace": "ns"},
    "force_cleanup": True,
    "visibility_probe": True,
    "deallocate": False,
    "template_config": {"image_id": "ami"},
    "request_id": "req-1",
    "region": "us-east-1",
    "zone": "z",
    "zones": ["z"],
    "source_image_family": "fam",
    "source_image_project": "proj",
    "tag_resources": True,
    "range": "6h",
    "window_seconds": 21600,
    "period_seconds": 300,
    "dry_run": False,
    "force": False,
    "min_age_hours": 0,
}


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_dict_value_folds_into_typed_field_and_stays_mirrored(name):
    operation = Operation(STATUS, {name: SAMPLES[name]})
    assert getattr(operation, name) == SAMPLES[name]
    assert operation.parameters[name] == SAMPLES[name]


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_typed_value_is_mirrored_into_parameters(name):
    operation = Operation(STATUS, **{name: SAMPLES[name]})
    assert operation.parameters == {name: SAMPLES[name]}


def test_every_typed_field_has_a_sample():
    assert set(SAMPLES) | {"origin_request_id"} == set(fields.TYPED_FIELDS)


def test_typed_value_wins_over_conflicting_parameter():
    operation = Operation(STATUS, {"count": 1}, count=2)
    assert operation.count == 2
    assert operation.parameters["count"] == 2


def test_wrong_typed_value_is_kept_untouched_without_logging(caplog):
    with caplog.at_level(logging.DEBUG):
        operation = Operation(STATUS, {"count": "three", "instance_ids": "i-1"})
    assert operation.count == "three"
    assert operation.instance_ids == "i-1"
    assert not caplog.records


def test_parameters_without_typed_keys_gain_no_entries():
    operation = Operation(CREATE, {"dry_run": True})
    assert operation.parameters == {"dry_run": True}
    assert Operation(CREATE).parameters == {}


def test_explicit_none_counts_as_unset():
    operation = Operation(STATUS, {"count": None, "deallocate": None, "instance_ids": None})
    assert operation.count is None
    assert operation.instance_ids is None
    assert operation.deallocate is None


def test_zero_count_is_kept():
    assert Operation(CREATE, count=0).count == 0
    assert Operation(CREATE, {"count": 0}).count == 0


def test_parameters_stay_the_second_positional_argument():
    operation = Operation(STATUS, {"instance_ids": ["i-1"]}, {"k": "v"})
    assert operation.context == {"k": "v"}
    assert operation.instance_ids == ["i-1"]


def test_template_config_is_mirrored_by_reference():
    row = {"image_id": "ami"}
    assert Operation(CREATE, template_config=row).parameters["template_config"] is row


def test_parameter_writes_reach_the_typed_fields():
    operation = Operation(STATUS, instance_ids=["i-1"])
    operation.parameters["deallocate"] = False
    assert operation.deallocate is False
    operation.parameters.update(count=2, region="r")
    assert (operation.count, operation.region) == (2, "r")
    popped = operation.parameters.pop("instance_ids")
    assert popped == ["i-1"]
    assert operation.instance_ids is None
    del operation.parameters["count"]
    assert operation.count is None
    operation.parameters.setdefault("zone", "z")
    assert operation.zone == "z"
    operation.parameters.clear()
    assert operation.region is None and operation.zone is None and operation.deallocate is None


def test_free_form_parameter_writes_do_not_touch_typed_fields():
    operation = Operation(STATUS)
    operation.parameters["anything"] = 1
    assert operation.parameters == {"anything": 1}


def test_typed_field_assignment_updates_the_mirror():
    operation = Operation(STATUS, instance_ids=["i-1"])
    operation.instance_ids = ["i-2"]
    assert operation.parameters["instance_ids"] == ["i-2"]
    operation.instance_ids = None
    assert "instance_ids" not in operation.parameters


def test_assigning_a_new_parameters_dict_replaces_typed_values():
    operation = Operation(STATUS, instance_ids=["i-1"], count=2)
    operation.parameters = {"machine_ids": ["m-1"]}
    assert operation.instance_ids is None and operation.count is None
    assert operation.machine_ids == ["m-1"]
    assert operation.parameters == {"machine_ids": ["m-1"]}


def test_replace_new_typed_value_wins_and_rewrites_the_mirror():
    operation = Operation(STATUS, {"instance_ids": ["a"], "dry_run": True})
    changed = dataclasses.replace(operation, instance_ids=["b"])
    assert changed.instance_ids == ["b"]
    assert changed.parameters == {"instance_ids": ["b"], "dry_run": True}
    assert operation.instance_ids == ["a"]


def test_replace_with_new_parameters_keeps_old_typed_values_on_conflict():
    operation = Operation(STATUS, instance_ids=["a"])
    changed = dataclasses.replace(operation, parameters={"instance_ids": ["z"], "count": 5})
    assert changed.instance_ids == ["a"]
    assert changed.count == 5


def test_copy_and_deepcopy_rebuild_the_mirror():
    operation = Operation(STATUS, {"x": 1}, instance_ids=["a"], template_config={"k": [1]})
    for clone in (copy.copy(operation), copy.deepcopy(operation)):
        assert clone == operation
        clone.parameters["count"] = 9
        assert clone.count == 9 and operation.count is None
    deep = copy.deepcopy(operation)
    assert deep.template_config is deep.parameters["template_config"]
    assert deep.template_config is not operation.template_config


def test_pickle_round_trip_keeps_values():
    import pickle

    operation = Operation(STATUS, {"x": 1}, instance_ids=["a"])
    loaded = pickle.loads(pickle.dumps(operation))
    assert loaded.instance_ids == ["a"] and loaded.parameters == operation.parameters


def test_terminate_legacy_request_id_is_the_origin_request_id():
    operation = Operation(TERMINATE, {"request_id": "origin"})
    assert operation.origin_request_id == "origin"
    assert operation.request_id is None
    assert operation.parameters["request_id"] == "origin"


def test_terminate_origin_and_return_request_are_distinct():
    operation = Operation(TERMINATE, origin_request_id="origin")
    assert operation.parameters == {"request_id": "origin"}
    operation.parameters["request_id"] = "other"
    assert operation.origin_request_id == "other"


def test_non_terminate_request_id_is_not_an_origin():
    operation = Operation(CREATE, {"request_id": "req"})
    assert operation.request_id == "req"
    assert operation.origin_request_id is None


def test_empty_origin_request_id_is_kept():
    operation = Operation(TERMINATE, origin_request_id="")
    assert operation.origin_request_id == ""
    assert operation.parameters == {"request_id": ""}


def test_typed_values_lists_only_set_fields():
    operation = Operation(STATUS, {"x": 1}, count=0, deallocate=False)
    assert operation.typed_values() == {"count": 0, "deallocate": False}


@pytest.mark.parametrize(
    "sample",
    [
        {"dry_run": True, "force": False, "min_age_hours": 0},
        {"dry_run": False, "force": True, "min_age_hours": 24},
    ],
)
def test_sweep_fields_agree_between_kwargs_and_dict(sample):
    sweep = OperationType.CLEANUP_ORPHANED_RESOURCES
    from_kwargs = Operation(sweep, **sample)
    from_dict = Operation(sweep, dict(sample))
    assert from_kwargs.typed_values() == from_dict.typed_values() == sample
    assert from_kwargs.parameters == from_dict.parameters == sample


def test_sweep_fields_do_not_touch_context():
    assert Operation(CREATE, dry_run=True).context is None


def test_parameter_keys_lists_names_including_unset_and_unknown_keys():
    operation = Operation(STATUS, {"dry_run": None, "extra": 1}, count=2)
    assert operation.parameter_keys() == frozenset({"dry_run", "extra", "count"})
    assert operation.dry_run is None


def test_oci_raw_template_drops_sweep_keys():
    operation = Operation(CREATE, {"dry_run": True, "force": True, "min_age_hours": 1, "x": 1})
    assert operation.raw_template == {"x": 1}


class TestRawTemplate:
    FLAT = {
        "template_id": "t",
        "image_id": "image",
        "instance_type": "VM.Standard.E5.Flex",
        "subnet_ids": ["subnet"],
        "compartment_id": "compartment",
        "availability_domain": "AD-1",
    }

    def test_only_create_and_validate_expose_a_raw_template(self):
        assert Operation(STATUS, dict(self.FLAT)).raw_template is None
        assert Operation(CREATE, dict(self.FLAT)).raw_template is not None
        assert Operation(CREATE, instance_ids=["i"]).raw_template is None

    def test_typed_only_keys_are_left_out(self):
        operation = Operation(CREATE, {**self.FLAT, "count": 2, "instance_ids": ["i"]})
        assert operation.raw_template == self.FLAT

    def test_free_form_keys_added_after_construction_are_seen(self):
        operation = Operation(CREATE, dict(self.FLAT))
        operation.parameters["capacity_type"] = "preemptible"
        assert operation.raw_template["capacity_type"] == "preemptible"

    def test_flat_validate_row_reports_the_same_missing_fields(self):
        flat = {"template_id": "t", "image_id": "image"}
        expected = OCITemplateMapper.validate_required_fields(flat)
        assert expected
        row = template_row(Operation(OperationType.VALIDATE_TEMPLATE, dict(flat)), merge=False)
        assert OCITemplateMapper.validate_required_fields(row) == expected

    def test_validate_resolves_aliases_in_the_old_order(self):
        for alias in ("template_data", "template", "configuration"):
            operation = Operation(OperationType.VALIDATE_TEMPLATE, {alias: {"image_id": "i"}})
            assert template_row(operation, merge=False) == {"image_id": "i"}
        both = Operation(
            OperationType.VALIDATE_TEMPLATE,
            {"template_data": {"a": 1}, "template_config": {"b": 2}},
        )
        assert template_row(both, merge=False) == {"b": 2}

    @pytest.mark.parametrize(
        "build",
        [
            lambda row, extra: Operation(CREATE, {**row, **extra}),
            lambda row, extra: Operation(CREATE, {"template_config": row, **extra}),
            lambda row, extra: Operation(CREATE, template_config=row, **extra),
        ],
        ids=["flat", "nested", "typed"],
    )
    def test_create_launch_payload_is_unchanged(self, build):
        row = dict(self.FLAT)
        extra = {"count": 2, "request_id": "req", "request_metadata": {"a": 1}}
        merged = template_row(build(row, extra), merge=True)
        legacy = {**row, **extra}
        assert OCITemplateMapper.build_launch_payload(
            merged, display_name="x"
        ) == OCITemplateMapper.build_launch_payload(legacy, display_name="x")
        assert OCITemplateMapper.normalize_template_fields(
            merged
        ) == OCITemplateMapper.normalize_template_fields(legacy)

    def test_typed_template_id_overrides_the_row(self):
        operation = Operation(CREATE, template_config={"template_id": "a"}, template_id="b")
        assert template_row(operation, merge=True)["template_id"] == "b"
