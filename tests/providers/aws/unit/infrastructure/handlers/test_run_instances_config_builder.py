"""Tests for RunInstancesConfigBuilder and how the handler wires it."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, Mock, patch

import pytest

from orb.providers.aws.domain.template.aws_template_aggregate import AWSTemplate
from orb.providers.aws.exceptions.aws_exceptions import AWSConfigurationError
from orb.providers.aws.infrastructure.handlers.ec2_fleet.config_builder import (
    EC2FleetConfigBuilder,
)
from orb.providers.aws.infrastructure.handlers.run_instances.config_builder import (
    RunInstancesConfigBuilder,
)
from orb.providers.aws.infrastructure.handlers.run_instances.handler import RunInstancesHandler
from orb.providers.aws.infrastructure.handlers.shared.base_config_builder import (
    default_capacity_type,
)
from tests.providers.aws.template_defaults_support import DefaultSpecService, fake_request

_BUILDER = "orb.providers.aws.infrastructure.handlers.run_instances.config_builder"


def _builder(config_port: Any = None, service: Any = None, logger: Any = None) -> Any:
    return RunInstancesConfigBuilder(service, config_port, logger or MagicMock(), MagicMock())


def _template(**overrides: Any) -> Any:
    template = Mock(spec=AWSTemplate)
    template.template_id = "test-template-123"
    template.price_type = "ondemand"
    template.max_price = None
    template.subnet_ids = ["subnet-123", "subnet-456"]
    template.security_group_ids = ["sg-123", "sg-456"]
    template.tags = {"Environment": "test", "Project": "hostfactory"}
    template.machine_types = {"t3.medium": 1, "t3.large": 2}
    template.allocation_strategy = None
    for name, value in overrides.items():
        setattr(template, name, value)
    return template


def _config_port(prefix: str = "orb-", name: str = "open-resource-broker") -> Any:
    port = MagicMock()
    port.get_resource_prefix.return_value = prefix
    port.get_package_info.return_value = {"name": name}
    return port


class TestPackageName:
    def test_from_config_port(self):
        port = _config_port(name="custom-package-name")
        assert _builder(port)._package_name() == "custom-package-name"
        port.get_package_info.assert_called_once()

    def test_without_config_port(self):
        assert _builder(None)._package_name() == "open-resource-broker"

    def test_config_port_error_falls_back_and_logs(self):
        port = Mock()
        port.get_package_info.side_effect = Exception("Config error")
        logger = MagicMock()

        assert _builder(port, logger=logger)._package_name() == "open-resource-broker"
        logger.debug.assert_called_once()

    def test_info_without_name_falls_back(self):
        port = Mock()
        port.get_package_info.return_value = {}
        assert _builder(port)._package_name() == "open-resource-broker"


class TestContext:
    def test_base_context(self):
        with patch(f"{_BUILDER}.datetime") as mock_dt:
            mock_dt.now.return_value.isoformat.return_value = "2025-01-15T10:30:00Z"
            context = _builder(_config_port())._prepare_base_context(_template(), "req-1", 5)

        assert context == {
            "request_id": "req-1",
            "template_id": "test-template-123",
            "requested_count": 5,
            "min_count": 1,
            "max_count": 5,
            "timestamp": "2025-01-15T10:30:00Z",
            "created_by": "open-resource-broker",
        }

    def test_standard_tags(self):
        result = _builder(_config_port(name="test-package"))._prepare_standard_tags(
            _template(), "req-1"
        )

        base = {t["key"]: t["value"] for t in result["base_tags"]}
        assert set(base) == {
            "orb:managed-by",
            "orb:request-id",
            "orb:template-id",
            "orb:provider-api",
            "orb:created-at",
            "RequestId",
            "TemplateId",
            "CreatedBy",
            "CreatedAt",
        }
        assert base["orb:request-id"] == base["RequestId"] == "req-1"
        assert base["CreatedBy"] == "test-package"
        assert base["orb:template-id"] == "test-template-123"
        assert base["orb:provider-api"] == "RunInstances"
        assert result["custom_tags"] == [
            {"key": "Environment", "value": "test"},
            {"key": "Project", "value": "hostfactory"},
        ]
        assert result["has_custom_tags"] is True
        assert len(result["all_tags"]) == 11

    def test_standard_tags_without_custom_tags(self):
        result = _builder(_config_port())._prepare_standard_tags(_template(tags=None), "req-1")

        assert len(result["base_tags"]) == 9
        assert result["custom_tags"] == []
        assert result["has_custom_tags"] is False
        assert len(result["all_tags"]) == 9

    def test_reserved_user_tag_keys_are_dropped(self):
        result = _builder(_config_port())._prepare_standard_tags(
            _template(tags={"orb:managed-by": "x", "Team": "a"}), "req-1"
        )

        assert result["custom_tags"] == [{"key": "Team", "value": "a"}]

    def test_standard_flags_full(self):
        template = _template(
            allocation_strategy="lowestPrice",
            machine_ssh_key="my-key",
            machine_bootstrap="#!/bin/bash",
            machine_role="my-profile",
            monitoring_enabled=False,
        )

        flags = _builder()._prepare_standard_flags(template)

        assert all(v for k, v in flags.items() if k != "has_ebs_optimized")

    def test_standard_flags_minimal(self):
        template = _template(
            subnet_ids=None,
            security_group_ids=None,
            machine_types={},
            machine_role=None,
            machine_ssh_key=None,
            machine_bootstrap=None,
            ebs_optimized=None,
            monitoring_enabled=None,
        )

        flags = _builder()._prepare_standard_flags(template)

        assert not any(flags.values())

    @pytest.mark.parametrize(
        "attribute,flag",
        [
            ("machine_ssh_key", "has_key_name"),
            ("machine_bootstrap", "has_user_data"),
            ("machine_role", "has_instance_profile"),
            ("monitoring_enabled", "has_monitoring"),
        ],
    )
    def test_optional_flag_follows_template_attribute(self, attribute, flag):
        template = SimpleNamespace(
            subnet_ids=[], security_group_ids=[], machine_types={}, allocation_strategy=None
        )
        assert _builder()._prepare_standard_flags(template)[flag] is False

        setattr(template, attribute, True)
        assert _builder()._prepare_standard_flags(template)[flag] is True

    def test_ebs_optimized_flag_is_never_set(self):
        template = SimpleNamespace(
            subnet_ids=[],
            security_group_ids=[],
            machine_types={},
            allocation_strategy=None,
            ebs_optimized=True,
        )
        assert _builder()._prepare_standard_flags(template)["has_ebs_optimized"] is False

    def test_missing_config_port_is_a_configuration_error(self):
        with pytest.raises(AWSConfigurationError):
            _builder(None)._prepare_template_context(_template(), fake_request())


class TestOneContextPerBuild:
    def _spy(self, builder: Any) -> MagicMock:
        spy = MagicMock(wraps=builder._prepare_template_context)
        builder._prepare_template_context = spy
        return spy

    def test_default_render_builds_context_once(self):
        builder = _builder(_config_port(), DefaultSpecService())
        spy = self._spy(builder)
        template = _template(price_type="spot", tags={"a": "b"})

        params = builder.build(template, fake_request(), "lt-1", "1")

        assert spy.call_count == 1
        created_at = {
            tag["Value"]
            for spec in params["TagSpecifications"]
            for tag in spec["Tags"]
            if tag["Key"] == "orb:created-at"
        }
        assert len(created_at) == 1

    def test_native_spec_builds_context_once(self):
        service = MagicMock()
        service.process_provider_api_spec_with_merge.return_value = {"ImageId": "ami-1"}
        builder = _builder(_config_port(), service)
        spy = self._spy(builder)

        builder.build(_template(), fake_request(), "lt-1", "1")

        assert spy.call_count == 1
        service.render_default_spec.assert_not_called()

    def test_legacy_builds_no_context(self):
        builder = _builder(_config_port())
        spy = self._spy(builder)

        builder.build(
            _template(launch_template_id=None, subnet_id=None), fake_request(), "lt-1", "1"
        )

        assert spy.call_count == 0


class TestHandlerReadsCollaboratorsAtCallTime:
    def _handler(self) -> Any:
        manager = MagicMock()
        return RunInstancesHandler(MagicMock(), MagicMock(), MagicMock(), manager, config_port=None)

    def _args(self) -> tuple[Any, Any, str, str]:
        template = _template(launch_template_id=None, subnet_id=None)
        return template, fake_request(), "lt-1", "1"

    def test_config_port_assigned_after_construction_is_used(self):
        handler = self._handler()
        handler.config_sections_port = _config_port(prefix="late-")

        params = handler._create_run_instances_params_legacy(*self._args())

        name_tag = params["TagSpecifications"][0]["Tags"][0]
        assert name_tag["Value"].startswith("late-")

    def test_native_spec_service_assigned_and_removed_after_construction(self):
        handler = self._handler()
        handler.config_sections_port = _config_port()
        service = MagicMock()
        service.process_provider_api_spec_with_merge.return_value = {"ImageId": "ami-1"}
        handler.aws_native_spec_service = service

        assert handler._create_run_instances_params(*self._args())["ImageId"] == "ami-1"

        service.reset_mock()
        handler.aws_native_spec_service = None
        params = handler._create_run_instances_params(*self._args())

        assert "TagSpecifications" in params
        service.process_provider_api_spec_with_merge.assert_not_called()

    def test_native_path_without_config_port_is_a_configuration_error(self):
        handler = self._handler()
        handler.aws_native_spec_service = MagicMock()

        with pytest.raises(AWSConfigurationError):
            handler._create_run_instances_params(*self._args())


def test_context_mixin_module_is_gone():
    with pytest.raises(ModuleNotFoundError):
        __import__("orb.providers.aws.infrastructure.handlers.shared.base_context_mixin")


@pytest.mark.parametrize(
    "price_type,expected",
    [
        ("spot", "spot"),
        ("ondemand", "on-demand"),
        ("heterogeneous", "on-demand"),
        (None, "on-demand"),
        ("other", "on-demand"),
    ],
)
def test_default_capacity_type(price_type, expected):
    assert default_capacity_type(price_type) == expected


@pytest.mark.parametrize("price_type", ["spot", "ondemand", "heterogeneous"])
def test_default_capacity_type_matches_the_ec2_fleet_default(price_type):
    template = AWSTemplate(
        template_id="tpl-1",
        name="tpl",
        provider_api="EC2Fleet",
        machine_types={"t3.micro": 1},
        machine_image="ami-12345678",
        max_machines=20,
        price_type=price_type,
        subnet_ids=["subnet-1"],
        security_group_ids=["sg-1"],
    )

    payload = EC2FleetConfigBuilder(None, MagicMock(), MagicMock()).build(
        template, fake_request(), "lt-1", "1"
    )

    target = payload["TargetCapacitySpecification"]
    assert target["DefaultTargetCapacityType"] == default_capacity_type(price_type)
