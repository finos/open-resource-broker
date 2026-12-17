"""
Practical usage examples for Provider Strategy Pattern.

This module provides real-world examples of how to use the provider strategy pattern
for various scenarios including new provider creation, runtime switching, load balancing,
and production deployment patterns.
"""

import asyncio
import json
import logging
import time

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Import AWS provider components
try:
    from orb.infrastructure.adapters.logging_adapter import LoggingAdapter
    from orb.providers.aws.configuration.config import AWSProviderConfig
    from orb.providers.aws.strategy.aws_provider_strategy import AWSProviderStrategy
except ImportError:
    # Fallback for documentation examples
    LoggingAdapter = None
    AWSProviderConfig = None
    AWSProviderStrategy = None

from orb.providers.base.strategy import (
    AggregationPolicy,
    CompositeProviderStrategy,
    CompositionConfig,
    CompositionMode,
    FallbackConfig,
    FallbackMode,
    FallbackProviderStrategy,
    HealthCheckMode,
    LoadBalancingAlgorithm,
    LoadBalancingConfig,
    LoadBalancingProviderStrategy,
    ProviderCapabilities,
    ProviderHealthStatus,
    ProviderOperation,
    ProviderOperationType,
    ProviderResult,
    ProviderStrategy,
)

# =============================================================================
# EXAMPLE 1: CREATING A NEW PROVIDER (Provider1)
# =============================================================================


class Provider1Config:
    """Configuration for Provider1 cloud service."""

    def __init__(self, api_endpoint: str, api_key: str, region: str = "us-east-1"):
        self.api_endpoint = api_endpoint
        self.api_key = api_key
        self.region = region


class Provider1Strategy(ProviderStrategy):
    """
    Example implementation of a new cloud provider strategy.

    This demonstrates how to create a new provider that integrates
    with the strategy pattern system.
    """

    def __init__(self, config: Provider1Config, logger=None, name: str = "provider1"):
        """Initialize Provider1Strategy with configuration, logger and instance name."""
        from orb.config.schemas.provider_base import BaseProviderConfig

        super().__init__(BaseProviderConfig(provider_type="provider1"))
        self._config = config
        self._name = name
        self._logger = logger or LoggingAdapter(name)
        self._client = None

    @property
    def provider_type(self) -> str:
        """Return the provider type identifier."""
        return self._name

    def initialize(self) -> bool:
        """Initialize Provider1 client and connections."""
        try:
            # Simulate Provider1 client initialization
            self._client = self._create_provider1_client()
            self._initialized = True
            self._logger.info(f"Provider1 initialized for region: {self._config.region}")
            return True
        except Exception as e:
            self._logger.error(f"Provider1 initialization failed: {e}")
            return False

    def cleanup(self) -> None:
        """Release the Provider1 client."""
        self._client = None
        self._initialized = False

    @classmethod
    def generate_provider_name(cls, config: dict) -> str:
        """Build a provider name from its components."""
        return f"provider1_{config.get('region', 'us-east-1')}"

    def parse_provider_name(self, provider_name: str) -> dict:
        """Split a provider name back into its components."""
        return {"type": "provider1", "region": provider_name.removeprefix("provider1_")}

    def get_provider_name_pattern(self) -> str:
        """Return the naming pattern for Provider1 providers."""
        return "provider1_{region}"

    def _create_provider1_client(self):
        """Create Provider1 API client (simulated)."""
        # In real implementation, this would create actual API client
        return {
            "endpoint": self._config.api_endpoint,
            "api_key": self._config.api_key,
            "region": self._config.region,
            "connected": True,
        }

    async def execute_operation(self, operation: ProviderOperation) -> ProviderResult:
        """Execute operations using Provider1 API."""
        if not self._initialized:
            return ProviderResult.error_result("Provider1 not initialized", "NOT_INITIALIZED")

        try:
            if operation.operation_type == ProviderOperationType.CREATE_INSTANCES:
                return self._create_instances(operation)
            elif operation.operation_type == ProviderOperationType.TERMINATE_INSTANCES:
                return self._terminate_instances(operation)
            elif operation.operation_type == ProviderOperationType.GET_INSTANCE_STATUS:
                return self._get_instance_status(operation)
            elif operation.operation_type == ProviderOperationType.HEALTH_CHECK:
                return self._health_check(operation)
            elif operation.operation_type == ProviderOperationType.VALIDATE_TEMPLATE:
                return self._validate_template(operation)
            elif operation.operation_type == ProviderOperationType.GET_AVAILABLE_TEMPLATES:
                return self._get_available_templates(operation)
            else:
                return ProviderResult.error_result(
                    f"Unsupported operation: {operation.operation_type}",
                    "UNSUPPORTED_OPERATION",
                )
        except Exception as e:
            return ProviderResult.error_result(
                f"Provider1 operation failed: {e!s}", "PROVIDER1_ERROR"
            )

    def _create_instances(self, operation: ProviderOperation) -> ProviderResult:
        """Create instances using Provider1 API."""
        operation.parameters.get("template_config", {})
        count = operation.parameters.get("count", 1)

        # Simulate Provider1 instance creation
        instance_ids = [f"provider1-{i:04d}" for i in range(1, count + 1)]

        return ProviderResult.success_result(
            {
                "instance_ids": instance_ids,
                "count": len(instance_ids),
                "provider": "provider1",
                "region": self._config.region,
            }
        )

    def _terminate_instances(self, operation: ProviderOperation) -> ProviderResult:
        """Terminate instances using Provider1 API."""
        instance_ids = operation.parameters.get("instance_ids", [])

        # Simulate Provider1 instance termination
        return ProviderResult.success_result(
            {
                "terminated_instances": instance_ids,
                "count": len(instance_ids),
                "provider": "provider1",
            }
        )

    def _get_instance_status(self, operation: ProviderOperation) -> ProviderResult:
        """Get instance status using Provider1 API."""
        instance_ids = operation.parameters.get("instance_ids", [])

        # Simulate Provider1 status query
        status_map = {instance_id: "running" for instance_id in instance_ids}

        return ProviderResult.success_result(
            {"instance_status": status_map, "provider": "provider1"}
        )

    def _health_check(self, operation: ProviderOperation) -> ProviderResult:
        """Perform Provider1 health check."""
        # Simulate health check
        return ProviderResult.success_result(
            {
                "is_healthy": True,
                "provider": "provider1",
                "region": self._config.region,
                "api_endpoint": self._config.api_endpoint,
            }
        )

    def _validate_template(self, operation: ProviderOperation) -> ProviderResult:
        """Validate template for Provider1."""
        template_config = operation.parameters.get("template_config", {})

        # Simulate Provider1 template validation
        errors = []
        warnings = []

        if not template_config.get("instance_type"):
            errors.append("instance_type is required")

        if not template_config.get("image_id"):
            errors.append("image_id is required")

        return ProviderResult.success_result(
            {
                "valid": len(errors) == 0,
                "errors": errors,
                "warnings": warnings,
                "provider": "provider1",
            }
        )

    def _get_available_templates(self, operation: ProviderOperation) -> ProviderResult:
        """Get available templates from Provider1."""
        # Simulate Provider1 template listing
        templates = [
            {
                "template_id": "provider1-web-server",
                "name": "Provider1 Web Server",
                "instance_type": "standard.small",
                "image_id": "provider1-img-001",
            },
            {
                "template_id": "provider1-database",
                "name": "Provider1 Database Server",
                "instance_type": "standard.large",
                "image_id": "provider1-img-002",
            },
        ]

        return ProviderResult.success_result(
            {"templates": templates, "count": len(templates), "provider": "provider1"}
        )

    def get_capabilities(self) -> ProviderCapabilities:
        """Get Provider1 capabilities."""
        return ProviderCapabilities(
            provider_type=self._name,
            supported_operations=[
                ProviderOperationType.CREATE_INSTANCES,
                ProviderOperationType.TERMINATE_INSTANCES,
                ProviderOperationType.GET_INSTANCE_STATUS,
                ProviderOperationType.VALIDATE_TEMPLATE,
                ProviderOperationType.GET_AVAILABLE_TEMPLATES,
                ProviderOperationType.HEALTH_CHECK,
            ],
            features={
                "instance_management": True,
                "auto_scaling": True,
                "load_balancing": False,
                "monitoring": True,
                "regions": ["us-east-1", "us-west-2", "eu-west-1"],
                "instance_types": [
                    "standard.small",
                    "standard.medium",
                    "standard.large",
                ],
                "max_instances_per_request": 50,
                "supports_spot_instances": False,
                "supports_reserved_instances": True,
            },
            limitations={
                "max_concurrent_requests": 20,
                "rate_limit_per_second": 5,
                "max_instance_lifetime_hours": 2160,  # 90 days
            },
            performance_metrics={
                "typical_create_time_seconds": 45,
                "typical_terminate_time_seconds": 20,
                "health_check_timeout_seconds": 5,
            },
        )

    def check_health(self) -> ProviderHealthStatus:
        """Check Provider1 service health."""
        start_time = time.time()

        try:
            if not self._client or not self._client.get("connected"):
                return ProviderHealthStatus.unhealthy("Provider1 client not connected")

            # Simulate health check API call
            time.sleep(0.05)  # Simulate network delay

            response_time_ms = (time.time() - start_time) * 1000

            return ProviderHealthStatus.healthy(
                f"Provider1 healthy - Region: {self._config.region}", response_time_ms
            )

        except Exception as e:
            response_time_ms = (time.time() - start_time) * 1000
            return ProviderHealthStatus.unhealthy(
                f"Provider1 health check failed: {e!s}",
                {"error": str(e), "response_time_ms": response_time_ms},
            )


def aws_credentials_available(profile: str) -> bool:
    """Return True when boto3 can resolve credentials for the profile.

    The AWS strategy is always constructed, but it only initializes and executes
    operations when credentials exist, so the examples never reach AWS without them.
    """
    try:
        import boto3
        from botocore.exceptions import BotoCoreError

        try:
            return boto3.Session(profile_name=profile).get_credentials() is not None
        except BotoCoreError:
            return False
    except ImportError:
        return False


# =============================================================================
# EXAMPLE 2: RUNTIME PROVIDER SWITCHING
# =============================================================================


async def example_runtime_switching():
    """Demonstrate runtime provider switching."""
    logger.info("Runtime Example: Runtime Provider Switching")
    logger.info("-" * 40)

    aws_config = AWSProviderConfig(region="us-east-1", profile="default")
    aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))

    provider1_config = Provider1Config(
        api_endpoint="https://api.provider1.com",
        api_key="test-key-123",
        region="us-east-1",
    )
    provider1_strategy = Provider1Strategy(provider1_config)
    provider2_strategy = Provider1Strategy(provider1_config, name="provider2")

    # Strategies are plain objects: switching providers is choosing a different one
    strategies = {
        provider1_strategy.provider_type: provider1_strategy,
        provider2_strategy.provider_type: provider2_strategy,
    }
    if aws_credentials_available(aws_config.profile):
        strategies[aws_strategy.provider_type] = aws_strategy
    else:
        logger.info("SKIP AWS execution: no AWS credentials configured")

    for strategy in strategies.values():
        strategy.initialize()

    logger.info(f"Available providers: {list(strategies)}")

    operation = ProviderOperation(
        operation_type=ProviderOperationType.GET_AVAILABLE_TEMPLATES, parameters={}
    )

    for provider_type, strategy in strategies.items():
        logger.info(f"\n* Executing with {provider_type}:")
        result = await strategy.execute_operation(operation)
        count = len(result.data.get("templates", [])) if result.data else 0
        logger.info(f"Result: {result.success}, Templates: {count}")

    logger.info("\nHealth:")
    for provider_type, strategy in strategies.items():
        health = strategy.check_health()
        logger.info(f"  {provider_type}: {'PASS' if health.is_healthy else 'FAIL'}")


# =============================================================================
# EXAMPLE 3: LOAD BALANCING SETUP
# =============================================================================


async def example_load_balancing():
    """Demonstrate load balancing across multiple providers."""
    logger.info("\nLoad Balancing Example: Load Balancing")
    logger.info("-" * 40)

    aws_config = AWSProviderConfig(region="us-east-1", profile="default")
    aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))

    provider1_config = Provider1Config(
        api_endpoint="https://api.provider1.com", api_key="test-key-123"
    )
    strategies = [
        Provider1Strategy(provider1_config),
        Provider1Strategy(provider1_config, name="provider2"),
    ]
    if aws_credentials_available(aws_config.profile):
        strategies.insert(0, aws_strategy)
    else:
        logger.info("SKIP AWS execution: no AWS credentials configured")

    lb_config = LoadBalancingConfig(
        algorithm=LoadBalancingAlgorithm.WEIGHTED_ROUND_ROBIN,
        health_check_mode=HealthCheckMode.HYBRID,
        max_connections_per_strategy=10,
    )

    # Weights are keyed by provider type; unlisted providers default to 1.0
    weights = {"aws": 0.5, "provider1": 0.3, "provider2": 0.2}

    load_balancer = LoadBalancingProviderStrategy(
        logger=LoggingAdapter("examples"),
        strategies=strategies,
        weights=weights,
        config=lb_config,
    )
    load_balancer.initialize()

    logger.info(f"Load balancer created with algorithm: {lb_config.algorithm.value}")
    logger.info(f"Weights: {weights}")

    operation = ProviderOperation(operation_type=ProviderOperationType.HEALTH_CHECK, parameters={})

    logger.info("\n* Executing 10 operations:")
    for i in range(10):
        result = await load_balancer.execute_operation(operation)
        logger.info(f"  Operation {i + 1}: {'PASS' if result.success else 'FAIL'}")

    logger.info("\nMetrics Load Balancer Statistics:")
    for strategy_type, metrics in load_balancer.get_stats().items():
        logger.info(f"  {strategy_type}:")
        logger.info(f"    Requests: {metrics['total_requests']}")
        logger.info(f"    Success Rate: {metrics['success_rate']:.1f}%")
        logger.info(f"    Avg Response Time: {metrics['average_response_time']:.1f}ms")
        logger.info(f"    Healthy: {'PASS' if metrics['is_healthy'] else 'FAIL'}")


# =============================================================================
# EXAMPLE 4: FALLBACK AND RESILIENCE
# =============================================================================


async def example_fallback_resilience():
    """Demonstrate fallback and resilience patterns."""
    logger.info("\nResilience Example: Fallback and Resilience")
    logger.info("-" * 40)

    aws_config = AWSProviderConfig(region="us-east-1", profile="default")
    aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))

    provider1_config = Provider1Config(
        api_endpoint="https://api.provider1.com", api_key="test-key-123"
    )
    provider1_strategy = Provider1Strategy(provider1_config)
    provider2_strategy = Provider1Strategy(provider1_config, name="provider2")

    # AWS is the primary when credentials exist; otherwise Provider1 takes that role
    if aws_credentials_available(aws_config.profile):
        primary_strategy, fallbacks = aws_strategy, [provider1_strategy]
    else:
        logger.info("SKIP AWS execution: no AWS credentials configured")
        primary_strategy, fallbacks = provider1_strategy, [provider2_strategy]

    fallback_config = FallbackConfig(
        mode=FallbackMode.CIRCUIT_BREAKER,
        max_retries=2,
        circuit_breaker_threshold=3,
        circuit_breaker_timeout_seconds=30.0,
        enable_graceful_degradation=True,
    )

    fallback_strategy = FallbackProviderStrategy(
        logger=LoggingAdapter("examples"),
        primary_strategy=primary_strategy,
        fallback_strategies=fallbacks,
        config=fallback_config,
    )
    fallback_strategy.initialize()

    logger.info("Fallback strategy created:")
    logger.info(f"  Mode: {fallback_config.mode.value}")
    logger.info(f"  Primary: {primary_strategy.provider_type}")
    logger.info(f"  Fallbacks: {[s.provider_type for s in fallback_strategy.fallback_strategies]}")

    operation = ProviderOperation(operation_type=ProviderOperationType.HEALTH_CHECK, parameters={})

    logger.info("\n* Executing operations with fallback:")
    for i in range(5):
        result = await fallback_strategy.execute_operation(operation)
        current_provider = fallback_strategy.current_strategy.provider_type
        logger.info(
            f"  Operation {i + 1}: {current_provider} ({'PASS' if result.success else 'FAIL'})"
        )

    logger.info("\nMetrics Circuit Breaker Metrics:")
    metrics = fallback_strategy.circuit_metrics
    logger.info(f"  State: {metrics['state']}")
    logger.info(f"  Total Requests: {metrics['total_requests']}")
    logger.info(f"  Failure Rate: {metrics['failure_rate']:.1f}%")
    logger.info(f"  Failure Count: {metrics['failure_count']}")


# =============================================================================
# EXAMPLE 5: MULTI-PROVIDER COMPOSITION
# =============================================================================


async def example_multi_provider_composition():
    """Demonstrate multi-provider composition for complex scenarios."""
    logger.info("\nRuntime Example: Multi-Provider Composition")
    logger.info("-" * 40)

    aws_config = AWSProviderConfig(region="us-east-1", profile="default")
    aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))

    provider1_config = Provider1Config(
        api_endpoint="https://api.provider1.com", api_key="test-key-123"
    )
    strategies = [
        Provider1Strategy(provider1_config),
        Provider1Strategy(provider1_config, name="provider2"),
    ]
    if aws_credentials_available(aws_config.profile):
        strategies.insert(0, aws_strategy)
    else:
        logger.info("SKIP AWS execution: no AWS credentials configured")

    composition_config = CompositionConfig(
        mode=CompositionMode.PARALLEL,
        aggregation_policy=AggregationPolicy.MERGE_ALL,
        max_concurrent_operations=5,
        timeout_seconds=10.0,
        min_success_count=1,
    )

    composite_strategy = CompositeProviderStrategy(
        logger=LoggingAdapter("examples"),
        strategies=strategies,
        config=composition_config,
    )
    composite_strategy.initialize()

    logger.info("Composite strategy created:")
    logger.info(f"  Mode: {composition_config.mode.value}")
    logger.info(f"  Aggregation: {composition_config.aggregation_policy.value}")
    logger.info(f"  Providers: {list(composite_strategy.composed_strategies.keys())}")

    operation = ProviderOperation(
        operation_type=ProviderOperationType.GET_AVAILABLE_TEMPLATES, parameters={}
    )

    logger.info("\n* Executing parallel operation:")
    start_time = time.time()
    result = await composite_strategy.execute_operation(operation)
    elapsed_ms = (time.time() - start_time) * 1000

    logger.info(f"  Result: {'PASS' if result.success else 'FAIL'}")
    logger.info(f"  Execution time: {elapsed_ms:.1f}ms")
    logger.info(f"  Contributing: {(result.metadata or {}).get('contributing_strategies', [])}")

    if result.success and isinstance(result.data, dict):
        logger.info(f"  Merged templates: {len(result.data.get('templates', []))}")


# =============================================================================
# EXAMPLE 6: PRODUCTION MONITORING SETUP
# =============================================================================


async def example_production_monitoring():
    """Demonstrate production monitoring and alerting setup."""
    logger.info("\nMetrics Example: Production Monitoring")
    logger.info("-" * 40)

    aws_config = AWSProviderConfig(region="us-east-1", profile="default")
    aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))

    provider1_config = Provider1Config(
        api_endpoint="https://api.provider1.com", api_key="test-key-123"
    )
    strategies = [
        Provider1Strategy(provider1_config),
        Provider1Strategy(provider1_config, name="provider2"),
    ]
    if aws_credentials_available(aws_config.profile):
        strategies.insert(0, aws_strategy)
    else:
        logger.info("SKIP AWS execution: no AWS credentials configured")

    # The load balancer records per-provider request statistics as it routes
    load_balancer = LoadBalancingProviderStrategy(
        logger=LoggingAdapter("examples"),
        strategies=strategies,
        config=LoadBalancingConfig(algorithm=LoadBalancingAlgorithm.ROUND_ROBIN),
    )
    load_balancer.initialize()

    operation = ProviderOperation(operation_type=ProviderOperationType.HEALTH_CHECK, parameters={})

    logger.info("* Generating sample metrics...")
    for _ in range(10):
        await load_balancer.execute_operation(operation)

    logger.info("\nMetrics Provider Monitoring Dashboard:")
    logger.info(f"{'Provider':<12} {'Health':<8} {'Ops':<6} {'Success':<8} {'Avg RT':<8}")
    logger.info("-" * 50)

    stats = load_balancer.get_stats()
    for strategy in strategies:
        strategy_type = strategy.provider_type
        health = strategy.check_health()
        metrics = stats[strategy_type]
        logger.info(
            f"{strategy_type:<12} {'PASS' if health.is_healthy else 'FAIL':<8} "
            f"{metrics['total_requests']:<6} {metrics['success_rate']:<7.1f}% "
            f"{metrics['average_response_time']:<7.1f}ms"
        )

    logger.info("\nAlert Alerting Conditions:")
    for strategy in strategies:
        strategy_type = strategy.provider_type
        health = strategy.check_health()
        metrics = stats[strategy_type]

        alerts = []
        if not health.is_healthy:
            alerts.append("UNHEALTHY")
        if metrics["success_rate"] < 95.0:
            alerts.append("LOW_SUCCESS_RATE")
        if metrics["average_response_time"] > 1000:
            alerts.append("HIGH_RESPONSE_TIME")

        if alerts:
            logger.info(f"  Warning  {strategy_type}: {', '.join(alerts)}")
        else:
            logger.info(f"  PASS {strategy_type}: All metrics normal")


# =============================================================================
# EXAMPLE 7: CONFIGURATION-DRIVEN SETUP
# =============================================================================


async def example_configuration_driven_setup():
    """Demonstrate configuration-driven provider setup."""
    logger.info("\nConfiguration Example: Configuration-Driven Setup")
    logger.info("-" * 40)

    # Example configuration (would typically be loaded from file)
    config = {
        "provider": {
            "providers": {
                "aws": {"region": "us-east-1", "profile": "default", "enabled": True},
                "provider1": {
                    "api_endpoint": "https://api.provider1.com",
                    "api_key": "test-key-123",
                    "region": "us-east-1",
                    "enabled": True,
                },
                "provider2": {
                    "api_endpoint": "https://api.provider2.com",
                    "api_key": "test-key-456",
                    "region": "eu-west-1",
                    "enabled": True,
                },
            },
            "load_balancing": {
                "enabled": True,
                "algorithm": "weighted_round_robin",
                "weights": {"aws": 0.5, "provider1": 0.3, "provider2": 0.2},
            },
        }
    }

    logger.info("Config Configuration loaded:")
    logger.info(json.dumps(config["provider"], indent=2))

    providers = config["provider"]["providers"]
    strategies = []

    if providers["aws"]["enabled"]:
        aws_config = AWSProviderConfig(
            region=providers["aws"]["region"], profile=providers["aws"]["profile"]
        )
        aws_strategy = AWSProviderStrategy(aws_config, LoggingAdapter("examples"))
        if aws_credentials_available(aws_config.profile):
            strategies.append(aws_strategy)
            logger.info("PASS AWS provider configured")
        else:
            logger.info("SKIP AWS execution: no AWS credentials configured")

    for name in ("provider1", "provider2"):
        if providers[name]["enabled"]:
            provider_config = Provider1Config(
                api_endpoint=providers[name]["api_endpoint"],
                api_key=providers[name]["api_key"],
                region=providers[name]["region"],
            )
            strategies.append(Provider1Strategy(provider_config, name=name))
            logger.info(f"PASS {name} configured")

    if config["provider"]["load_balancing"]["enabled"]:
        lb_config = LoadBalancingConfig(
            algorithm=LoadBalancingAlgorithm(config["provider"]["load_balancing"]["algorithm"])
        )

        load_balancer = LoadBalancingProviderStrategy(
            logger=LoggingAdapter("examples"),
            strategies=strategies,
            weights=config["provider"]["load_balancing"]["weights"],
            config=lb_config,
        )
        load_balancer.initialize()
        logger.info(f"PASS Load balancing configured with {lb_config.algorithm.value}")

        operation = ProviderOperation(
            operation_type=ProviderOperationType.HEALTH_CHECK, parameters={}
        )
        result = await load_balancer.execute_operation(operation)
        logger.info(f"PASS System test: {'PASS' if result.success else 'FAIL'}")


# =============================================================================
# MAIN EXECUTION
# =============================================================================


async def main():
    """Run every example in order."""
    await example_runtime_switching()
    await example_load_balancing()
    await example_fallback_resilience()
    await example_multi_provider_composition()
    await example_production_monitoring()
    await example_configuration_driven_setup()


if __name__ == "__main__":
    logger.info("Provider Strategy Provider Strategy Pattern - Usage Examples")
    logger.info("=" * 60)

    try:
        asyncio.run(main())

        logger.info("\nSuccess All examples completed successfully!")
        logger.info("\nSummary Key Takeaways:")
        logger.info("  • Easy to add new providers by implementing ProviderStrategy")
        logger.info("  • Runtime switching enables dynamic provider selection")
        logger.info("  • Load balancing optimizes performance across providers")
        logger.info("  • Fallback strategies ensure high availability")
        logger.info("  • Composition enables complex multi-provider scenarios")
        logger.info("  • Configuration-driven setup simplifies deployment")

    except Exception as e:
        logger.info(f"\nFAIL Example execution failed: {e}")
        import traceback

        traceback.print_exc()
