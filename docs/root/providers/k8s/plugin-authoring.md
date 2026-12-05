# Authoring a Kubernetes provider plugin

ORB supports third-party provider plugins via Python's standard
[entry-points][ep] mechanism.  A plugin is a regular Python distribution
that:

1. Declares an entry point under the `orb.providers` group.
2. Points it at a `ProviderPlugin` subclass, which ORB instantiates during
   boot.
3. Either ships its own `ProviderStrategy` from scratch, or builds a provider
   type on one of the built-in providers (most usefully
   `K8sProviderStrategy`).

This page walks through building a provider type on the Kubernetes
provider for a workload the upstream code does not handle.  The worked
example is an [MPIJob][mpi] from Kubeflow's `kubeflow.org/v2beta1` API.

[ep]: https://packaging.python.org/en/latest/specifications/entry-points/
[mpi]: https://www.kubeflow.org/docs/components/training/user-guides/mpi/

## When to write a plugin

| Goal                                                         | Right approach                                              |
|--------------------------------------------------------------|-------------------------------------------------------------|
| Add a workload shape that maps to a CRD (MPIJob, RayCluster, etc.) | Build a provider type on `K8sProviderStrategy` (this page). |
| Wrap a SaaS API or a non-Kubernetes cloud                    | Write a fresh `ProviderStrategy` subclass.                   |
| Tweak the behaviour of an existing handler                   | Submit a PR to ORB - provider config and template extension are usually the right surface, not a plugin. |
| Add a new provider config field                              | PR to ORB.                                                   |

A fresh provider is out of scope for this page; see
[Adding a Provider](../../developer_guide/adding_a_provider.md) for the
`ProviderPlugin`-based walkthrough, using the AWS provider
(`src/orb/providers/aws/provider_plugin.py`) as the canonical reference.
This page covers a type built on the Kubernetes provider.

There is no supported way to add a handler to the built-in `k8s` type from
outside ORB.  The handler table is a class attribute of the strategy, so a
workload kind of your own gets its own provider type, as below.
`K8sProviderStrategy.register_handler` exists, but it is scoped to one
strategy instance: use it in tests or in an application that embeds ORB and
holds the strategy, not from an entry point.

## The entry-point contract

Plugins declare themselves in their distribution metadata.  With
`pyproject.toml`:

```toml
[project]
name = "orb-mpi-job"
version = "0.1.0"
dependencies = [
  "orb-py[k8s]>=1.7.0",
]

[project.entry-points."orb.providers"]
mpijob = "orb_mpi_job.registration:MpiJobPlugin.register_plugin"
```

The entry-point **name** (`mpijob` above) is the provider type, lowercase
letters and digits only: use the same string as `provider_name` on the plugin and as `type` in the provider block of
the configuration.  The entry-point **value** is a Python import path to
`YourPlugin.register_plugin`, a zero-argument classmethod that ORB invokes
during provider discovery.

`register_plugin` creates an instance of your `ProviderPlugin` subclass,
registers the strategy with the provider registry, and records the instance.
A provider type without an `orb.providers.<type>.registration` module, which is
every out-of-tree type, is then bootstrapped from that instance at the startup
steps that already exist:

* the CLI spec and defaults loader are registered when the command line and the
  configuration are loaded;
* the settings class, template extension, auth strategies, field mapping and
  other satellites are registered through `initialize_provider()`;
* DI services, including the example-template generator, are registered through
  `register_services_with_di()`;
* the template class is registered with the template factory.

A legacy entry point that is a plain zero-argument function is still invoked,
but it has no plugin instance, so it gets none of the above and must register
everything itself with `get_provider_registry()` and the satellite registries.

### What ORB calls

At boot, ORB walks `importlib.metadata.entry_points(group="orb.providers")`
after the built-in providers have registered.  For each entry-point it
imports the target module, fetches the callable, and calls it.  The
callable must not need arguments and should not raise.

#### When a plugin fails to load

If the entry point cannot be imported, resolves to something that is not
callable, or the callable raises, the plugin is skipped and the other
plugins still load.  What happens next depends on the configuration:

* If the entry-point **name equals a provider `type` in the active
  configuration**, ORB fails startup with
  `Configured provider '<name>' could not be loaded`.  A provider you
  configured but that cannot run should not be silently replaced by the
  remaining providers.  Name the entry point after the provider type for this
  to apply.
* Otherwise (an extension plugin whose name is not a provider type, or a
  provider that is installed but not configured) the failure is logged and
  ORB continues.

A plugin whose `initialize_provider()` raises is handled the same way.

The check happens during provider registration at startup.  Building the CLI
parser and loading provider defaults discover plugins as well, but only log
a failure.

## Worked example - MPIJob

The MPIJob CRD (`kubeflow.org/v2beta1`) represents a multi-pod MPI
training run.  We build an `mpijob` provider type whose only handler serves
the `KubernetesMPIJob` `provider_api`.  The example creates and deletes
MPIJob objects through the Kubernetes client; it has not been run against a
cluster with the Kubeflow training operator installed.

### Project layout

```
orb-mpi-job/
├── pyproject.toml
└── src/
    └── orb_mpi_job/
        ├── __init__.py
        ├── handler.py
        ├── strategy.py
        └── registration.py
```

### `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=80", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "orb-mpi-job"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = [
  "orb-py[k8s]>=1.7.0",
]

[project.entry-points."orb.providers"]
mpijob = "orb_mpi_job.registration:MpiJobPlugin.register_plugin"

[tool.setuptools.packages.find]
where = ["src"]
```

### `handler.py`

```python
"""KubernetesMPIJobHandler - provisions Kubeflow MPIJob workloads.

Subclasses the standard K8sHandlerBase so it inherits client
wiring, namespace resolution, and retry helpers.
"""

from __future__ import annotations

import asyncio
from typing import Any, ClassVar

from orb.domain.base.provider_fulfilment import CheckHostsStatusResult, ProviderFulfilment
from orb.domain.request.aggregate import Request
from orb.domain.template.template_aggregate import Template
from orb.providers.k8s.domain.template.k8s_template_aggregate import K8sTemplate
from orb.providers.k8s.infrastructure.handlers.base_handler import K8sHandlerBase
from orb.providers.k8s.utilities.labels import instance_label_key

PROVIDER_TYPE = "mpijob"
GROUP = "kubeflow.org"
VERSION = "v2beta1"
PLURAL = "mpijobs"


class MpiJobTemplate(K8sTemplate):
    """Template rows of this provider type are built as this class."""

    DEFAULT_PROVIDER_TYPE: ClassVar[str] = PROVIDER_TYPE


class KubernetesMPIJobHandler(K8sHandlerBase):
    """Provider-API: ``KubernetesMPIJob`` - Kubeflow MPIJob v2beta1."""

    PROVIDER_API = "KubernetesMPIJob"

    # The machines are the MPIJob's pods, which the training operator owns:
    # a timed-out machine is not deleted by pod name.
    timeout_delete_enabled = False

    async def acquire_hosts(self, request: Request, template: Template) -> dict[str, Any]:
        namespace = self.resolve_namespace(template)
        body = self._build_mpijob_body(request, template, namespace)
        name = body["metadata"]["name"]
        with self._timed_api_call("create_namespaced_custom_object"):
            await asyncio.to_thread(
                self.with_retry,
                self.client.custom_objects_api.create_namespaced_custom_object,
                group=GROUP,
                version=VERSION,
                namespace=namespace,
                plural=PLURAL,
                body=body,
                operation_name="create_namespaced_custom_object",
            )
        # Pods follow the operator's launcher / worker naming convention.
        workers = max(int(request.requested_count) - 1, 0)
        machine_ids = [f"{name}-launcher"] + [f"{name}-worker-{i}" for i in range(workers)]
        return {
            "resource_ids": [name],
            "machine_ids": machine_ids,
            "provider_data": {"namespace": namespace, "mpijob_name": name},
        }

    def check_hosts_status(self, request: Request) -> CheckHostsStatusResult:
        # The MPIJob's pods carry the request-id label stamped at acquire time.
        namespace = self._resolve_request_namespace(request)
        selector = f"{self._config.label_prefix}/request-id={request.request_id}"
        pods = self.with_retry(
            self.client.core_v1.list_namespaced_pod,
            namespace=namespace,
            label_selector=selector,
            operation_name="list_namespaced_pod",
        )
        instances = [self._instance_dict_for_pod(pod, namespace) for pod in pods.items]
        wanted = int(request.requested_count)
        running = sum(1 for instance in instances if instance["status"] == "running")
        return CheckHostsStatusResult(
            instances=instances,
            fulfilment=ProviderFulfilment(
                state="fulfilled" if running >= wanted else "in_progress",
                message=f"{running} of {wanted} MPI pods running",
                target_units=wanted,
                running_count=running,
                pending_count=max(wanted - running, 0),
            ),
        )

    async def release_hosts(
        self, machine_ids: list[str], provider_data: dict[str, Any]
    ) -> dict[str, Any]:
        # An MPIJob runs to completion as a whole: selective release is not
        # meaningful.  Delete the MPIJob and let the operator remove its pods.
        name = provider_data.get("mpijob_name")
        if not name:
            return {"deleted": [], "failed_deletes": []}
        namespace = self._resolve_namespace_from_provider_data(provider_data)
        with self._timed_api_call("delete_namespaced_custom_object"):
            await asyncio.to_thread(
                self.with_retry,
                self.client.custom_objects_api.delete_namespaced_custom_object,
                group=GROUP,
                version=VERSION,
                namespace=namespace,
                plural=PLURAL,
                name=name,
                operation_name="delete_namespaced_custom_object",
            )
        return {"deleted": list(machine_ids), "failed_deletes": []}

    @classmethod
    def get_example_templates(cls) -> list[Any]:
        # `orb templates generate` writes these as stubs.
        return [
            MpiJobTemplate(
                template_id="mpijob-example",
                provider_api=cls.PROVIDER_API,
                machine_image="mpioperator/base:latest",
                max_machines=4,
            )
        ]

    def _build_mpijob_body(
        self, request: Request, template: Template, namespace: str
    ) -> dict[str, Any]:
        # The canonical ORB labels let the reconciler and the orphan cleanup
        # recognise the MPIJob's pods as this installation's.
        prefix = self._config.label_prefix
        labels = {
            f"{prefix}/managed": "true",
            f"{prefix}/request-id": str(request.request_id),
            instance_label_key(prefix): self._config.orb_instance_id or "",
        }

        def replica(replicas: int, container: str) -> dict[str, Any]:
            return {
                "replicas": replicas,
                "template": {
                    "metadata": {"labels": labels},
                    "spec": {"containers": [{"name": container, "image": template.image_id}]},
                },
            }

        return {
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": "MPIJob",
            "metadata": {
                "name": f"orb-{request.request_id}",
                "namespace": namespace,
                "labels": labels,
            },
            "spec": {
                "slotsPerWorker": 1,
                "runPolicy": {"cleanPodPolicy": "Running"},
                "mpiReplicaSpecs": {
                    "Launcher": replica(1, "mpi-launcher"),
                    "Worker": replica(max(int(request.requested_count) - 1, 0), "mpi-worker"),
                },
            },
        }
```

### `strategy.py`

```python
"""MpiJobStrategy - the Kubernetes provider's strategy, serving MPIJob."""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic_settings import SettingsConfigDict

from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.services.instance_operation_service import CancelKind
from orb.providers.k8s.strategy.k8s_provider_strategy import K8sProviderStrategy

from orb_mpi_job.handler import (
    GROUP,
    PLURAL,
    PROVIDER_TYPE,
    VERSION,
    KubernetesMPIJobHandler,
    MpiJobTemplate,
)


class MpiJobConfig(K8sProviderConfig):
    """Own environment prefix and label prefix, so the objects this type
    creates never match the labels of the built-in ``k8s`` type."""

    model_config = SettingsConfigDict(  # type: ignore[assignment]
        env_prefix="ORB_MPIJOB_",
        case_sensitive=False,
        populate_by_name=True,
        env_nested_delimiter="__",
        extra="forbid",
    )

    provider_type: str = PROVIDER_TYPE
    label_prefix: str = "mpi-job.example.dev"


def _list_mpijob_names(client: Any, namespace: str, selector: str) -> list[str]:
    response = client.custom_objects_api.list_namespaced_custom_object(
        group=GROUP, version=VERSION, namespace=namespace, plural=PLURAL, label_selector=selector
    )
    return [item["metadata"]["name"] for item in response.get("items", [])]


def _delete_mpijob(client: Any, namespace: str, name: str) -> None:
    client.custom_objects_api.delete_namespaced_custom_object(
        group=GROUP, version=VERSION, namespace=namespace, plural=PLURAL, name=name
    )


class MpiJobStrategy(K8sProviderStrategy):
    """MPIJobs instead of bare pods."""

    _PROVIDER_TYPE = PROVIDER_TYPE
    _CONFIG_CLASS = MpiJobConfig
    _DEFAULT_API = "KubernetesMPIJob"
    _HANDLER_CLASSES: ClassVar[dict[str, type]] = {  # type: ignore[assignment]
        "KubernetesMPIJob": KubernetesMPIJobHandler
    }
    _TEMPLATE_CLASS = MpiJobTemplate
    _CANCEL_KINDS = (CancelKind("MPIJob", _list_mpijob_names, _delete_mpijob),)
```

### `registration.py`

```python
"""Entry-point glue: the plugin ORB instantiates during provider discovery."""

from __future__ import annotations

import functools
from typing import Any, Optional

from orb.providers.base.config_input import provider_config_mapping
from orb.providers.base.provider_plugin import ProviderPlugin
from orb.providers.k8s.adapters.template_example_generator_adapter import (
    KubernetesTemplateExampleGeneratorAdapter,
)
from orb.providers.k8s.cli.k8s_cli_spec import K8sCLISpec
from orb.providers.k8s.domain.template.k8s_template_dto_config import K8sTemplateDTOConfig
from orb.providers.k8s.registration import create_k8s_strategy
from orb.providers.k8s.scheduler.hostfactory_field_mapping import K8sFieldMapping

from orb_mpi_job.handler import PROVIDER_TYPE, MpiJobTemplate
from orb_mpi_job.strategy import MpiJobConfig, MpiJobStrategy


class MpiJobTemplateDTOConfig(K8sTemplateDTOConfig):
    """Template extension container registered for the type."""


class MpiJobDefaultsLoader:
    def load_defaults(self) -> dict[str, Any]:
        return {
            "provider": {
                "provider_defaults": {
                    PROVIDER_TYPE: {
                        "handlers": {
                            "KubernetesMPIJob": {
                                "handler_class": "KubernetesMPIJobHandler",
                                "supports_spot": False,
                                "supports_ondemand": True,
                            }
                        },
                        "template_defaults": {
                            "provider_api": "KubernetesMPIJob",
                            "machine_image": "mpioperator/base:latest",
                        },
                    }
                }
            }
        }


class MpiJobPlugin(ProviderPlugin):
    provider_name = PROVIDER_TYPE

    def strategy_factory(self) -> Any:
        return functools.partial(
            create_k8s_strategy, strategy_class=MpiJobStrategy, config_class=MpiJobConfig
        )

    def config_factory(self) -> Any:
        return lambda data: MpiJobConfig(**provider_config_mapping(data))

    def strategy_class(self) -> Optional[type]:
        return MpiJobStrategy

    def default_api(self) -> Optional[str]:
        return "KubernetesMPIJob"

    def display_name(self) -> Optional[str]:
        return "Kubeflow MPIJob"

    def provider_settings_class(self) -> Optional[type]:
        return MpiJobConfig

    def template_dto_config(self) -> Any:
        return MpiJobTemplateDTOConfig

    def template_class(self) -> Optional[type]:
        return MpiJobTemplate

    def cli_spec(self) -> Any:
        return K8sCLISpec()

    def field_mapping(self) -> Any:
        return K8sFieldMapping()

    def defaults_loader(self) -> Any:
        return MpiJobDefaultsLoader()

    def template_example_generator(self, container: Any) -> Any:
        return KubernetesTemplateExampleGeneratorAdapter(strategy_class=MpiJobStrategy)
```

The CLI spec and field mapping above are the Kubernetes provider's; replace
them to give the type its own options and field names.  Rows without a
`provider_type` are built as the type's template class only when the type's
`template_defaults` carry `"provider_type": "mpijob"`, so add it to the
defaults loader's `template_defaults` when rows should omit it.

### RBAC additions

The MPIJob handler creates `kubeflow.org/v2beta1/mpijobs` objects.
The operator running ORB needs additional RBAC verbs on top of the
baseline [`rbac.yaml`](rbac.yaml):

```yaml
- apiGroups: ["kubeflow.org"]
  resources: ["mpijobs"]
  verbs: ["get", "list", "watch", "create", "patch", "delete"]
- apiGroups: ["kubeflow.org"]
  resources: ["mpijobs/status"]
  verbs: ["get"]
```

Apply by either adding the rules to your existing Role or by shipping a
companion `Role` in the plugin's own manifests.

### Testing

Plugin tests can reuse ORB's kubernetes-client mocking utilities:

```python
# tests/test_mpijob_handler.py
from unittest.mock import MagicMock

import pytest

from orb.providers.k8s.configuration.config import K8sProviderConfig
from orb.providers.k8s.infrastructure.k8s_client import K8sClient
from orb_mpi_job.handler import KubernetesMPIJobHandler


@pytest.fixture
def handler() -> KubernetesMPIJobHandler:
    client = MagicMock(spec=K8sClient)
    config = K8sProviderConfig(namespace="orb-test")
    return KubernetesMPIJobHandler(
        kubernetes_client=client,
        config=config,
        logger=MagicMock(),
    )


def test_provider_api(handler: KubernetesMPIJobHandler) -> None:
    assert handler.PROVIDER_API == "KubernetesMPIJob"
```

A quick smoke test for entry-point wiring:

```python
import importlib.metadata as md


def test_entry_point_is_discoverable() -> None:
    eps = md.entry_points(group="orb.providers")
    assert any(ep.name == "mpijob" for ep in eps)
```

### Installing the plugin

```bash
pip install orb-py[k8s]
pip install orb-mpi-job
```

ORB's startup discovery walks every distribution that ships an
`orb.providers` entry-point; no further configuration is needed beyond a
provider instance of type `mpijob` in the configuration.  Verify with:

```bash
orb providers list
```

The list includes the `mpijob` provider type next to the built-in ones.

## Building a provider type on the Kubernetes provider

A plugin handler adds a workload kind to the `k8s` provider type. A provider
that needs its own type name, defaults, capabilities and handlers (for
example one that creates custom resources) subclasses `K8sProviderStrategy`
instead and overrides the class attributes that differ. Every attribute
defaults to the Kubernetes provider's own value.

| Attribute | Controls |
|---|---|
| `_PROVIDER_TYPE`, `_CONFIG_CLASS` | type name, config class (own `label_prefix` and environment prefix) |
| `_DEFAULTS_RESOURCE` | `(package, file)` of the bundled defaults JSON |
| `_DEFAULT_API`, `_API_ALIASES` | API used when a request names none, spelling aliases |
| `_HANDLER_CLASSES`, `_TEMPLATE_CLASS` | handler per `provider_api`, template class requests are upcast to |
| `_CAPABILITY_SERVICE_CLASS` | override `_build_capabilities` to declare operations and APIs |
| `_DAEMON_SERVICES` | which of `reconciler`, `watch`, `orphan_gc`, `node_watcher`, `events_watcher` run |
| `_ORPHAN_GC_KINDS` | kinds the orphan GC sweeps: `PODS` and/or namespaced `K8sCustomResource` kinds |
| `_CANCEL_KINDS` | `CancelKind(kind, list_names, delete)` entries `cancel_resource` covers |
| `_RESOURCE_NAME_KEYS`, `_HEALTH_CHECK_NAME` | `provider_data` keys for controller names, health check name |

Handlers add two class attributes: `resource_ids_name_machines` (the ids an
acquire reports are machine names, so a status poll reconciles them) and
`timeout_delete_enabled` (a timed-out pod may be deleted by name; set it to
`False` for a handler whose machines are not pods). A handler whose machines
are not pods also overrides `read_pods_for_return`, and records the machine
names it created under `provider_data["pod_names"]`.

`get_supported_apis` returns the keys of `_HANDLER_CLASSES`, so the handler
table is the type's list of provider APIs; the capability and template
validation services the strategy builds use the same list. A type that builds
its own `K8sTemplateValidator` or `K8sTemplateAdapter` passes it as
`supported_apis`. The capability set is declared in `_build_capabilities`; the
`deletes_pods_without_request_record` feature is added after it, so an
override cannot leave it out. A type whose `get_capabilities` omits
`START_INSTANCES` and `STOP_INSTANCES` is refused those operations.

Register the type with a `ProviderPlugin` subclass whose `strategy_factory` is
`functools.partial(create_k8s_strategy, strategy_class=..., config_class=...)`
and an entry point at `YourPlugin.register_plugin`; no
`orb.providers.<type>.registration` module is needed.  An in-tree type ships
that module (`register_<type>_provider`, `initialize_<type>_provider`,
`register_<type>_services_with_di`, `register_<type>_template_factory`) and
needs no entry point.  A row is built as the type's template class when it
carries `provider_type`, so include `"provider_type": "<type>"` in the type's
`template_defaults`.

The defaults assume pods. `_CANCEL_KINDS` (Pod, Deployment, StatefulSet, Job),
`_DAEMON_SERVICES` (all five services) and `timeout_delete_enabled = True` need
pod, apps and batch permissions, so a type that only creates custom resources
must override all three: supply its own cancel kinds, leave the pod-based
services (`reconciler`, `watch`, `node_watcher`, `events_watcher`) out of
`_DAEMON_SERVICES`, and set `timeout_delete_enabled = False` on its handlers.
The type's template class sets `DEFAULT_PROVIDER_TYPE` (inherited from
`K8sTemplate`, default `"k8s"`) to its own type name. A worked example lives in
`tests/providers/k8s/extension/`.

### Orphan cleanup for custom resources

With `orphan_gc` in `_DAEMON_SERVICES` and `orphan_gc_enabled` on, the orphan
garbage collector sweeps the kinds in `_ORPHAN_GC_KINDS` (default `(PODS,)`).
A type that creates custom resources lists them, and leaves `PODS` out if it
has no pod permissions:

```python
from orb.providers.k8s.reconciliation.custom_resources import K8sCustomResource


class MyStrategy(K8sProviderStrategy):
    _DAEMON_SERVICES = frozenset({"orphan_gc"})
    _ORPHAN_GC_KINDS = (K8sCustomResource("example.io", "v1", "widgets"),)
```

Custom objects follow the pod rules: only objects labelled `managed=true`
with this installation's `orb-instance` are listed; nothing is classified when
`orb_instance_id` is unset or the request lookup is missing, fails or returns
nothing; an orphan is deleted only with `auto_cleanup_orphans`, past
`orphan_min_age_seconds`, after a storage re-check, and with a uid
precondition so an object recreated under the same name is kept. Objects
without a request-id label or a uid, or already being deleted, are never
deleted; an orphan without a uid is warned about once, then logged at debug.
The GC refuses an empty `_ORPHAN_GC_KINDS`.

Only namespaced kinds are supported: an object without a namespace is never
an orphan. Built-in API groups (core, `apps`, `batch`, `autoscaling`,
`policy`, `extensions` and `*.k8s.io`) are refused. A kind whose CRD is not
installed, or that the provider's role may not list, is skipped with one
warning: once per kind for a missing CRD, once per kind and namespace for a
missing permission. It warns again if the kind lists and then fails again.
The role needs `list` and `delete` on each kind.

## Failure semantics

* If a plugin's entry-point callable raises, ORB logs the exception at
  `ERROR` and continues - the plugin is excluded but the rest of ORB
  boots normally, unless the entry-point name is a configured provider type
  (see above).
* If the entry-point's target module cannot be imported (missing
  dependency, syntax error), ORB logs at `ERROR` and skips it.
* If the registered handler raises at request time, the failure is
  routed through ORB's normal request-failure path (`OperationOutcome`
  → `Failed`).

## Versioning

Plugins should pin a compatible ORB range in their dependencies:

```toml
dependencies = [
  "orb-py[k8s]>=1.7,<2.0",
]
```

The plugin contract - `ProviderPlugin.register_plugin`, `K8sHandlerBase`,
`K8sProviderStrategy` and its class attributes, the
`orb.providers` entry-point group - is part of ORB's public surface
and follows semantic versioning.  Breaking changes will be called out
in `CHANGELOG.md` and held to major-version bumps.

## Further reading

* [Configuration reference](configuration.md) - every field your plugin
  can read off the provider config.
* [Handlers](handlers.md) - the four built-in handlers; copy them when
  in doubt about the contract.
* [Authentication](auth.md) - your plugin inherits the parent
  provider's auth path; no plugin-level auth wiring is required.
* [Adding a Provider](../../developer_guide/adding_a_provider.md) - full
  `ProviderPlugin`-based walkthrough for a fresh provider,
  including the `pyproject.toml` entry-point declaration and startup
  completeness check.
* `src/orb/providers/base/provider_plugin.py` - the `ProviderPlugin`
  abstract base class and the `register_plugin` entry-point hook.
* `src/orb/providers/aws/provider_plugin.py` - the AWS provider as a
  fully-populated `ProviderPlugin` reference.
