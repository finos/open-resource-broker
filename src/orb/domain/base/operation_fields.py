"""Typed operation fields and their ``parameters`` compatibility mirror.

``Operation`` carries each per-operation datum as a typed field. The
``parameters`` dict stays for CLI, SDK and external callers: its entries are
folded into the typed fields on construction and the typed fields are mirrored
back into it, so both views agree. Values are never coerced.
"""

from typing import Any

# Typed field names, in declaration order. The key under which a field is
# mirrored equals its name, except origin_request_id on TERMINATE_INSTANCES.
TYPED_FIELDS: tuple[str, ...] = (
    "instance_ids",
    "resource_ids",
    "machine_ids",
    "resource_id",
    "resource_mapping",
    "machine_coordinates",
    "machine",
    "provider_api",
    "template_id",
    "count",
    "requested_count",
    "request_metadata",
    "instance_tags",
    "image_specifications",
    "provider_data",
    "force_cleanup",
    "visibility_probe",
    "deallocate",
    "template_config",
    "request_id",
    "origin_request_id",
    "region",
    "zone",
    "zones",
    "source_image_family",
    "source_image_project",
    "tag_resources",
    "range",
    "window_seconds",
    "period_seconds",
    "dry_run",
    "force",
    "min_age_hours",
)

_ORIGIN_KEY = "request_id"
_TERMINATE = "terminate_instances"
_RAW_TEMPLATE_TYPES = ("create_instances", "validate_template")

# Parameter keys owned by a typed field. ``template_id`` is left out because it
# is also a template column.
TYPED_ONLY: frozenset[str] = frozenset(TYPED_FIELDS) - {"template_id", "origin_request_id"}


def key_for(field_name: str, operation_type: Any) -> str:
    """Return the ``parameters`` key that mirrors a typed field."""
    if field_name == "origin_request_id" and _is(operation_type, _TERMINATE):
        return _ORIGIN_KEY
    return field_name


def _is(operation_type: Any, value: str) -> bool:
    return getattr(operation_type, "value", operation_type) == value


def typed_values(operation: Any) -> dict[str, Any]:
    """Return ``{key: value}`` for every typed field that is set (not None)."""
    values: dict[str, Any] = {}
    for name in TYPED_FIELDS:
        value = getattr(operation, name)
        if value is not None:
            values[key_for(name, operation.operation_type)] = value
    return values


def fold_parameters(operation: Any) -> None:
    """Fill unset typed fields from ``parameters``. An explicit typed value wins."""
    terminate = _is(operation.operation_type, _TERMINATE)
    for name in TYPED_FIELDS:
        if getattr(operation, name) is not None or (name == "request_id" and terminate):
            continue
        value = operation.parameters.get(key_for(name, operation.operation_type))
        if value is not None:
            setattr(operation, name, value)


def derive_raw_template(operation: Any) -> dict[str, Any] | None:
    """Free-form template columns that arrived through ``parameters`` (OCI only)."""
    if not any(_is(operation.operation_type, t) for t in _RAW_TEMPLATE_TYPES):
        return None
    raw = {k: v for k, v in operation.parameters.items() if k not in TYPED_ONLY}
    return raw or None


class ParametersMirror(dict):
    """``parameters`` view that writes changes through to the typed fields."""

    def __init__(self, owner: Any, data: dict[str, Any]) -> None:
        super().__init__(data)
        self._owner = owner

    def __eq__(self, other: object) -> bool:
        return dict.__eq__(self, other)

    __hash__ = None

    def _field_for(self, key: Any) -> str | None:
        if key == _ORIGIN_KEY and _is(self._owner.operation_type, _TERMINATE):
            return "origin_request_id"
        for name in TYPED_FIELDS:
            if key_for(name, self._owner.operation_type) == key:
                return name
        return None

    def _push(self, key: Any, value: Any) -> None:
        name = self._field_for(key)
        if name is not None:
            self._owner.__dict__[name] = value

    def sync(self, key: str, value: Any) -> None:
        """Mirror a typed field write without echoing it back."""
        if value is None:
            dict.pop(self, key, None)
        else:
            dict.__setitem__(self, key, value)

    def __setitem__(self, key: Any, value: Any) -> None:
        super().__setitem__(key, value)
        self._push(key, value)

    def __delitem__(self, key: Any) -> None:
        super().__delitem__(key)
        self._push(key, None)

    def update(self, *args: Any, **kwargs: Any) -> None:
        """Write each pair through to the typed fields."""
        for key, value in dict(*args, **kwargs).items():
            self[key] = value

    def setdefault(self, key: Any, default: Any = None) -> Any:
        """Insert the default through the write-through path when the key is missing."""
        if key not in self:
            self[key] = default
        return self[key]

    def pop(self, key: Any, *default: Any) -> Any:
        """Remove the key and clear the matching typed field."""
        if key in self:
            value = super().pop(key)
            self._push(key, None)
            return value
        return super().pop(key, *default)

    def popitem(self) -> tuple[Any, Any]:
        """Remove the last pair and clear the matching typed field."""
        key, value = super().popitem()
        self._push(key, None)
        return key, value

    def clear(self) -> None:
        """Remove every key and clear the matching typed fields."""
        for key in list(self):
            self._push(key, None)
        super().clear()

    def __reduce__(self) -> Any:
        return (dict, (dict(self),))
