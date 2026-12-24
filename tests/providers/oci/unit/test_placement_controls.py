"""Direct-instance placement on the template and signed launch paths."""

from unittest.mock import MagicMock

import pytest

from orb.providers.oci.configuration.template_extension import OCITemplateExtensionConfig
from orb.providers.oci.handlers.oci_compute_handler import OCIComputeHandler
from orb.providers.oci.mapping import OCITemplateMapper
from tests.providers.oci.unit.test_command_execution import make_operation
from tests.providers.oci.unit.test_launch_controls_combined import LaunchCLI


@pytest.mark.parametrize("field", ["faultDomain", "capacityReservationId"])
@pytest.mark.parametrize("value", [7, True, [], " "])
def test_invalid_placement_on_domain_and_raw_paths(field, value):
    row = {"provider_config": {field: value}}
    with pytest.raises(ValueError):
        OCITemplateExtensionConfig.model_validate(row)
    with pytest.raises(ValueError):
        OCITemplateMapper.build_launch_payload(row, "worker")


def test_fault_domain_cannot_use_reservation_opt_out():
    with pytest.raises(ValueError):
        OCITemplateMapper.build_launch_payload({"fault_domain": ""}, "worker")


@pytest.mark.parametrize("reservation", [None, "", "reservation"])
@pytest.mark.asyncio
async def test_signed_direct_placement_no_extra_reads(reservation):
    runner = LaunchCLI()
    operation = make_operation()
    operation.parameters.update(
        fault_domain="FD-1", capacity_type="ondemand", capacity_reservation_id=reservation
    )
    handler = OCIComputeHandler(MagicMock(), "us-phoenix-1", run_command=runner)
    result = await handler.create_instances(operation)
    assert result.success, result.error_message
    assert runner.bodies[0]["faultDomain"] == "FD-1"
    if reservation is None:
        assert "capacityReservationId" not in runner.bodies[0]
    else:
        assert runner.bodies[0]["capacityReservationId"] == reservation
    assert all(command[0] == "raw-request" for command in runner.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reservation", "capacity", "error"),
    [
        ("reservation", "preemptible", "MISSING_REQUIRED_FIELDS"),
        ("ocid1.capacityreservation.oc1.iad.example", "ondemand", "OCI_REGION_MISMATCH"),
    ],
)
async def test_incompatible_reservation_rejected_before_launch(reservation, capacity, error):
    runner = LaunchCLI()
    operation = make_operation()
    operation.parameters.update(
        capacity_reservation_id=reservation, capacity_type=capacity, fallback_to_ondemand=True
    )
    handler = OCIComputeHandler(MagicMock(), "us-phoenix-1", run_command=runner)
    result = await handler.create_instances(operation)
    assert result.error_code == error
    assert not runner.calls
