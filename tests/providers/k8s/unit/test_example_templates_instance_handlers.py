"""Example templates include handlers registered on a live strategy instance."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from orb.providers.k8s.adapters.template_example_generator_adapter import (
    KubernetesTemplateExampleGeneratorAdapter,
)
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy
from orb.providers.registry import get_provider_registry


class _WidgetHandler(K8sHandlerBase):
    PROVIDER_API = "Widget"

    @classmethod
    def get_example_templates(cls) -> list[Any]:
        return [K8sTemplate(template_id="widget-example", machine_image="img", provider_api="Pod")]


def _strategy() -> Any:
    config = K8sProviderConfig(namespace="ns")  # type: ignore[call-arg]
    return K8sProviderStrategy(config=config, logger=MagicMock(), kubernetes_client=MagicMock())


def _ids(adapter: KubernetesTemplateExampleGeneratorAdapter, name: str) -> set[str]:
    return {t.template_id for t in adapter.generate_example_templates(name)}


@pytest.fixture
def cached(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    cache: dict[str, Any] = {}
    monkeypatch.setattr(get_provider_registry(), "_strategy_cache", cache)
    return cache


class TestInstanceRegisteredHandlers:
    def test_handler_registered_on_a_cached_instance_contributes_its_examples(
        self, cached: dict[str, Any]
    ) -> None:
        with_widget, without = _strategy(), _strategy()
        with_widget.register_handler("Widget", _WidgetHandler)
        cached.update({"k8s-a": with_widget, "k8s-b": without})
        adapter = KubernetesTemplateExampleGeneratorAdapter()

        assert "widget-example" in _ids(adapter, "k8s-a")
        assert "widget-example" not in _ids(adapter, "k8s-b")

    def test_no_cached_strategy_gives_the_built_in_examples_only(
        self, cached: dict[str, Any]
    ) -> None:
        adapter = KubernetesTemplateExampleGeneratorAdapter()
        assert _ids(adapter, "k8s-a")
        assert "widget-example" not in _ids(adapter, "k8s-a")
        assert cached == {}

    def test_a_cached_strategy_of_another_type_is_ignored(self, cached: dict[str, Any]) -> None:
        cached["k8s-a"] = object()
        assert _ids(KubernetesTemplateExampleGeneratorAdapter(), "k8s-a")
