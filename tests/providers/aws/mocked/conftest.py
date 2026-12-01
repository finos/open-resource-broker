"""Moto-specific conftest for full-pipeline mocked AWS tests.

Applies the moto compat patch to every test in this subtree and re-exports
helpers from the parent AWS conftest so that imports such as:

    from tests.providers.aws.mocked.conftest import _inject_moto_factory

continue to work without modification.  Fake AWS credentials are supplied
by the parent conftest (``_aws_fake_credentials``) for the whole AWS
non-live subtree.
"""

from functools import partial

import pytest

# Re-export helpers so existing imports remain valid
from tests.providers.aws.conftest import (
    REGION,
    _inject_moto_factory,
    _make_launch_template_manager,
    make_asg_handler,
    make_aws_template,
    make_ec2_fleet_handler,
    make_patch_moto_compat,
    make_request,
    make_run_instances_handler,
    make_spot_fleet_handler,
)
from tests.providers.aws.handler_helpers import make_config_port, make_logger, make_moto_aws_client
from tests.shared.moto_reservation_filter import emulate_reservation_id_filter

_make_logger = make_logger
_make_config_port = partial(make_config_port, cleanup_enabled=True, app_config=None)
_make_moto_aws_client = partial(make_moto_aws_client, set_region_name=True)

__all__ = [
    "REGION",
    "_inject_moto_factory",
    "_make_config_port",
    "_make_launch_template_manager",
    "_make_logger",
    "_make_moto_aws_client",
    "make_asg_handler",
    "make_aws_template",
    "make_ec2_fleet_handler",
    "make_patch_moto_compat",
    "make_request",
    "make_run_instances_handler",
    "make_spot_fleet_handler",
]


@pytest.fixture(autouse=True)
def patch_moto_compat():
    """Patch moto-incompatible behaviours for all moto/ tests.

    1. AWSImageResolutionService.is_resolution_needed -> False
       Prevents SSM path resolution which moto cannot fulfil.

    2. AWSProvisioningAdapter._provision_via_handlers synthesises instances
       from instance_ids so the orchestration loop sees fulfilled_count > 0.
    """
    with make_patch_moto_compat():
        yield


@pytest.fixture(autouse=True)
def moto_reservation_id_filter():
    """Answer the ``reservation-id`` filter that moto does not implement."""
    with emulate_reservation_id_filter():
        yield


@pytest.fixture
def moto_strategy(orb_config_dir, moto_aws):
    """The DI-wired AWSProviderStrategy with moto-backed handlers."""
    from tests.providers.aws.mocked.outcome_moto_helpers import build_moto_strategy
    from tests.providers.aws.mocked.test_cqrs_control_loop import _register_provider_instances

    _register_provider_instances()
    return build_moto_strategy()


@pytest.fixture
def no_visibility_wait(monkeypatch):
    """Neutralise the recent-launch wait through the hook the unit tests use."""
    from orb.providers.aws.services import instance_operation_service

    monkeypatch.setattr(instance_operation_service, "wait_until_visible", lambda _ec2, ids: None)
