"""One list of supported provider APIs, overridable per provider class.

The Kubernetes provider's list is :data:`K8S_PROVIDER_APIS`, derived from
:class:`KubernetesProviderApi`.  A strategy reports the keys of its handler
table, so a provider type built on the Kubernetes provider declares its APIs by
overriding ``_HANDLER_CLASSES``; the services the strategy builds take that list.
"""

from __future__ import annotations

from typing import Any, ClassVar
from unittest.mock import MagicMock

from orb.domain.template.template_aggregate import Template
from orb.providers.base.strategy import ProviderOperation, ProviderOperationType
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.k8s.infrastructure.adapters.template_adapter import K8sTemplateAdapter
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase
from orb.providers.k8s.services.capability_service import K8sCapabilityService
from orb.providers.k8s.services.template_validation_service import (
    K8sTemplateValidationService,
)
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy
from orb.providers.k8s.validation.template_validator import K8sTemplateValidator
from orb.providers.k8s.value_objects import K8S_PROVIDER_APIS, KubernetesProviderApi

KUBERNETES_APIS = ["Pod", "Deployment", "StatefulSet", "Job"]


class _WidgetHandler(K8sHandlerBase):
    PROVIDER_API = "Widget"


class _WidgetStrategy(K8sProviderStrategy):
    _PROVIDER_TYPE = "widgets"
    _DEFAULT_API = "Widget"
    _HANDLER_CLASSES: ClassVar[dict[str, type[K8sHandlerBase]]] = {"Widget": _WidgetHandler}  # type: ignore[assignment]


def _strategy(cls: type[K8sProviderStrategy] = K8sProviderStrategy) -> Any:
    config = K8sProviderConfig(namespace="ns")  # type: ignore[call-arg]
    return cls(config=config, logger=MagicMock(), kubernetes_client=MagicMock())


def _validate_op(provider_api: str) -> ProviderOperation:
    return ProviderOperation(
        operation_type=ProviderOperationType.VALIDATE_TEMPLATE,
        parameters={"template_config": {"machine_image": "img", "provider_api": provider_api}},
    )


class TestTheKubernetesList:
    def test_derived_from_the_enum(self) -> None:
        assert list(K8S_PROVIDER_APIS) == [api.value for api in KubernetesProviderApi]
        assert list(K8S_PROVIDER_APIS) == KUBERNETES_APIS

    def test_the_default_handler_table_covers_exactly_the_enum(self) -> None:
        assert list(K8sProviderStrategy._HANDLER_CLASSES) == list(K8S_PROVIDER_APIS)

    def test_every_check_defaults_to_it(self) -> None:
        strategy = _strategy()
        assert strategy.get_supported_apis() == KUBERNETES_APIS
        assert strategy.get_capabilities().supported_apis == KUBERNETES_APIS
        assert K8sCapabilityService.get_supported_apis() == KUBERNETES_APIS
        adapter = K8sTemplateAdapter(MagicMock(), MagicMock(), MagicMock())
        assert adapter.get_supported_provider_apis() == KUBERNETES_APIS
        for api in KUBERNETES_APIS:
            assert (
                K8sTemplateValidator()
                .validate(K8sTemplate(template_id="t", machine_image="img", provider_api=api))
                .valid
            )
            result = K8sTemplateValidationService(logger=MagicMock()).validate_template(
                _validate_op(api)
            )
            assert result.data["valid"] is True

    def test_registry_class_level_call(self) -> None:
        # ProviderRegistry.list_all_provider_apis calls it on the class,
        # passing the class as ``self``.
        assert K8sProviderStrategy.get_supported_apis(K8sProviderStrategy) == KUBERNETES_APIS  # type: ignore[arg-type]


class TestAProviderClassDeclaresItsOwn:
    def test_strategy_reports_its_handler_table(self) -> None:
        assert _strategy(_WidgetStrategy).get_supported_apis() == ["Widget"]
        assert _WidgetStrategy.get_supported_apis(_WidgetStrategy) == ["Widget"]  # type: ignore[arg-type]

    def test_capabilities_follow_the_strategy(self) -> None:
        assert _strategy(_WidgetStrategy).get_capabilities().supported_apis == ["Widget"]

    def test_validate_template_operation_follows_the_strategy(self) -> None:
        service = _strategy(_WidgetStrategy)._template_service
        assert service.validate_template(_validate_op("Widget")).data["valid"] is True
        refused = service.validate_template(_validate_op("Pod")).data
        assert refused["valid"] is False
        assert any("'Pod'" in error for error in refused["errors"])

    def test_registration_validator(self) -> None:
        validator = K8sTemplateValidator(supported_apis=["Widget"])
        widget = K8sTemplate(template_id="t", machine_image="img", provider_api="Widget")
        pod = K8sTemplate(template_id="t", machine_image="img", provider_api="Pod")
        assert validator.validate(widget).valid
        result = validator.validate(pod)
        assert not result.valid
        assert any("['Widget']" in error for error in result.errors)

    def test_template_adapter(self) -> None:
        adapter = K8sTemplateAdapter(
            MagicMock(), MagicMock(), MagicMock(), supported_apis=["Widget"]
        )
        assert adapter.get_supported_provider_apis() == ["Widget"]
        assert adapter.get_adapter_info()["supported_apis"] == ["Widget"]
        assert (
            adapter._validate_provider_api(Template(template_id="t", provider_api="Widget")) == []
        )
        assert adapter._validate_provider_api(Template(template_id="t", provider_api="Pod"))

    def test_the_kubernetes_provider_is_unaffected(self) -> None:
        _strategy(_WidgetStrategy)
        assert _strategy().get_supported_apis() == KUBERNETES_APIS
        assert (
            K8sTemplateValidator()
            .validate(K8sTemplate(template_id="t", machine_image="img", provider_api="Pod"))
            .valid
        )
