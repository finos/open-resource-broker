# KubeSwift provider (experimental)

The `kubeswift` provider runs each ORB machine as a
[KubeSwift](https://github.com/kubeswift-io/kubeswift) `SwiftSandbox`: an OCI
image booted as a microVM, with a VM boundary around the workload. A machine
is either checked out of a pre-booted `SwiftSandboxPool` (well under a second
when a slot is warm) or booted cold.

It is built on the [Kubernetes provider](../k8s/index.md) and uses the same
client, authentication and namespace settings. The KubeSwift API is
`v1alpha1`, so treat this provider as experimental: fields may change with
KubeSwift releases.

Install with `pip install "orb-py[kubeswift]"`; KubeSwift must be installed in
the cluster.

## Provider instance

```json
{
  "name": "kubeswift-sandboxes",
  "type": "kubeswift",
  "config": {
    "context": "my-cluster",
    "namespace": "sandboxes"
  }
}
```

The config accepts the same keys as the Kubernetes provider
([configuration](../k8s/configuration.md)); environment variables use the
`ORB_KUBESWIFT_` prefix. Sandboxes are labelled with the prefix
`kubeswift.orb.io` (`label_prefix`), so a Kubernetes provider instance on the
same cluster never matches them.

`orb providers add` takes `--kubeswift-namespace`, `--kubeswift-kubeconfig`
and `--kubeswift-context`.

With the Helm chart, set `provider.type: kubeswift` and list the namespaces in
`provider.kubeswift.namespaces` (empty means the release namespace). The chart
writes an in-cluster provider instance and creates the Role below in each
namespace. Templates go in `provider.kubeswift.templates`, in the format shown
under [Template](#template); the chart fills in `provider_type` and
`provider_api`.

## Template

```json
{
  "template_id": "ks-workers",
  "provider_type": "kubeswift",
  "provider_api": "KubeSwiftSandbox",
  "machine_image": "docker.io/library/alpine:3.20",
  "max_machines": 10,
  "pool": "workers",
  "command": ["/bin/sh", "-c", "exec my-worker"]
}
```

| Field | `SwiftSandbox` spec | Notes |
|---|---|---|
| `machine_image` | `image` | Required. For a pooled machine, must equal the pool's image. |
| `pool` | `poolRef` | Check out of this `SwiftSandboxPool`. Image, CPU, memory, network, node selector and image pull secret come from the pool; a template value that differs is refused. |
| `cpu`, `memory` | `cpu`, `memory` | Cold boot size (default one vCPU, `512Mi`). |
| `network_mode` | `network.mode` | `restricted` (default), `open`, `none`, `proxied` or `brokered`. |
| `command`, `args` | `command`, `args` | Lists of strings. |
| `env` | `env` | `[{"name": ..., "value": ...}]`, or a value from a Secret key with `valueFrom.secretKeyRef` (no other `valueFrom` source). |
| `working_dir` | `workingDir` | Absolute path. |
| `security_context` | `securityContext` | `run_as_user`, `run_as_group`, `run_as_non_root`. |
| `timeout`, `ttl` | `timeout`, `ttl` | Go durations, for example `"1h"`. |
| `node_selector`, `image_pull_secret` | `nodeSelector`, `imagePullSecret` | Cold boot. A pooled machine uses the pool's; a different value is refused. |
| `gpu_profile` or `gpu_resource_claim` | `gpuProfileRef` or `gpuResourceClaim` | A PCIe GPU for a cold boot. A pooled machine takes its GPU from the pool. |
| `scratch_disk` | `scratchDisk` | `{"blank": {"size": "10Gi"}}` or `{"pvc_ref": "name"}`; cold boot only. |
| `model` | `model` | `{"image_ref": "...", "mount_path": "/model"}`; cold boot only. |

With the HostFactory scheduler, write the fields in camelCase (`networkMode`,
`gpuProfile`, `scratchDisk`, `workingDir`); the names above are accepted too.

A `SwiftSandbox` is not a pod. `orb templates validate` and acquire refuse a
template that sets `machine_bootstrap` (there is no cloud-init) or a pod field
such as `resource_requests`, `volumes`, `tolerations` or `service_account`.

## Status

| `SwiftSandbox` | ORB machine |
|---|---|
| `Pending`, `Materializing` | `pending` |
| `Running`, guest not up yet | `launching` |
| `Running` with `GuestRunning=True` | `running` |
| still starting after `pod_timeout_seconds` (default 300) | `failed` |
| `Exporting`, or being deleted | `shutting-down` |
| `Completed` | `terminated` |
| `Failed` | `failed` |

A sandbox whose command exits is `Completed`, which ORB reports as
`terminated`, so a worker that should live until it is returned must keep
running. If every sandbox of a request exits before they are all running, the
request reads `failed` ("sandbox(es) not running: terminated"); if only some
do, it reads `partial`. `private_ip` is set only when the guest has a network-scope address;
the default NAT address is private to the launcher pod and is never reported.

A sandbox still starting after `pod_timeout_seconds` is reported `failed` but
is not deleted by the provider (the Kubernetes provider's
`delete_timed_out_pods` does nothing here); it is deleted when the machine is
returned.

Return deletes the named sandboxes and completes once none of them is listed
any more, whatever its phase. Cancel deletes a request's sandboxes.

## RBAC

The provider never reads pods. In each namespace it uses (`list` and `delete`
also cover the orphan cleanup):

```yaml
- apiGroups: ["sandbox.kubeswift.io"]
  resources: ["swiftsandboxes"]
  verbs: ["get", "list", "create", "delete"]
- apiGroups: ["sandbox.kubeswift.io"]
  resources: ["swiftsandboxpools"]
  verbs: ["get"]
```

## Orphan cleanup

If a create reaches the cluster after ORB gave up on the request (a client
timeout, a lost response), the sandbox belongs to no request ORB knows. The
Kubernetes provider's orphan garbage collector finds these: with the provider
config

```json
{
  "orb_instance_id": "orb-prod",
  "orphan_gc_enabled": true,
  "auto_cleanup_orphans": true
}
```

it lists this installation's `SwiftSandbox` objects every
`orphan_gc_interval_seconds` (default 300) and deletes those whose request is
not in ORB's storage. It follows the Kubernetes provider's rules: only objects
labelled with this `orb_instance_id`, nothing when the request lookup fails or
returns nothing, nothing younger than `orphan_min_age_seconds` (default 300), a
storage re-check before each delete, and a uid precondition so a sandbox
recreated under the same name is kept. With `auto_cleanup_orphans` off, orphans
are only logged. It never reads pods. While deletion is on, `orb cleanup`
warns before it prunes request history: sandboxes of pruned requests would be
deleted.

Sandboxes created before `orb_instance_id` was set carry no instance label and
are never deleted. As a backstop, set `ttl` on the template so KubeSwift deletes
a sandbox once it has finished, and `timeout` to bound how long one may run.
