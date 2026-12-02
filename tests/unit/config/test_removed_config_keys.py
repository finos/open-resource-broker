"""Configurations that still set removed or ignored keys keep loading."""

import logging

import pytest

from orb.config.schemas.performance_schema import PerformanceConfig
from orb.config.schemas.server_schema import ServerConfig
from orb.config.schemas.storage_schema import JsonStrategyConfig
from orb.config.schemas.template_schema import TemplateConfig
from orb.config.schemas.ui_schema import UIConfig


@pytest.mark.parametrize(
    "model, data",
    [
        (PerformanceConfig, {"enable_adaptive_batch_sizing": True, "adaptive_batch_sizing": {}}),
        (TemplateConfig, {"default_attributes": {"a": ["b"]}, "default_instance_tags": {"k": "v"}}),
        (JsonStrategyConfig, {"pretty_print": False}),
    ],
)
def test_removed_keys_on_lenient_schemas_are_ignored(model, data) -> None:
    loaded = model.model_validate(data)
    for key in data:
        assert not hasattr(loaded, key)


@pytest.mark.parametrize(
    "model, key, value",
    [
        (ServerConfig, "max_request_size", 1024),
        (UIConfig, "static_dir_override", "/srv/static"),
    ],
)
def test_ignored_keys_on_strict_schemas_still_load_and_warn(
    model, key, value, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        model.model_validate({key: value})
    assert any(key in r.getMessage() and "ORB 3.0" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize(
    "model, key", [(ServerConfig, "max_request_size"), (UIConfig, "static_dir_override")]
)
def test_unset_ignored_keys_do_not_warn(model, key, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        model.model_validate({})
    assert not any(key in r.getMessage() for r in caplog.records)
