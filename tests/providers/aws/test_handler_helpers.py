"""Pin the object shapes produced by the shared AWS handler test builders."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from moto import mock_aws

from orb.providers.aws.infrastructure.aws_client import AWSClient
from tests.providers.aws.handler_helpers import (
    REGION,
    make_config_port,
    make_logger,
    make_moto_aws_client,
)


def test_make_logger_exposes_log_methods():
    logger = make_logger()
    for name in ("debug", "info", "warning", "error"):
        method = getattr(logger, name)
        method("x")
        method.assert_called_once_with("x")


@pytest.mark.parametrize("enabled", [True, False])
def test_make_config_port_cleanup_flag(enabled):
    port = make_config_port("pfx-", cleanup_enabled=enabled)
    assert port.get_resource_prefix() == "pfx-"
    defaults = port.get_provider_config().provider_defaults["aws"]
    assert defaults.cleanup["enabled"] is enabled


def test_make_config_port_cleanup_disabled_by_default():
    port = make_config_port()
    assert port.get_provider_config().provider_defaults["aws"].cleanup["enabled"] is False


def test_make_config_port_leaves_app_config_untouched_by_default():
    assert isinstance(make_config_port().app_config, MagicMock)


def test_make_config_port_app_config_none_is_explicit():
    assert make_config_port(app_config=None).app_config is None


@mock_aws
def test_make_moto_aws_client_defaults():
    client = make_moto_aws_client()
    assert client.ec2_client.meta.region_name == REGION
    assert client.autoscaling_client.meta.region_name == REGION
    assert client.sts_client.meta.region_name == REGION
    assert client.ssm_client.meta.region_name == REGION
    assert "region_name" not in vars(client)
    assert client._spec_class is AWSClient


@mock_aws
def test_make_moto_aws_client_without_ssm():
    client = make_moto_aws_client(ssm=False)
    assert "ssm_client" not in vars(client)


@mock_aws
def test_make_moto_aws_client_region_and_region_name():
    client = make_moto_aws_client("us-east-1", set_region_name=True)
    assert client.region_name == "us-east-1"
    assert client.ec2_client.meta.region_name == "us-east-1"
