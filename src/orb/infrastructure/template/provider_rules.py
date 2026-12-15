"""Provider rules for a template row.

Resolves which provider type a template row belongs to and runs that
provider's registered validator over it.  Used when a template is validated on
request and when templates are loaded.
"""

from typing import Any, Optional

from pydantic import ValidationError as PydanticValidationError

from orb.domain.base.ports.logging_port import LoggingPort
from orb.infrastructure.scheduler.base.canonical_fields import machine_types_from_hostfactory
from orb.infrastructure.scheduler.hostfactory.deprecated_field_aliases import (
    CANONICAL_TO_DEPRECATED_FIELDS,
)

# Provider types whose rules a template must satisfy to load.
_ENFORCED_AT_LOAD = frozenset({"aws", "azure", "gcp", "k8s", "oci"})

# Types a row may take from the file it sits in when it names nothing itself.
# AWS rows without a name are not judged, whatever file they are in.
_FILE_TYPES = frozenset({"azure", "gcp", "k8s", "oci"})

# Fields only a k8s template defines, matched on normalised keys (lowercase, no
# underscores) so snake_case and camelCase rows both hit.  Generic names such as
# env, command or annotations are left out: they say nothing about the provider.
K8S_FIELDS = frozenset(
    {
        "namespace",
        "namespaces",
        "node_selector",
        "tolerations",
        "runtime_class",
        "image_pull_secret",
        "resource_requests",
        "resource_limits",
        "volume_mounts",
        "service_account",
        "service_name",
        "priority_class_name",
        "termination_grace_period_seconds",
        "restart_policy",
        "readiness_probe",
        "liveness_probe",
        "security_context",
        "ttl_seconds_after_finished",
        "active_deadline_seconds",
        "pod_spec_override",
        "native_spec",
        "completions",
        "parallelism",
    }
)

# Fields only an OCI template defines (``shape`` is the OCI input name).
OCI_FIELDS = frozenset(
    {
        "compartment_id",
        "availability_domain",
        "compute_cluster_id",
        "shape",
        "shape_config",
        "ocpus",
        "memory_gbs",
        "boot_volume_gbs",
        "boot_volume_vpus_per_gb",
        "preemptible_preserve_boot_volume",
        "instance_options",
    }
)


def _normalise_key(key: Any) -> str:
    return str(key).replace("_", "").lower()


_K8S_KEYS = frozenset(_normalise_key(k) for k in K8S_FIELDS)
_OCI_KEYS = frozenset(_normalise_key(k) for k in OCI_FIELDS)


def inferred_type(row: dict[str, Any]) -> Optional[str]:
    """``k8s`` or ``oci`` when only that family's own fields appear in the row, else None."""
    keys = {_normalise_key(k) for k in row}
    k8s, oci = bool(keys & _K8S_KEYS), bool(keys & _OCI_KEYS)
    if k8s and not oci:
        return "k8s"
    if oci and not k8s:
        return "oci"
    return None


def rejection_reason(error: Exception) -> str:
    """One-line reason for a template conversion failure."""
    if isinstance(error, PydanticValidationError):
        parts = [
            f"{'.'.join(str(p) for p in item['loc']) or 'template'}: {item['msg']}"
            for item in error.errors()
        ]
        if parts:
            return "; ".join(parts)
    return str(error)


class ProviderTemplateRules:
    """Apply the registered provider validator to a template row.

    Every failure of the rules machinery itself (no registry, no matching
    instance, a validator that raises) yields no errors, so only a row that
    breaks a provider rule is ever reported.
    """

    # Map a template's provider_api to the registered provider-type key so the
    # correct provider validator factory is selected.
    PROVIDER_API_TO_TYPE: dict[str, str] = {
        "Pod": "k8s",
        "Deployment": "k8s",
        "StatefulSet": "k8s",
        "Job": "k8s",
        "EC2Fleet": "aws",
        "SpotFleet": "aws",
        "ASG": "aws",
        "RunInstances": "aws",
        "MicroVM": "aws",
        "OCICompute": "oci",
        "VMSS": "azure",
        "VMSSUniform": "azure",
        "CycleCloud": "azure",
        "MIG": "gcp",
    }

    # Types whose validators are applied only when the row names its type or API.
    # Resolving a type from the provider configuration is for the other types.
    UNCHANGED_TYPES: frozenset[str] = frozenset({"k8s", "oci"})

    # Types whose validators read the row as written, so it is not renamed first.
    AS_WRITTEN_TYPES: frozenset[str] = frozenset({"aws"})

    def __init__(self, registry: Any, config_manager: Any, logger: LoggingPort) -> None:
        self._registry = registry
        self._config_manager = config_manager
        self._logger = logger

    @classmethod
    def declared_type(cls, row: dict[str, Any]) -> Optional[str]:
        """Provider type the row states itself: its stamp, else the one its API implies."""
        provider_api = row.get("providerApi") or row.get("provider_api")
        declared = (
            row.get("providerType")
            or row.get("provider_type")
            or cls.PROVIDER_API_TO_TYPE.get(str(provider_api or ""))
        )
        return str(declared) if declared else None

    @staticmethod
    def to_internal_fields(provider_type: str, row: Any) -> Any:
        """Map a HostFactory (camelCase) row to internal snake_case field names.

        Keys already in internal form pass through, so mixed rows are fine.
        """
        if not isinstance(row, dict):
            return row
        from orb.infrastructure.scheduler.hostfactory.field_mapper import HostFactoryFieldMapper
        from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import (
            FieldMappingRegistry,
        )

        mapped = HostFactoryFieldMapper(provider_type).map_input_fields(row)
        # As on load: normalise vmType/vmTypes, then let the provider fill its native
        # names from the canonical ones.  Provider defaults are not added: the
        # validators check the row as written.
        mapped.update(machine_types_from_hostfactory(row))
        adapter = FieldMappingRegistry.get_or_none(provider_type)
        # Adapters written before this hook need not define it.
        derive = getattr(adapter, "derive_native_names", None)
        mapped = derive(mapped) if derive else mapped
        # A loaded row also carries each canonical name under its deprecated alias
        # (the template seam); the provider models take only the canonical one.
        for canonical, deprecated in CANONICAL_TO_DEPRECATED_FIELDS.items():
            if canonical in mapped:
                mapped.pop(deprecated, None)
        return mapped

    def _enabled_instances(self) -> list[Any]:
        """Enabled provider instances from configuration; empty when unreadable."""
        try:
            provider_config = self._config_manager.get_provider_config()
            return [
                p
                for p in (getattr(provider_config, "providers", None) or [])
                if getattr(p, "enabled", True)
            ]
        except Exception as exc:
            self._logger.debug("Could not read provider instances: %s", type(exc).__name__)
            return []

    def resolve_type(self, row: dict[str, Any], allow_single_instance: bool) -> Optional[str]:
        """Resolve a row's provider type.

        The stamped type, then the API map, then ``provider_name`` selecting an
        enabled instance.  Only with ``allow_single_instance``, a deployment with
        exactly one enabled instance has one answer for a row that names nothing.
        Types in ``UNCHANGED_TYPES`` are never resolved from configuration.
        """
        declared = self.declared_type(row)
        if declared:
            return declared
        instances = self._enabled_instances()
        name = row.get("providerName") or row.get("provider_name")
        named = next((p for p in instances if name and getattr(p, "name", None) == name), None)
        resolved = getattr(named, "type", None)
        if not resolved and allow_single_instance and len(instances) == 1:
            resolved = getattr(instances[0], "type", None)
        if not resolved or str(resolved) in self.UNCHANGED_TYPES:
            return None
        return str(resolved)

    def _create_validator(self, provider_type: str, row: dict[str, Any]) -> Any:
        """Create the validator for ``provider_type``, or None.

        k8s and OCI factories ignore configuration and keep the one-argument
        call.  Other types get the config of the instance the row names, else
        the first enabled instance of that type.
        """
        if provider_type in self.UNCHANGED_TYPES:
            return self._registry.create_validator(provider_type)

        instances = [
            p for p in self._enabled_instances() if getattr(p, "type", None) == provider_type
        ]
        name = row.get("providerName") or row.get("provider_name")
        instance = next((p for p in instances if getattr(p, "name", None) == name), None)
        instance = instance or (instances[0] if instances else None)
        if instance is None:
            self._logger.warning(
                "No enabled %s provider instance; provider rules not applied", provider_type
            )
            return None
        validator = self._registry.create_validator(
            provider_type, getattr(instance, "config", None)
        )
        if validator is None:
            self._logger.warning(
                "No validator for provider instance %s (%s); provider rules not applied",
                getattr(instance, "name", ""),
                provider_type,
            )
        return validator

    def load_errors(
        self, row: dict[str, Any], validators: dict[Any, Any], file_type: Optional[str] = None
    ) -> list[str]:
        """Rule errors that keep ``row`` from loading.

        Only rows that can be attributed to a provider are judged: by their
        stamp or API, by a ``provider_name`` that selects an enabled instance,
        or, for a row that does neither, by the provider type of the file it
        was read from (``file_type``).  A deployment with a single instance
        never decides for a row that names nothing.  ``validators`` is the
        load's validator cache.
        """
        return self.errors(
            row,
            allow_single_instance=False,
            validators=validators,
            only_types=_ENFORCED_AT_LOAD,
            resolved_type=self._load_type(row, file_type),
        )

    def _load_type(self, row: dict[str, Any], file_type: Optional[str]) -> Optional[str]:
        """Provider type a row is judged by at load, or None when it names none."""
        resolved = self.resolve_type(row, False)
        if not resolved:
            named = self._named_type(row)
            if named in self.UNCHANGED_TYPES:
                resolved = named
            elif file_type in _FILE_TYPES and named in (None, file_type):
                resolved = file_type
        return resolved

    def load_warnings(
        self, row: dict[str, Any], validators: dict[Any, Any], file_type: Optional[str] = None
    ) -> list[str]:
        """Warnings for a row that names no provider (type, API, name or file type).

        The row's type is inferred from k8s or OCI specific fields when they
        point to one family.  Otherwise the row is checked against every enabled
        provider instance and is reported only when no instance accepts it.
        """
        if self._load_type(row, file_type) is not None:
            return []
        instances = self._enabled_instances()
        if not instances:
            return []
        inferred = inferred_type(row)
        if inferred:
            return [
                f"{inferred} rules: {error}"
                for error in self.errors(
                    row, allow_single_instance=False, validators=validators, resolved_type=inferred
                )
            ]
        reports: list[str] = []
        for instance in instances:
            name = getattr(instance, "name", "")
            # Both spellings are set: errors() prefers providerName over provider_name
            candidate = {**row, "provider_name": name, "providerName": name}
            found = self.errors(
                candidate,
                allow_single_instance=False,
                validators=validators,
                resolved_type=str(getattr(instance, "type", "") or "") or None,
            )
            if not found:
                return []
            reports.append(f"{name} ({getattr(instance, 'type', '')}): {'; '.join(found)}")
        return reports

    def _named_type(self, row: dict[str, Any]) -> Optional[str]:
        """Type of the enabled instance the row's provider name selects, if any."""
        name = row.get("providerName") or row.get("provider_name")
        if not name:
            return None
        for p in self._enabled_instances():
            if getattr(p, "name", None) == name:
                return str(getattr(p, "type", "") or "") or None
        return None

    def _not_enabled_error(self, row: dict[str, Any], provider_type: str) -> Optional[str]:
        """Error for an unstamped row whose API belongs to a disabled Azure or GCP provider.

        AWS rows are not rejected here: on main an unstamped AWS row loads on any deployment.
        """
        if provider_type not in ("azure", "gcp"):
            return None
        instances = self._enabled_instances()
        if not instances or any(getattr(p, "type", None) == provider_type for p in instances):
            return None
        if row.get("providerType") or row.get("provider_type"):
            return None  # an explicit stamp keeps the warn-and-skip path
        provider_api = row.get("providerApi") or row.get("provider_api")
        return f"provider_api '{provider_api}' belongs to the '{provider_type}' provider, which is not enabled"

    def errors(
        self,
        row: dict[str, Any],
        allow_single_instance: bool,
        validators: Optional[dict[Any, Any]] = None,
        only_types: Optional[frozenset[str]] = None,
        resolved_type: Optional[str] = None,
    ) -> list[str]:
        """Return the provider validator's errors for ``row``.

        ``validators`` is a caller-owned cache so a load builds one validator
        per provider type and instance.  ``only_types`` limits the rules to
        those provider types.  ``resolved_type`` skips resolution when the
        caller already has the row's type.
        """
        if self._registry is None or not hasattr(self._registry, "create_validator"):
            return []
        provider_type = resolved_type or self.resolve_type(row, allow_single_instance)
        if not provider_type or (only_types is not None and provider_type not in only_types):
            return []

        missing = self._not_enabled_error(row, provider_type)
        if missing:
            return [missing]

        validated_row: Any = row
        if provider_type not in self.UNCHANGED_TYPES | self.AS_WRITTEN_TYPES:
            try:
                validated_row = self.to_internal_fields(provider_type, row)
            except Exception as e:
                self._logger.warning(
                    "Could not normalise template fields for %s: %s; provider rules not applied",
                    provider_type,
                    type(e).__name__,
                )
                return []

        try:
            key = (provider_type, row.get("providerName") or row.get("provider_name"))
            if validators is not None and key in validators:
                validator = validators[key]
            else:
                validator = self._create_validator(provider_type, row)
                if validators is not None:
                    validators[key] = validator
        except Exception as e:  # pragma: no cover — defensive
            self._logger.debug("Could not create %s validator: %s", provider_type, e)
            return []
        if validator is None or not hasattr(validator, "validate"):
            return []

        try:
            result = validator.validate(validated_row)
        except Exception as e:  # pragma: no cover — defensive
            self._logger.warning(
                "%s template validator raised: %s", provider_type, type(e).__name__
            )
            return []

        # The k8s validator returns an object with ``.errors``; others return a
        # dict with an ``errors`` key or a plain list of strings.
        raw_errors = getattr(result, "errors", None)
        if raw_errors is None and isinstance(result, dict):
            raw_errors = result.get("errors")
        if raw_errors is None and isinstance(result, list):
            raw_errors = result
        if not isinstance(raw_errors, (list, tuple)):
            return []
        return [str(e) for e in raw_errors]
