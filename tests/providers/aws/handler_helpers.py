"""Shared builders for AWS handler tests.

Plain module (not a conftest) so test modules can import it by path. It imports
nothing from other test packages, so conftest files can depend on it without
creating an import cycle.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import boto3

REGION = "eu-west-2"

# Distinguishes "leave config_port.app_config alone" from an explicit None.
UNSET: Any = object()


def make_logger() -> Any:
    """Return a mock logger exposing debug, info, warning and error."""
    logger = MagicMock()
    logger.debug = MagicMock()
    logger.info = MagicMock()
    logger.warning = MagicMock()
    logger.error = MagicMock()
    return logger


def make_config_port(
    prefix: str = "", *, cleanup_enabled: bool = False, app_config: Any = UNSET
) -> Any:
    """Return a mock configuration port with AWS provider defaults.

    ``app_config`` is only assigned when given, so the default keeps the
    auto-created MagicMock attribute.
    """
    from orb.config.schemas.cleanup_schema import CleanupConfig
    from orb.config.schemas.provider_strategy_schema import ProviderDefaults

    config_port = MagicMock()
    config_port.get_resource_prefix.return_value = prefix
    provider_defaults = ProviderDefaults(
        cleanup=CleanupConfig(enabled=cleanup_enabled).model_dump()
    )
    provider_config = MagicMock()
    provider_config.provider_defaults = {"aws": provider_defaults}
    config_port.get_provider_config.return_value = provider_config
    if app_config is not UNSET:
        config_port.app_config = app_config
    return config_port


def make_moto_aws_client(
    region: str = REGION, *, ssm: bool = True, set_region_name: bool = False
) -> Any:
    """Return an AWSClient mock whose service clients are real boto3 clients.

    Call it inside the ``mock_aws`` context so the clients are moto-backed.
    """
    from orb.providers.aws.infrastructure.aws_client import AWSClient

    aws_client = MagicMock(spec=AWSClient)
    if set_region_name:
        aws_client.region_name = region
    aws_client.ec2_client = boto3.client("ec2", region_name=region)
    aws_client.autoscaling_client = boto3.client("autoscaling", region_name=region)
    aws_client.sts_client = boto3.client("sts", region_name=region)
    if ssm:
        aws_client.ssm_client = boto3.client("ssm", region_name=region)
    return aws_client
