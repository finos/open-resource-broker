"""Bundled provider defaults are read through one shared helper."""

import logging

import pytest

from orb.providers.aws.defaults_loader import AWSDefaultsLoader
from orb.providers.base.bundled_defaults import load_bundled_defaults
from orb.providers.k8s.defaults_loader import KubernetesDefaultsLoader


@pytest.mark.parametrize("loader", [AWSDefaultsLoader, KubernetesDefaultsLoader])
def test_provider_loaders_return_their_bundled_file(loader) -> None:
    assert loader().load_defaults()


def test_missing_file_is_logged_and_returns_empty(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert load_bundled_defaults("orb.providers.aws.config", "absent.json") == {}
    assert "absent.json" in caplog.text
