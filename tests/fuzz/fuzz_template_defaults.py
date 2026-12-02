"""Fuzz the template defaults merge.

Targets:
  * TemplateDefaultsService.resolve_template_defaults

The service runs against plain stubs of the configuration (global, provider
type and provider instance layers) with no template factory, extension
registry or provider registry. Only the static base-model alias groups apply,
and region seeding and legacy row migration are not exercised.

Properties:
  * The result is a dict and the input row is not mutated.
  * Row wins: every effective row key (not None, not an empty collection) is in
    the result with the same value, unless a sibling alias of the same field
    replaced it.
  * Layers: a default from the global, type or instance layer that the row does
    not set (under any alias) reaches the result, and a later layer beats an
    earlier one.
  * A provider_name that disagrees with the row's declared provider_type raises
    ValueError("Template provider_name ..."); nothing else may raise.
  * The service never logs a "Could not ..." warning, which would mean the stub
    shape no longer matches what the service reads.

Seeds and the input layout: the trailing bytes are consumed as selectors (row
provider name, row provider type, key spelling, selected instance, then one
byte per default key of each layer); the leading bytes are the JSON object for
the rest of the row.
"""

from __future__ import annotations

import copy
import json
import sys
from typing import Any

import _common
import atheris

_common.prepare_environment()

with atheris.instrument_imports(include=["orb"]):
    from orb.application.services.template_defaults_service import (
        _FIELD_ALIAS_GROUPS,
        TemplateDefaultsService,
    )

# Provider instance names the generator may use, and what the service must make
# of each: name -> (provider type of the name, listed in config.providers).
# "aws-x" is absent from config.providers, so the type comes from the name
# prefix ("aws-x" -> "aws"): the type layer applies and no instance layer does.
# "zzz" has no separator, so its type is the whole name and has no type layer.
_NAMES: tuple[str | None, ...] = (None, "", "aws-a", "aws-b", "k8s-a", "aws-x", "zzz")
_NAME_TABLE: dict[str, tuple[str, bool]] = {
    "aws-a": ("aws", True),
    "aws-b": ("aws", True),
    "k8s-a": ("k8s", True),
    "aws-x": ("aws", False),
    "zzz": ("zzz", False),
}
_DECLARED_TYPES: tuple[str | None, ...] = (None, "aws", "k8s", "oci")
_TYPE_LAYERS = ("aws", "k8s")  # provider types that have provider_defaults
_INSTANCES = ("aws-a", "aws-b", "k8s-a")
_PROVIDER_KEYS = ("provider_type", "providerType", "provider_name", "providerName")

# Raw global-config key -> key in the merged defaults.
_GLOBAL_KEYS = {
    "max_number": "max_number",
    "default_price_type": "price_type",
    "default_fallback_to_ondemand": "fallback_to_ondemand",
    "default_provider_api": "provider_api",
}

_ALIAS_GROUP = _FIELD_ALIAS_GROUPS["image_id"]
_PLAIN_KEYS = ("max_number", "price_type", "subnet_ids", "tags", "provider_api")
assert all(k not in _FIELD_ALIAS_GROUPS for k in _PLAIN_KEYS)
assert len(_ALIAS_GROUP) > 1
# provider_type is deliberately not a layer key: the service stamps it over a
# falsy value, so a layer could not be compared against the result.
_LAYER_KEYS = _PLAIN_KEYS + _ALIAS_GROUP
_VALUES: tuple[Any, ...] = (None, "x", "y", 7, True, [], ["a"])


# (global raw config, provider-type layers, provider-instance layers)
_Layers = tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]


class _Logger:
    def __init__(self) -> None:
        self.warnings: list[str] = []

    def debug(self, *args: Any, **kwargs: Any) -> None:
        pass

    info = debug
    error = debug

    def warning(self, msg: Any, *args: Any, **kwargs: Any) -> None:
        self.warnings.append(str(msg))


def _global_config(counts: dict[str, int], data: dict[str, Any]) -> dict[str, Any]:
    """A dict (the service checks isinstance) that counts reads of the global layer.

    The counter lives in the closure so the dict subclass adds no instance state
    and keeps dict equality.
    """

    class _GlobalConfig(dict):
        def __getitem__(self, key: str) -> Any:
            counts["global"] += 1
            return super().__getitem__(key)

    return _GlobalConfig(data)


class _Layer:
    def __init__(self, counts: dict[str, int], kind: str, defaults: dict[str, Any]) -> None:
        self._counts = counts
        self._kind = kind
        self._defaults = defaults

    @property
    def template_defaults(self) -> dict[str, Any]:
        self._counts[self._kind] += 1
        return self._defaults


class _Instance(_Layer):
    def __init__(self, counts: dict[str, int], name: str, type_: str, defaults: dict[str, Any]):
        super().__init__(counts, "instance", defaults)
        self.name = name
        self.type = type_


class _ProviderConfig:
    def __init__(
        self,
        counts: dict[str, int],
        type_layers: dict[str, dict[str, Any]],
        instance_layers: dict[str, dict[str, Any]],
    ) -> None:
        self._counts = counts
        self._defaults = {t: _Layer(counts, "type", d) for t, d in type_layers.items()}
        self._providers = [
            _Instance(counts, n, _NAME_TABLE[n][0], instance_layers[n]) for n in _INSTANCES
        ]

    @property
    def provider_defaults(self) -> dict[str, _Layer]:
        self._counts["provider_defaults"] += 1
        return self._defaults

    @property
    def providers(self) -> list[_Instance]:
        self._counts["providers"] += 1
        return self._providers

    def get_active_providers(self) -> list[_Instance]:
        self._counts["active"] += 1
        return list(self._providers)


class _ConfigManager:
    def __init__(self, counts: dict[str, int], global_raw, type_layers, instance_layers) -> None:
        self._template_config = _global_config(counts, global_raw)
        self._provider_config = _ProviderConfig(counts, type_layers, instance_layers)

    def get_template_config(self) -> dict[str, Any]:
        return self._template_config

    def get_provider_config(self) -> _ProviderConfig:
        return self._provider_config


def _new_counts() -> dict[str, int]:
    return dict.fromkeys(
        ("global", "provider_defaults", "type", "providers", "instance", "active"), 0
    )


def _service(global_raw, type_layers, instance_layers):
    counts = _new_counts()
    logger = _Logger()
    manager = _ConfigManager(counts, global_raw, type_layers, instance_layers)
    return TemplateDefaultsService(manager, logger), logger, counts  # type: ignore[arg-type]


def _effective(row: dict[str, Any]) -> dict[str, Any]:
    """Row keys the merge honours: not None and not an empty collection."""
    return {
        k: v
        for k, v in row.items()
        if v is not None and not (isinstance(v, (list, dict, set, tuple)) and len(v) == 0)
    }


def _expected_defaults(
    layers: _Layers,
    row_name: str | None,
    declared: str | None,
    selected: str | None,
) -> dict[str, Any]:
    """Defaults the merge must produce, layers applied in order with alias drops.

    Which layers apply comes from _NAME_TABLE: the type layer applies when the
    row declares a type or its instance name implies one; the instance layer
    applies when that instance is listed in config.providers and its type is the
    resolved type.
    """
    global_raw, type_layers, instance_layers = layers
    instance = row_name or selected
    instance_type = _NAME_TABLE[instance][0] if instance else None
    resolved = declared or instance_type
    global_layer = {
        _GLOBAL_KEYS[k]: v for k, v in global_raw.items() if k in _GLOBAL_KEYS and v is not None
    }
    ordered = [global_layer]
    if resolved:
        ordered.append(type_layers.get(resolved, {}))
    if instance and _NAME_TABLE[instance][1] and instance_type == resolved:
        ordered.append(instance_layers[instance])

    expected: dict[str, Any] = {}
    for layer in ordered:
        for key, value in layer.items():
            expected[key] = value
            for alias in _FIELD_ALIAS_GROUPS.get(key, ()):
                if alias != key:
                    expected.pop(alias, None)
    return expected


def _check_result(
    service: TemplateDefaultsService,
    logger: _Logger,
    row: dict[str, Any],
    selected: str | None,
    layers: _Layers,
) -> bool:
    """Resolve *row* and check the properties. Returns True if ValueError was raised."""
    snapshot = copy.deepcopy(row)
    row_name = row.get("provider_name") or row.get("providerName")
    declared = row.get("provider_type") or row.get("providerType")
    instance = row_name or selected
    mismatch = bool(row_name and declared and _NAME_TABLE[row_name][0] != declared)

    try:
        result = service.resolve_template_defaults(row, selected)
    except ValueError as e:
        assert mismatch, f"unexpected ValueError: {e}"
        assert str(e).startswith("Template provider_name"), str(e)
        assert row == snapshot
        return True
    assert not mismatch, "provider_name/provider_type mismatch was not rejected"

    assert isinstance(result, dict)
    assert row == snapshot, "input row was mutated"
    assert not [w for w in logger.warnings if w.startswith("Could not")], logger.warnings

    for key in result:
        siblings = [a for a in _FIELD_ALIAS_GROUPS.get(key, ()) if a != key and a in result]
        assert not siblings, f"{key!r} kept next to its alias {siblings}"

    effective = _effective(row)
    for key, value in effective.items():
        if key in result:
            assert result[key] == value, key
        else:
            assert any(
                other != key and key in _FIELD_ALIAS_GROUPS.get(other, ()) for other in effective
            ), f"row key {key!r} lost"

    for key, value in _expected_defaults(layers, row_name, declared, selected).items():
        aliases = _FIELD_ALIAS_GROUPS.get(key, (key,))
        if any(a in effective for a in aliases):
            continue
        assert key in result and result[key] == value, f"default {key!r} lost for {instance!r}"
    return False


def _layer(fdp: atheris.FuzzedDataProvider, keys: tuple[str, ...]) -> dict[str, Any]:
    layer: dict[str, Any] = {}
    for key in keys:
        choice = fdp.ConsumeIntInRange(0, len(_VALUES))
        if choice:
            layer[key] = copy.deepcopy(_VALUES[choice - 1])
    return layer


def _self_check() -> None:
    """Prove the stub wiring: each layer must reach the result, in order."""
    global_raw = {
        "max_number": 1,
        "default_price_type": "G",
        "default_fallback_to_ondemand": True,
        "default_provider_api": "G-api",
    }
    type_layers = {"aws": {"price_type": "T", "max_number": 2, "subnet_ids": ["T-subnet"]}}
    instance_layers = {n: {} for n in _INSTANCES}
    instance_layers["aws-a"] = {"max_number": 3, "security_group_ids": ["I-sg"]}
    service, logger, counts = _service(global_raw, type_layers, instance_layers)
    row = {"template_id": "t", "provider_name": "aws-a"}
    result = service.resolve_template_defaults(row, None)
    assert result["provider_api"] == "G-api", result
    assert result["fallback_to_ondemand"] is True, result
    assert result["price_type"] == "T", result
    assert result["subnet_ids"] == ["T-subnet"], result
    assert result["max_number"] == 3, result
    assert result["security_group_ids"] == ["I-sg"], result
    assert result["provider_type"] == "aws", result
    assert not logger.warnings, logger.warnings
    assert all(counts.values()), counts

    try:
        service.resolve_template_defaults({"provider_name": "aws-a", "provider_type": "k8s"}, None)
    except ValueError as e:
        assert str(e).startswith("Template provider_name"), e
    else:
        raise AssertionError("provider_name/provider_type mismatch was not rejected")


_self_check()


def test_one_input(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    row_name = _NAMES[fdp.ConsumeIntInRange(0, len(_NAMES) - 1)]
    declared = _DECLARED_TYPES[fdp.ConsumeIntInRange(0, len(_DECLARED_TYPES) - 1)]
    spelling = fdp.ConsumeIntInRange(0, 3)
    selected = _NAMES[fdp.ConsumeIntInRange(0, len(_NAMES) - 1)] or None
    global_raw = _layer(fdp, tuple(_GLOBAL_KEYS))
    type_layers = {t: _layer(fdp, _LAYER_KEYS) for t in _TYPE_LAYERS}
    instance_layers = {n: _layer(fdp, _LAYER_KEYS) for n in _INSTANCES}

    try:
        row = json.loads(fdp.ConsumeBytes(fdp.remaining_bytes()))
    except (ValueError, RecursionError):
        return
    if not isinstance(row, dict):
        return
    for key in _PROVIDER_KEYS:
        row.pop(key, None)
    if row_name is not None:
        row["providerName" if spelling & 1 else "provider_name"] = row_name
    if declared is not None:
        row["providerType" if spelling & 2 else "provider_type"] = declared

    service, logger, _ = _service(global_raw, type_layers, instance_layers)
    _check_result(service, logger, row, selected, (global_raw, type_layers, instance_layers))


if __name__ == "__main__":
    _common.run(atheris, test_one_input)
    sys.exit(0)
