"""Tests for handler integration with merge functionality."""

from unittest.mock import Mock, patch

from orb.providers.aws.infrastructure.handlers.ec2_fleet.handler import EC2FleetHandler
from orb.providers.aws.infrastructure.handlers.spot_fleet.handler import SpotFleetHandler


class TestHandlerMergeIntegration:
    """Test handler integration with merge functionality."""

    def _create_mock_template(self):
        """Create properly mocked template."""
        template = Mock()
        template.tags = {}
        template.template_id = "test-template"
        template.instance_types = []
        template.subnet_ids = []
        template.image_id = "ami-123"
        template.security_group_ids = []
        template.price_type = "ondemand"
        template.percent_on_demand = None
        template.machine_types = {}
        template.machine_types_ondemand = {}
        template.get_instance_requirements_payload.return_value = None
        return template

    def _create_mock_request(self):
        """Create properly mocked request."""
        request = Mock()
        request.request_id = "req-123"
        request.requested_count = 10
        return request

    def test_ec2fleet_handler_uses_merge_method(self):
        """Test EC2FleetHandler uses new merge method."""
        mock_aws_client = Mock()
        mock_logger = Mock()
        mock_aws_ops = Mock()
        mock_launch_template_manager = Mock()

        handler = EC2FleetHandler(
            mock_aws_client,
            mock_logger,
            mock_aws_ops,
            mock_launch_template_manager,
            config_port=Mock(),
            config_sections_port=Mock(),
        )

        mock_native_service = Mock()
        mock_native_service.process_provider_api_spec_with_merge.return_value = {
            "LaunchTemplateConfigs": [
                {
                    "LaunchTemplateSpecification": {
                        "LaunchTemplateId": "lt-123",
                        "Version": "1",
                    }
                }
            ],
            "TargetCapacitySpecification": {"TotalTargetCapacity": 10},
            "Type": "maintain",
        }
        handler._fleet_config_builder._native_spec_service = mock_native_service

        template = self._create_mock_template()
        request = self._create_mock_request()

        result = handler._create_fleet_config(template, request, "lt-123", "1")

        mock_native_service.process_provider_api_spec_with_merge.assert_called_once()
        assert (
            result["LaunchTemplateConfigs"][0]["LaunchTemplateSpecification"]["LaunchTemplateId"]
            == "lt-123"
        )
        assert result["LaunchTemplateConfigs"][0]["LaunchTemplateSpecification"]["Version"] == "1"

    def test_spotfleet_handler_uses_merge_method(self):
        """Test SpotFleetHandler uses new merge method."""
        mock_aws_client = Mock()
        mock_logger = Mock()
        mock_aws_ops = Mock()
        mock_launch_template_manager = Mock()

        handler = SpotFleetHandler(
            mock_aws_client,
            mock_logger,
            mock_aws_ops,
            mock_launch_template_manager,
            config_port=Mock(),
            config_sections_port=Mock(),
        )

        mock_native_service = Mock()
        mock_native_service.process_provider_api_spec_with_merge.return_value = {
            "LaunchSpecifications": [
                {
                    "LaunchTemplate": {
                        "LaunchTemplateId": "lt-123",
                        "Version": "1",
                    }
                }
            ],
            "TargetCapacity": 5,
            "AllocationStrategy": "diversified",
        }
        handler._config_builder._native_spec_service = mock_native_service

        template = self._create_mock_template()
        request = self._create_mock_request()

        result = handler._config_builder.build(template, request, "lt-123", "1")

        mock_native_service.process_provider_api_spec_with_merge.assert_called_once()
        for spec in result["LaunchSpecifications"]:
            assert spec["LaunchTemplate"]["LaunchTemplateId"] == "lt-123"
            assert spec["LaunchTemplate"]["Version"] == "1"

    def test_handler_fallback_when_no_merge_result(self):
        """Test handler falls back to default template when merge returns None."""
        mock_aws_client = Mock()
        mock_logger = Mock()
        mock_aws_ops = Mock()
        mock_launch_template_manager = Mock()

        handler = EC2FleetHandler(
            mock_aws_client,
            mock_logger,
            mock_aws_ops,
            mock_launch_template_manager,
            config_port=Mock(),
            config_sections_port=Mock(),
        )

        mock_native_service = Mock()
        mock_native_service.process_provider_api_spec_with_merge.return_value = None
        mock_native_service.render_default_spec.return_value = {
            "LaunchTemplateConfigs": [{"LaunchTemplateSpecification": {}}],
            "Type": "maintain",
        }
        handler._fleet_config_builder._native_spec_service = mock_native_service

        template = self._create_mock_template()
        request = self._create_mock_request()

        result = handler._create_fleet_config(template, request, "lt-123", "1")

        mock_native_service.process_provider_api_spec_with_merge.assert_called_once()
        mock_native_service.render_default_spec.assert_called_once()
        assert result["Type"] == "maintain"

    def test_handler_without_native_service(self):
        """Test handler behavior when native service is not available."""
        mock_aws_client = Mock()
        mock_logger = Mock()
        mock_aws_ops = Mock()
        mock_launch_template_manager = Mock()

        handler = EC2FleetHandler(
            mock_aws_client,
            mock_logger,
            mock_aws_ops,
            mock_launch_template_manager,
            config_port=Mock(),
            config_sections_port=Mock(),
        )
        handler._fleet_config_builder._native_spec_service = None

        template = self._create_mock_template()
        request = self._create_mock_request()

        with patch.object(handler._fleet_config_builder, "_build_legacy") as mock_legacy:
            mock_legacy.return_value = {"Type": "legacy"}

            result = handler._create_fleet_config(template, request, "lt-123", "1")

            mock_legacy.assert_called_once_with(template, request, "lt-123", "1")
            assert result["Type"] == "legacy"
