"""Global test configuration and fixtures."""

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--run-aws",
        action="store_true",
        default=False,
        help="Alias for --live (backward compat): run tests requiring real AWS credentials",
    )
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="Enable tests under tests/providers/<name>/live/ (require real credentials)",
    )
    parser.addoption(
        "--run-k8s",
        action="store_true",
        default=False,
        help="Enable live tests under tests/providers/k8s/live/ (require a real Kubernetes cluster)",
    )
    parser.addoption(
        "--no-mocked",
        action="store_true",
        default=False,
        help="Skip mocked/moto tests under tests/providers/<name>/moto/",
    )
    parser.addoption(
        "--provider",
        action="store",
        default=None,
        help="Filter to tests under tests/providers/<name>/ only (e.g. --provider aws)",
    )
    parser.addoption(
        "--keep-logs",
        action="store_true",
        default=False,
        help="Keep per-test run_templates directories after test (for log inspection)",
    )
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="Run tests marked ``slow`` (e.g. GC tests with long grace-period waits)",
    )
    parser.addoption(
        "--capture-wire-format",
        action="store_true",
        default=False,
        help=(
            "Re-capture the HostFactory wire-format baseline "
            "(tests/fixtures/wire_format_baseline.json) from the current formatter "
            "output instead of diffing against it. Use only to intentionally "
            "re-baseline a documented wire-contract change."
        ),
    )


def _is_live_test(item) -> bool:
    """Return True when the test lives under a providers/<name>/live/ subtree."""
    path = str(item.fspath)
    return "/providers/" in path and "/live/" in path


def _is_moto_test(item) -> bool:
    """Return True when the test lives under a providers/<name>/moto/ subtree."""
    path = str(item.fspath)
    return "/providers/" in path and "/moto/" in path


def _is_k8s_live_test(item: pytest.Item) -> bool:
    """Return True when the test lives under tests/providers/k8s/live/."""
    path = str(item.fspath)
    return "/providers/k8s/" in path and "/live/" in path


def pytest_collection_modifyitems(config, items):
    # Live tests require real AWS credentials and a real account: they must be
    # opted into explicitly with --live (or --run-aws).  We deliberately do NOT
    # treat the presence of "live" / "onaws" in the CLI arg path as an implicit
    # opt-in: pointing pytest at tests/providers/aws/live to collect the suite
    # (e.g. the providers-serial CI job) would otherwise auto-enable live mode
    # without credentials and every test would error on the missing config
    # file.  The path-based shortcut also makes it dangerously easy for an
    # operator to launch real AWS provisioning by accident.
    live_enabled = config.getoption("--live") or config.getoption("--run-aws")
    k8s_live_enabled = config.getoption("--run-k8s", default=False)
    no_mocked = config.getoption("--no-mocked")
    provider_filter = config.getoption("--provider")

    skip_live = pytest.mark.skip(
        reason="requires real credentials — pass --live (or --run-aws) to run"
    )
    skip_k8s_live = pytest.mark.skip(
        reason="requires a real Kubernetes cluster — pass --run-k8s to run"
    )
    skip_mocked = pytest.mark.skip(reason="moto tests skipped — remove --no-mocked to run")
    skip_provider = pytest.mark.skip(reason=f"filtered to --provider {provider_filter}")

    # Auto-skip AWS provider tests when boto3 is not installed
    try:
        import boto3 as _boto3  # noqa: F401

        aws_available = True
    except ImportError:
        aws_available = False

    skip_no_aws = pytest.mark.skip(reason="[aws] extra not installed — boto3 unavailable")

    for item in items:
        path = str(item.fspath)

        # Auto-skip AWS provider tests when [aws] extra is not installed
        if not aws_available and "/providers/aws/" in path:
            item.add_marker(skip_no_aws)

        # Provider filter
        if provider_filter and f"/providers/{provider_filter}" not in path:
            if "/providers/" in path:
                item.add_marker(skip_provider)

        # k8s live gate — checked before the generic live gate so it gets its
        # own skip reason and its own opt-in flag.
        if _is_k8s_live_test(item) and not k8s_live_enabled:
            item.add_marker(skip_k8s_live)
            continue

        # Live gate (AWS / generic)
        if _is_live_test(item) and not _is_k8s_live_test(item) and not live_enabled:
            item.add_marker(skip_live)
            continue

        # Moto gate
        if _is_moto_test(item) and no_mocked:
            item.add_marker(skip_mocked)
            continue

        # Legacy marker-based gate (non-provider-tree tests marked @pytest.mark.aws)
        if (
            item.get_closest_marker("aws")
            and not item.get_closest_marker("provider_contract")
            and not live_enabled
            and not _is_live_test(item)
        ):
            item.add_marker(skip_live)


import json
import os
import shutil
import sys
import tempfile
import uuid
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from unittest.mock import Mock

# Import moto for AWS mocking
try:
    from moto import mock_aws  # type: ignore[assignment]

    MOTO_AVAILABLE = True
except ImportError:
    MOTO_AVAILABLE = False

    import contextlib

    @contextlib.contextmanager
    def mock_aws():  # type: ignore[misc]
        yield


try:
    import boto3

    AWS_AVAILABLE = True
except ImportError:
    AWS_AVAILABLE = False

from orb.config.manager import ConfigurationManager
from orb.config.schemas.app_schema import AppConfig
from orb.domain.base.value_objects import InstanceId
from orb.domain.machine.aggregate import Machine
from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestType
from orb.domain.template.template_aggregate import Template
from orb.infrastructure.di.buses import CommandBus, QueryBus
from orb.infrastructure.di.container import DIContainer
from orb.infrastructure.template.services.template_storage_service import (
    TemplateStorageService as TemplatePersistenceService,
)
from orb.providers.aws.configuration.config import AWSProviderConfig as AWSConfig

# Test utilities
from tests.utilities.reset_singletons import reset_all_singletons


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Set generic (provider-agnostic) test environment variables.

    Provider-specific fake credentials live under the corresponding
    ``tests/providers/<name>/mocked/conftest.py`` — each provider owns
    whatever env its mocked SDK needs.  The root conftest deliberately does
    not touch cloud-provider env vars so live suites (any provider, any
    auth mechanism: cloud IAM, kube tokens, OIDC, mTLS, on-prem HTTP
    basic) run in the operator's real environment untouched.
    """
    project_root = Path(__file__).parent.parent
    src_path = project_root / "src"

    os.environ.update(
        {
            "LOG_LEVEL": "DEBUG",
            "TESTING": "true",
            "PYTHONPATH": f"{src_path}:{os.environ.get('PYTHONPATH', '')}",
            "PYTHONWARNINGS": "ignore::DeprecationWarning",
            "MOTO_CALL_RESET_API": "false",
        }
    )

    # Pin platform root discovery to an empty directory so resolution never
    # falls through to a working-directory search and picks up a developer's
    # local config.  Tests that need a specific root override this.
    isolated_root = tempfile.mkdtemp(prefix="orb-test-root-")
    previous_root_dir = os.environ.get("ORB_ROOT_DIR")
    os.environ["ORB_ROOT_DIR"] = isolated_root
    try:
        yield
    finally:
        if previous_root_dir is None:
            os.environ.pop("ORB_ROOT_DIR", None)
        else:
            os.environ["ORB_ROOT_DIR"] = previous_root_dir
        shutil.rmtree(isolated_root, ignore_errors=True)


def _reset_otel_globals() -> None:
    """Forcibly reset the OpenTelemetry global meter/tracer provider state.

    The OTel API enforces a "set once" policy: after the first
    ``opentelemetry.metrics.set_meter_provider()`` call, every subsequent call
    is silently ignored.  Tests that install a real SDK ``MeterProvider`` (e.g.
    :mod:`tests.providers.k8s.unit.services.test_metrics_otel_integration` and
    :mod:`tests.unit.infrastructure.di.test_telemetry_extended`) leave the global
    pointing at that provider for the rest of the process.

    A live ``MeterProvider`` may call ``copy.deepcopy`` on its attribute
    containers during metric collection, breaking tests that patch
    ``copy.deepcopy`` and assert it is never called (T05 suite in
    ``test_spec_no_deepcopy_on_read_only.py``).

    We bypass the "set once" gate by directly nulling the module-level globals
    and clearing the ``Once._done`` flag.  Both ``opentelemetry-api`` and
    ``opentelemetry.sdk`` are optional extras; every import is guarded so this
    function is always safe to call even when neither package is installed.
    """
    # --- Meter provider ---
    try:
        import opentelemetry.metrics._internal as _otel_metrics_int

        # Shut the live provider down BEFORE dropping the reference.  A leaked
        # MeterProvider owns a PeriodicExportingMetricReader background thread
        # that keeps collecting on an interval; a collection deep-copies the
        # instrument attribute containers.  If that thread fires while a later
        # test has patched ``copy.deepcopy`` (the read-only spec-builder T05
        # suite), the assertion trips non-deterministically.  Nulling the
        # global alone leaves the thread running — it must be stopped.
        _live_mp = _otel_metrics_int._METER_PROVIDER
        _mp_shutdown = getattr(_live_mp, "shutdown", None)
        if callable(_mp_shutdown):
            try:
                _mp_shutdown()
            except Exception:  # pragma: no cover — best-effort teardown
                pass

        _otel_metrics_int._METER_PROVIDER = None
        _otel_metrics_int._METER_PROVIDER_SET_ONCE._done = False
    except Exception:  # pragma: no cover — guard against missing / changed internals
        pass

    # --- Tracer provider ---
    try:
        import opentelemetry.trace as _otel_trace

        _live_tp = getattr(_otel_trace, "_TRACER_PROVIDER", None)
        _tp_shutdown = getattr(_live_tp, "shutdown", None)
        if callable(_tp_shutdown):
            try:
                _tp_shutdown()
            except Exception:  # pragma: no cover — best-effort teardown
                pass

        if hasattr(_otel_trace, "_TRACER_PROVIDER"):
            _otel_trace._TRACER_PROVIDER = None
        if hasattr(_otel_trace, "_TRACER_PROVIDER_SET_ONCE"):
            _otel_trace._TRACER_PROVIDER_SET_ONCE._done = False
    except Exception:  # pragma: no cover — guard against missing / changed internals
        pass


@pytest.fixture(scope="session", autouse=True)
def _isolate_config_dir_env():
    """Start the session without the developer's ORB_CONFIG_DIR.

    Session scope, so fixtures that set it for a module or a test still apply.
    """
    mp = pytest.MonkeyPatch()
    mp.delenv("ORB_CONFIG_DIR", raising=False)
    yield
    mp.undo()


@pytest.fixture(autouse=True)
def _isolate_config_discovery(monkeypatch, tmp_path_factory):
    """Keep config discovery off the developer's machine.

    ``~/.orb/config`` and ``ORB_CONFIG_FILE`` are now honoured by every
    configuration consumer, so a real file there would change test results.
    """
    # Redirect Path.home rather than HOME: subprocesses (make, uv, mise shims) must
    # keep the real HOME or they stall bootstrapping their own state in an empty one.
    # A test that sets HOME itself still gets the normal behaviour.
    home = tmp_path_factory.mktemp("home")
    real_home = os.environ.get("HOME")
    original_home = Path.home

    def isolated_home():
        return home if os.environ.get("HOME") == real_home else original_home()

    monkeypatch.setattr(Path, "home", staticmethod(isolated_home))
    monkeypatch.delenv("ORB_CONFIG_FILE", raising=False)
    yield


@pytest.fixture(autouse=True)
def reset_singletons():
    """Reset all singletons, including the pending configuration slot, before each test."""
    from orb.infrastructure.di.container import reset_container

    reset_container()
    reset_all_singletons()
    yield
    reset_all_singletons()


@pytest.fixture(autouse=True)
def _reset_reported_plugin_failures():
    """Forget which broken provider plugins were already logged in this process."""
    from orb.providers import registration

    registration._reported_plugin_failures.clear()
    yield
    registration._reported_plugin_failures.clear()


@pytest.fixture(autouse=True)
def _reset_otel_state():
    """Reset OpenTelemetry global provider state before and after every test.

    Prevents tests that install a real ``MeterProvider`` from leaking it into
    subsequent tests.  See ``_reset_otel_globals`` for the full rationale.
    """
    _reset_otel_globals()
    yield
    _reset_otel_globals()


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test files."""
    temp_path = Path(tempfile.mkdtemp())
    try:
        yield temp_path
    finally:
        shutil.rmtree(temp_path, ignore_errors=True)


@pytest.fixture
def test_config_dict() -> dict[str, Any]:
    """Basic test configuration dictionary."""
    return {
        "provider": {
            "selection_policy": "FIRST_AVAILABLE",
            "active_provider": "aws_default_us-east-1",
            "providers": [
                {
                    "name": "aws_default_us-east-1",
                    "type": "aws",
                    "enabled": True,
                    "priority": 0,
                    "weight": 100,
                    "config": {
                        "region": "us-east-1",
                        "profile": "default",
                        "access_key_id": "testing",
                        "secret_access_key": "testing",
                    },
                }
            ],
        },
        "aws": {
            "region": "us-east-1",
            "profile": "default",
            "access_key_id": "testing",
            "secret_access_key": "testing",
        },
        "logging": {
            "level": "DEBUG",
            "file_path": "logs/test.log",
            "console_enabled": True,
        },
        "database": {"type": "sqlite", "host": "", "port": 0, "name": ":memory:"},
        "template": {
            "default_image_id": "ami-12345678",
            "default_instance_type": "t2.micro",
            "subnet_ids": ["subnet-12345678"],
            "security_group_ids": ["sg-12345678"],
        },
        "REPOSITORY_CONFIG": {
            "type": "json",
            "json": {
                "storage_type": "single_file",
                "base_path": "/tmp",
                "filenames": {"single_file": "test_database.json"},
            },
        },
    }


@pytest.fixture
def test_config_file(temp_dir: Path, test_config_dict: dict[str, Any]) -> Path:
    """Create a test configuration file."""
    config_file = temp_dir / "test_config.json"
    with open(config_file, "w") as f:
        json.dump(test_config_dict, f, indent=2)
    return config_file


@pytest.fixture
def config_manager(test_config_dict: dict[str, Any]) -> ConfigurationManager:
    """Create a test configuration manager."""
    manager = ConfigurationManager(config_dict=test_config_dict)
    return manager


@pytest.fixture
def app_config(test_config_dict: dict[str, Any]) -> AppConfig:
    """Create a test app configuration."""
    return AppConfig(**test_config_dict)


@pytest.fixture
def aws_config() -> AWSConfig:
    """Create a test AWS configuration."""
    return AWSConfig(  # type: ignore[call-arg]
        region="us-east-1",
        profile="default",
        access_key_id="testing",
        secret_access_key="testing",
    )


@pytest.fixture
def aws_mocks():
    """Set up comprehensive AWS service mocks."""
    if not MOTO_AVAILABLE:
        pytest.skip("moto not installed")
    with mock_aws():
        yield


@pytest.fixture
def ec2_client(aws_mocks):
    """Create a mocked EC2 client."""
    if not AWS_AVAILABLE:
        pytest.skip("boto3 not installed — install [aws] extra")
    return boto3.client("ec2", region_name="us-east-1")


@pytest.fixture
def autoscaling_client(aws_mocks):
    """Create a mocked Auto Scaling client."""
    if not AWS_AVAILABLE:
        pytest.skip("boto3 not installed — install [aws] extra")
    return boto3.client("autoscaling", region_name="us-east-1")


@pytest.fixture
def ssm_client(aws_mocks):
    """Create a mocked SSM client."""
    if not AWS_AVAILABLE:
        pytest.skip("boto3 not installed — install [aws] extra")
    return boto3.client("ssm", region_name="us-east-1")


@pytest.fixture
def mock_ec2_resources(ec2_client):
    """Create mock EC2 resources for testing."""
    # Create VPC
    vpc = ec2_client.create_vpc(CidrBlock="10.0.0.0/16")
    vpc_id = vpc["Vpc"]["VpcId"]

    # Create subnet
    subnet = ec2_client.create_subnet(
        VpcId=vpc_id, CidrBlock="10.0.1.0/24", AvailabilityZone="us-east-1a"
    )
    subnet_id = subnet["Subnet"]["SubnetId"]

    # Create security group
    sg = ec2_client.create_security_group(
        GroupName="test-sg", Description="Test security group", VpcId=vpc_id
    )
    sg_id = sg["GroupId"]

    # Create key pair
    key_pair = ec2_client.create_key_pair(KeyName="test-key")

    return {
        "vpc_id": vpc_id,
        "subnet_id": subnet_id,
        "security_group_id": sg_id,
        "key_name": key_pair["KeyName"],
    }


@pytest.fixture
def sample_template() -> Template:
    """Create a sample template for testing."""
    return Template(
        id="template-001",
        template_id="template-001",
        name="test-template",
        provider_api="ec2_fleet",
        image_id="ami-12345678",
        machine_types={"t2.micro": 1},
        max_instances=10,
        subnet_ids=["subnet-12345678"],
        security_group_ids=["sg-12345678"],
        key_name="test-key",
        user_data="#!/bin/bash\necho 'Hello World'",
        tags={"Environment": "test", "Project": "hostfactory"},
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def sample_request() -> Request:
    """Create a sample request for testing."""
    return Request.create_new_request(
        request_type=RequestType.ACQUIRE,
        template_id="template-001",
        machine_count=2,
        provider_type="aws",
        metadata={"requester_id": "test-user", "priority": 1, "tags": {"Environment": "test"}},
    )


@pytest.fixture
def sample_machine() -> Machine:
    """Create a sample machine for testing."""
    return Machine(
        id="machine-001",
        instance_id=InstanceId(value="i-1234567890abcdef0"),
        template_id="template-001",
        request_id="request-001",
        status="running",
        machine_types={"t2.micro": 1},
        availability_zone="us-east-1a",
        private_ip="10.0.1.100",
        public_ip="54.123.45.67",
        tags={"Environment": "test"},
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture
def mock_template_service() -> Mock:
    """Create a mock template service."""
    service = Mock(spec=TemplatePersistenceService)
    service.get_available_templates.return_value = []
    service.get_template_by_id.return_value = None
    service.get_templates_by_provider.return_value = []
    service.get_templates_by_machine_type.return_value = []
    return service


@pytest.fixture
def mock_command_bus() -> Mock:
    """Create a mock command bus."""
    bus = Mock(spec=CommandBus)
    bus.dispatch.return_value = {"success": True}
    bus.register.return_value = None
    return bus


@pytest.fixture
def mock_query_bus() -> Mock:
    """Create a mock query bus."""
    bus = Mock(spec=QueryBus)
    bus.dispatch.return_value = {"success": True}
    bus.register.return_value = None
    return bus


@pytest.fixture
def mock_provider() -> Mock:
    """Create a mock provider."""
    provider = Mock()
    provider.provider_type = "mock"
    provider.initialize.return_value = True
    provider.health_check.return_value = {"status": "healthy"}
    provider.create_instances.return_value = []
    provider.terminate_instances.return_value = True
    provider.get_instance_status.return_value = {}
    provider.validate_template.return_value = {"valid": True}
    provider.get_available_templates.return_value = []
    provider.get_capabilities.return_value = {
        "provider_type": "mock",
        "region": "mock-region",
        "version": "1.0.0",
        "capabilities": ["mock_capability"],
    }
    return provider


@pytest.fixture
def mock_logger() -> Mock:
    """Create a mock logger."""
    return Mock()


@pytest.fixture
def mock_container() -> Mock:
    """Create a mock DI container."""
    return Mock()


@pytest.fixture
def mock_config() -> Mock:
    """Create a mock configuration."""
    return Mock()


# ApplicationService fixture removed - using direct CQRS buses instead
# Use mock_command_bus and mock_query_bus fixtures directly in tests


@pytest.fixture
def di_container() -> DIContainer:
    """Create a test DI container."""
    container = DIContainer()
    # Register test dependencies
    return container


@pytest.fixture(params=["json", "sql", "memory"])
def repository_type(request):
    """Parametrized fixture for different repository types."""
    return request.param


@pytest.fixture(params=["ec2_fleet", "auto_scaling_group", "spot_fleet", "run_instances"])
def provider_api_type(request):
    """Parametrized fixture for different AWS provider API types."""
    return request.param


@pytest.fixture(params=["t2.micro", "t2.small", "t3.medium", "m5.large"])
def instance_type(request):
    """Parametrized fixture for different instance types."""
    return request.param


# Test data generators
def generate_test_id() -> str:
    """Generate a unique test ID."""
    return f"test-{uuid.uuid4().hex[:8]}"


def generate_instance_id() -> str:
    """Generate a mock AWS instance ID."""
    return f"i-{uuid.uuid4().hex[:17]}"


def generate_request_id() -> str:
    """Generate a unique request ID for testing (defaults to ACQUIRE type)."""
    # For tests, default to ACQUIRE type unless specified otherwise
    return f"req-{uuid.uuid4().hex[:8]}"


def generate_template_id() -> str:
    """Generate a unique template ID."""
    return f"tpl-{uuid.uuid4().hex[:8]}"


# Custom assertions
def assert_valid_uuid(value: str) -> None:
    """Assert that a string is a valid UUID."""
    try:
        uuid.UUID(value)
    except ValueError:
        pytest.fail(f"'{value}' is not a valid UUID")


def assert_valid_instance_id(value: str) -> None:
    """Assert that a string is a valid AWS instance ID."""
    if not value.startswith("i-") or len(value) != 19:
        pytest.fail(f"'{value}' is not a valid AWS instance ID")


def assert_valid_timestamp(value: datetime) -> None:
    """Assert that a datetime is valid and recent."""
    if not isinstance(value, datetime):
        pytest.fail(f"'{value}' is not a datetime object")

    now = datetime.now(timezone.utc)
    if value > now:
        pytest.fail(f"Timestamp '{value}' is in the future")


# Test utilities
class TestDataBuilder:
    """Builder pattern for creating test data."""

    @staticmethod
    def template(
        template_id: Optional[str] = None,
        name: Optional[str] = None,
        provider_api: str = "ec2_fleet",
        **kwargs,
    ) -> Template:
        """Build a test template."""
        return Template(
            id=template_id or generate_template_id(),
            name=name or "test-template",
            provider_api=provider_api,
            image_id=kwargs.get("image_id", "ami-12345678"),
            machine_types=kwargs.get("machine_types", {"t2.micro": 1}),
            subnet_ids=kwargs.get("subnet_ids", ["subnet-12345678"]),
            security_group_ids=kwargs.get("security_group_ids", ["sg-12345678"]),
            key_name=kwargs.get("key_name", "test-key"),
            user_data=kwargs.get("user_data", "#!/bin/bash\necho 'test'"),
            tags=kwargs.get("tags", {"Environment": "test"}),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def request(
        request_id: Optional[str] = None,
        template_id: Optional[str] = None,
        machine_count: int = 1,
        **kwargs,
    ) -> Request:
        """Build a test request."""
        return Request.create_new_request(
            request_type=kwargs.get("request_type", RequestType.ACQUIRE),
            template_id=template_id or generate_template_id(),
            machine_count=machine_count,
            provider_type=kwargs.get("provider_type", "aws"),
            metadata={
                "requester_id": kwargs.get("requester_id", "test-user"),
                "priority": kwargs.get("priority", 1),
                "tags": kwargs.get("tags", {"Environment": "test"}),
            },
        )

    @staticmethod
    def machine(
        machine_id: Optional[str] = None, instance_id: Optional[str] = None, **kwargs
    ) -> Machine:
        """Build a test machine."""
        return Machine(
            id=machine_id or generate_test_id(),
            instance_id=InstanceId(value=instance_id or generate_instance_id()),
            template_id=kwargs.get("template_id", generate_template_id()),
            request_id=kwargs.get("request_id", generate_request_id()),
            status=kwargs.get("status", "running"),
            machine_types=kwargs.get("machine_types", {"t2.micro": 1}),
            availability_zone=kwargs.get("availability_zone", "us-east-1a"),
            private_ip=kwargs.get("private_ip", "10.0.1.100"),
            public_ip=kwargs.get("public_ip", "54.123.45.67"),
            tags=kwargs.get("tags", {"Environment": "test"}),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )


# Export test data builder
@pytest.fixture
def test_data_builder() -> TestDataBuilder:
    """Provide test data builder."""
    return TestDataBuilder()


@pytest.fixture
def preserve_orb_module_identity() -> Generator[None, None, None]:
    """Keep ``orb.*`` module identity stable across tests that re-import modules.

    Tests that evict ``orb.*`` entries from ``sys.modules`` and import them again
    bind the fresh module objects as attributes of their parent packages.  After
    ``sys.modules`` is restored, ``from orb.x import y`` resolves to the original
    module while ``mock.patch("orb.x.y")`` (which walks parent attributes) resolves
    to the fresh copy, so patches silently miss.  Restore both views on exit.
    """
    saved = {name: mod for name, mod in sys.modules.items() if name.startswith("orb.")}
    try:
        yield
    finally:
        for name, mod in saved.items():
            sys.modules[name] = mod
            parent_name, _, leaf = name.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None:
                setattr(parent, leaf, mod)


@pytest.fixture(autouse=True)
def _reset_shared_memory_engines():
    """The shared in-memory SQL engine must not leak data between tests."""
    from orb.infrastructure.storage.sql.registration import reset_shared_memory_engines

    reset_shared_memory_engines()
    yield
    reset_shared_memory_engines()
