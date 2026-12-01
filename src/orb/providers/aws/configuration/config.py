"""AWS provider configuration - single source of truth."""

import json
import logging
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from orb.config.schemas.provider_base import BaseProviderConfig
from orb.config.utils.env_expansion import reject_unexpanded_placeholder
from orb.providers.aws.configuration.batch_sizes_config import AWSBatchSizesConfig
from orb.providers.aws.configuration.naming_config import AWSNamingConfig
from orb.providers.aws.domain.template.value_objects import ProviderApi
from orb.providers.aws.storage.config import AWSStorageConfig

logger = logging.getLogger(__name__)


class HandlerCapabilityConfig(BaseModel):
    """Handler capability configuration."""

    ec2_fleet: bool = Field(True, description="Enable EC2 Fleet handler")
    spot_fleet: bool = Field(True, description="Enable Spot Fleet handler")
    asg: bool = Field(True, description="Enable Auto Scaling Group handler")
    run_instances: bool = Field(True, description="Enable Run Instances handler")


class HandlerDefaultsConfig(BaseModel):
    """Handler defaults configuration."""

    default_handler: str = Field("EC2Fleet", description="Default handler to use")

    @field_validator("default_handler")
    @classmethod
    def validate_default_handler(cls, v: str) -> str:
        """Reject values that are not valid ProviderApi registry keys."""
        try:
            ProviderApi(v)
        except ValueError:
            valid = [m.value for m in ProviderApi]
            raise ValueError(
                f"default_handler {v!r} is not a valid ProviderApi value; expected one of {valid}"
            )
        return v


class LaunchTemplateConfiguration(BaseModel):
    """Launch template configuration."""

    create_per_request: bool = Field(True, description="Create launch template per request")
    naming_strategy: str = Field("request_based", description="Launch template naming strategy")
    version_strategy: str = Field("incremental", description="Launch template version strategy")
    reuse_existing: bool = Field(True, description="Reuse existing launch templates")
    cleanup_old_versions: bool = Field(False, description="Cleanup old launch template versions")
    max_versions_per_template: int = Field(10, description="Maximum versions per launch template")
    on_update_failure: Literal["fail", "warn", "warn_on_iam_denial"] = Field(
        "warn_on_iam_denial",
        description=(
            "Behaviour when CreateLaunchTemplateVersion fails for an existing "
            "launch_template_id with overrides. fail: propagate all errors. "
            "warn: log a warning and fall back to the existing LT for any "
            "ClientError on CreateLaunchTemplateVersion; other errors (tagging, "
            "non-AWS exceptions) propagate. warn_on_iam_denial: like warn, but "
            "bounded to IAM-denial codes "
            "(UnauthorizedOperation/AccessDenied/AccessDeniedException); any "
            "other error propagates."
        ),
    )


class TaggingConfiguration(BaseModel):
    """Tagging configuration."""

    on_tag_failure: Literal["warn", "fail"] = Field(
        "warn", description="Behaviour when resource tagging fails: warn or fail"
    )


class HandlersConfig(BaseModel):
    """Handlers configuration."""

    capabilities: HandlerCapabilityConfig = Field(default_factory=HandlerCapabilityConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    defaults: HandlerDefaultsConfig = Field(default_factory=HandlerDefaultsConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable

    # Legacy fields for backward compatibility
    ec2_fleet: bool = Field(True, description="Enable EC2 Fleet handler (legacy)")
    spot_fleet: bool = Field(True, description="Enable Spot Fleet handler (legacy)")
    asg: bool = Field(True, description="Enable Auto Scaling Group handler (legacy)")
    run_instances: bool = Field(True, description="Enable Run Instances handler (legacy)")

    @model_validator(mode="after")
    def sync_legacy_fields(self) -> "HandlersConfig":
        """Keep the legacy flags and ``capabilities`` consistent.

        Only explicitly configured values are propagated, so a default never
        overwrites a value the operator set on the other side. Setting both
        sides to different values is ambiguous and rejected.
        """
        for name in HandlerCapabilityConfig.model_fields:
            legacy_set = name in self.model_fields_set
            capability_set = name in self.capabilities.model_fields_set
            # getattr: name is data, it iterates HandlerCapabilityConfig.model_fields
            legacy = getattr(self, name)
            capability = getattr(self.capabilities, name)
            if legacy == capability:
                continue
            if legacy_set and capability_set:
                raise ValueError(
                    f"handlers.{name}={legacy} conflicts with handlers.capabilities.{name}="
                    f"{capability}; set only one of them"
                )
            if legacy_set:
                object.__setattr__(self.capabilities, name, legacy)
            else:
                object.__setattr__(self, name, capability)

        return self


class AWSProviderConfig(BaseSettings, BaseProviderConfig):
    """Complete AWS provider configuration - single source of truth.

    This class consolidates all AWS configuration needs:
    - Schema validation for JSON/YAML config files
    - Runtime configuration for AWS provider implementation
    - Authentication, service settings, and legacy Symphony compatibility
    - Environment variable support with ORB_AWS_ prefix
    """

    model_config = SettingsConfigDict(
        env_prefix="ORB_AWS_",
        case_sensitive=False,
        populate_by_name=True,
        env_nested_delimiter="__",  # Enable nested environment variables
        extra="allow",
        hide_input_in_errors=True,
    )

    # Provider identification (from BaseProviderConfig)
    provider_type: str = "aws"

    # AWS Authentication
    profile: Optional[str] = Field(None, description="AWS profile")
    role_arn: Optional[str] = Field(None, description="AWS role ARN")
    access_key_id: Optional[SecretStr] = Field(
        None,
        description=(
            "AWS access key ID. Stored as SecretStr so the value is never exposed "
            "in repr() or log output. Call .get_secret_value() to pass to boto3."
        ),
    )
    secret_access_key: Optional[SecretStr] = Field(
        None,
        description=(
            "AWS secret access key. Stored as SecretStr so the value is never exposed "
            "in repr() or log output. Call .get_secret_value() to pass to boto3."
        ),
    )
    session_token: Optional[str] = Field(None, description="AWS session token")

    @field_validator("secret_access_key", mode="after")
    @classmethod
    def _reject_unexpanded_secret_access_key(cls, v: Optional[SecretStr]) -> Optional[SecretStr]:
        """Fail when the secret access key still holds a ``${VAR}`` placeholder."""
        if v is not None:
            reject_unexpanded_placeholder(v.get_secret_value(), "secret_access_key")
        return v

    @field_validator("session_token", mode="after")
    @classmethod
    def _reject_unexpanded_session_token(cls, v: Optional[str]) -> Optional[str]:
        """Fail when the session token still holds a ``${VAR}`` placeholder."""
        return reject_unexpanded_placeholder(v, "session_token")

    # AWS Settings
    region: str = Field("us-east-1", description="AWS region")
    endpoint_url: Optional[str] = Field(None, description="AWS endpoint URL")
    aws_max_retries: int = Field(
        3,
        description="Maximum number of retries for AWS API calls",
        validation_alias="max_retries",
    )
    aws_read_timeout: int = Field(
        30,
        description="Read timeout for AWS API calls in seconds",
        validation_alias="timeout",
    )

    # AWS Services
    service_role_spot_fleet: str = Field(
        "AWSServiceRoleForEC2SpotFleet", description="Service role for Spot Fleet"
    )
    # Handler configuration
    handlers: HandlersConfig = Field(default_factory=HandlersConfig)  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable

    # Launch template configuration
    launch_template: LaunchTemplateConfiguration = Field(
        default_factory=LaunchTemplateConfiguration  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    )

    # Tagging configuration
    tagging: TaggingConfiguration = Field(
        default_factory=TaggingConfiguration  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
    )

    spot_placement_score_enabled: bool = Field(
        False,
        description="Rank a template's subnets by EC2 spot placement score before one-shot launches",
    )

    # AWS-specific batch sizes configuration
    batch_sizes: AWSBatchSizesConfig = Field(
        default_factory=AWSBatchSizesConfig,  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="Batch sizes for AWS EC2 API operations",
    )

    # AWS-specific naming patterns configuration
    naming: AWSNamingConfig = Field(
        default_factory=AWSNamingConfig,  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="Regex patterns for validating AWS resource IDs",
    )

    # AWS storage backend configuration
    storage: AWSStorageConfig = Field(
        default_factory=AWSStorageConfig,  # type: ignore[call-arg]  # pydantic accepts a model class as default_factory; the checker wants a plain callable
        description="AWS storage backend configuration",
    )

    # Symphony/Legacy configuration fields
    credential_file: Optional[str] = Field(None, description="Path to AWS credentials file")
    key_file: Optional[str] = Field(None, description="Path to directory containing key pair files")
    proxy_host: Optional[str] = Field(None, description="Proxy server hostname")
    proxy_port: Optional[int] = Field(None, description="Proxy server port")
    aws_connect_timeout: int = Field(
        10,
        description="Connection timeout in seconds",
    )
    request_retry_attempts: int = Field(
        3,
        ge=0,
        description=(
            "Retries ORB makes for a failed EC2 and Auto Scaling call that changes "
            "state (total calls = value + 1). botocore retries are disabled for those "
            "clients, so this is the whole retry budget. Only throttling and "
            "transient errors are retried."
        ),
    )
    instance_pending_timeout_sec: int = Field(
        180, description="Timeout for pending instances in seconds"
    )
    describe_request_retry_attempts: int = Field(
        2,
        ge=0,
        description=(
            "Retries ORB makes for a failed read-only EC2 and Auto Scaling call "
            "(total calls = value + 1). botocore retries are disabled for those "
            "clients, so this is the whole retry budget."
        ),
    )
    describe_request_interval: int = Field(0, description="Delay between retries in milliseconds")

    @field_validator("handlers", mode="before")
    @classmethod
    def parse_handlers_json(cls, v):
        """Parse handlers configuration from JSON string if needed."""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return v
        return v

    @field_validator("storage", mode="before")
    @classmethod
    def parse_storage_json(cls, v: Any) -> Any:
        """Parse storage configuration from JSON string if needed."""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON for storage config: {e}") from e
        return v

    @field_validator("launch_template", mode="before")
    @classmethod
    def parse_launch_template_json(cls, v):
        """Parse launch template configuration from JSON string if needed."""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return v
        return v

    @model_validator(mode="before")
    @classmethod
    def normalize_connect_timeout(cls, data: Any) -> Any:
        """Normalize legacy connection timeout fields to seconds."""
        if not isinstance(data, dict):
            return data

        if "aws_connect_timeout" in data:
            return data

        raw_timeout = None
        legacy_key = None
        if "aws_connection_timeout" in data:
            raw_timeout = data.get("aws_connection_timeout")
            legacy_key = "aws_connection_timeout"
        elif "connection_timeout_ms" in data:
            raw_timeout = data.get("connection_timeout_ms")
            legacy_key = "connection_timeout_ms"

        if raw_timeout is None:
            return data

        # Operator-facing config-key deprecation (see docs deprecation.md Pattern 2):
        # this runs on a deserialised config dict, so the signal must reach
        # operators via logger.warning — a DeprecationWarning is filtered in
        # production and never surfaces.
        logger.warning(
            "AWS provider config key '%s' is deprecated; use 'aws_connect_timeout' "
            "(seconds) instead.",
            legacy_key,
        )

        updated = dict(data)
        try:
            updated["aws_connect_timeout"] = int(float(raw_timeout) / 1000)
        except Exception as e:
            logger.debug(
                "Could not convert legacy timeout %r to seconds; passing value "
                "through unchanged: %s",
                raw_timeout,
                e,
            )
            updated["aws_connect_timeout"] = raw_timeout

        return updated

    @model_validator(mode="after")
    def validate_proxy_config(self) -> "AWSProviderConfig":
        """
        Validate proxy configuration.

        Returns:
            Validated model

        Raises:
            ValueError: If proxy_host is specified but proxy_port is not
        """
        if self.proxy_host and self.proxy_port is None:
            raise ValueError("proxy_port is required when proxy_host is specified")
        return self
