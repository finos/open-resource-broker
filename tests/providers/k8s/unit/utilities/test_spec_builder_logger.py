"""The restart_policy warning goes through the logger passed to the spec builders."""

from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("kubernetes")

from orb.domain.request.aggregate import Request
from orb.domain.request.value_objects import RequestId, RequestType
from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.k8s.infrastructure.handlers.deployment_handler import K8sDeploymentHandler
from orb.providers.k8s.infrastructure.handlers.statefulset_handler import K8sStatefulSetHandler
from orb.providers.k8s.utilities.deployment_spec import build_deployment_spec
from orb.providers.k8s.utilities.statefulset_spec import build_statefulset_spec


def _request(api: str) -> Request:
    return Request(
        request_id=RequestId(value=f"req-{uuid.uuid4()}"),
        request_type=RequestType.ACQUIRE,
        provider_type="k8s",
        provider_api=api,
        template_id="tpl-1",
        requested_count=1,
    )


def _k8s_template(api: str) -> K8sTemplate:
    return K8sTemplate(
        template_id="tpl-1",
        provider_api=api,
        image_id="busybox:latest",
        max_instances=5,
        restart_policy="Never",
    )


def test_deployment_builder_warns_through_passed_logger(caplog) -> None:
    logger = MagicMock()
    with caplog.at_level(logging.DEBUG):
        build_deployment_spec(
            _k8s_template("Deployment"),
            _request("Deployment"),
            deployment_name="orb-x",
            namespace="default",
            replicas=1,
            logger=logger,
        )
    logger.warning.assert_called_once()
    assert not [r for r in caplog.records if "restart_policy" in r.getMessage()]


def test_statefulset_builder_warns_through_passed_logger(caplog) -> None:
    logger = MagicMock()
    with caplog.at_level(logging.DEBUG):
        build_statefulset_spec(
            _k8s_template("StatefulSet"),
            _request("StatefulSet"),
            statefulset_name="orb-x",
            namespace="default",
            replicas=1,
            logger=logger,
        )
    logger.warning.assert_called_once()
    assert not [r for r in caplog.records if "restart_policy" in r.getMessage()]


def test_builders_without_logger_still_warn(caplog) -> None:
    with caplog.at_level(logging.WARNING):
        build_deployment_spec(
            _k8s_template("Deployment"),
            _request("Deployment"),
            deployment_name="orb-x",
            namespace="default",
            replicas=1,
        )
    assert any("restart_policy" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handler_cls", "api", "create"),
    [
        (K8sDeploymentHandler, "Deployment", "create_namespaced_deployment"),
        (K8sStatefulSetHandler, "StatefulSet", "create_namespaced_stateful_set"),
    ],
)
async def test_handler_passes_its_logger_to_spec_builder(handler_cls, api, create, caplog) -> None:
    apps_v1 = MagicMock()
    getattr(apps_v1, create).return_value = SimpleNamespace()
    client = MagicMock()
    client.apps_v1 = apps_v1
    client.core_v1 = MagicMock()
    logger = MagicMock()
    handler = handler_cls(
        kubernetes_client=client,
        config=K8sProviderConfig(namespace="orb-test"),
        logger=logger,
    )
    with caplog.at_level(logging.DEBUG):
        await handler.acquire_hosts(_request(api), _k8s_template(api))
    assert any("restart_policy" in str(c.args[0]) for c in logger.warning.call_args_list)
    assert not [r for r in caplog.records if "restart_policy" in r.getMessage()]
