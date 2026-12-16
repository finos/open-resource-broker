# Kubernetes handlers

The Kubernetes provider ships four handlers.  Each maps to one
`provider_api` value on the ORB template and to one native Kubernetes
workload primitive.

| `provider_api`           | Native object         | Selective release | Best for                                       |
|--------------------------|-----------------------|-------------------|------------------------------------------------|
| `Pod`          | `v1/Pod`              | yes (per pod)     | Short-lived workers; lowest blast radius.      |
| `Deployment`   | `apps/v1/Deployment`  | yes (cost-based)  | Long-running stateless services.               |
| `StatefulSet`  | `apps/v1/StatefulSet` | yes (ordinal)     | Workloads needing stable identity / storage.   |
| `Job`          | `batch/v1/Job`        | no                | Run-to-completion batches.                     |

## Decision tree

1. Does the workload need to run to completion (exit 0 and stop)?
   * Yes - use **`Job`**.
2. Does the workload need stable network identity or a per-replica
   PersistentVolume?
   * Yes - use **`StatefulSet`**.
3. Is the workload long-lived and stateless?
   * Yes - use **`Deployment`**.
4. Otherwise - use **`Pod`**.

## `Pod`

The Pod handler creates N bare pods directly via
`CoreV1Api.create_namespaced_pod`.  There is no controller in the
loop, so:

* `acquire_hosts` creates pods concurrently, capped at 50 in-flight
  creates to avoid apiserver throttling.
* `release_hosts` deletes the named pods.  A 404 is treated as
  best-effort "already gone".

This is the simplest handler and is the right default for ephemeral
worker pods (HPC scratch, CI agents, short-lived RPC workers).  Choose
it whenever you do not need controller-driven replica management.

### Template fields the Pod handler honours

| Template field      | Meaning                                                                  |
|---------------------|--------------------------------------------------------------------------|
| `image_id`          | Required.  Container image reference (`registry/name:tag`).  Mapped to `spec.containers[0].image`. |
| `namespace`         | Override the provider-level `namespace`.                                  |
| `resource_requests` | Container resource requests (e.g. `{"cpu":"1","memory":"2Gi"}`).          |
| `resource_limits`   | Container resource limits.                                                |
| `node_selector`     | `spec.nodeSelector`.                                                      |
| `tolerations`       | `spec.tolerations`.                                                       |
| `service_account`   | `spec.serviceAccountName`.                                                |
| `runtime_class`     | `spec.runtimeClassName`.                                                  |
| `env`               | Container environment variables.  Accepts a `dict[str,str]` or a list of `{"name":…,"value":…}` objects. |
| `image_pull_secret` | Single image-pull secret name added to `spec.imagePullSecrets`.           |
| `labels`            | Merged into pod metadata labels (ORB labels always win).                  |
| `annotations`       | Merged into pod metadata annotations.                                     |

## `Deployment`

The Deployment handler creates one `apps/v1/Deployment` per ORB request
with `spec.replicas = request.requested_count`.  Pods are owned by the
controller, so deleting a pod directly would cause the ReplicaSet to
re-create it - which would defeat ORB's "return this specific machine"
contract.

ORB uses the **`controller.kubernetes.io/pod-deletion-cost`** annotation
to drive selective termination.  When `release_hosts(machine_ids=[m1, m2])`
is called the handler:

1. Patches each victim pod with `pod-deletion-cost: "-9999"`.
2. Decrements `spec.replicas` by the number of victims.

The ReplicaSet controller then sorts the pod set by deletion cost
ascending and removes the annotated pods first.  The annotation is
stable since Kubernetes 1.22.

If `machine_ids` covers every pod in the request - or the caller passes
the deployment-name shortcut - the handler skips the cost annotation
and deletes the Deployment entirely so no idle controller is left behind.

The handler never deletes pods directly.  The controller stays in charge
of the actual termination so that `PodDisruptionBudget` and
`maxUnavailable` invariants remain honoured.

## `StatefulSet`

The StatefulSet handler creates one `apps/v1/StatefulSet` per ORB
request.  Pod ordinals are stable (`<sts-name>-0`, `<sts-name>-1`, ...)
which means selective release reduces to "scale down to the smallest
ordinal that keeps the surviving set contiguous":

* For `release_hosts([m_k])` the handler maps `m_k` to its ordinal `k`
  and patches `spec.replicas = max(ordinal_of_surviving_pods)+1`.  All
  pods with ordinal `>= replicas` are removed by the controller in
  reverse-ordinal order.
* Selective release of a non-tail pod (`m_1` in a 3-replica set) is
  rejected with a clear error - the StatefulSet ordering contract
  cannot honour it.  Callers wanting that behaviour should pick the
  Deployment handler instead.

Per-replica volumes declared via `volumeClaimTemplates` are honoured
unchanged.

## `Job`

The Job handler maps one ORB request to one `batch/v1/Job` with
`parallelism = completions = request.requested_count`.  Every requested
unit must exit `0` for the Job (and the ORB request) to be considered
complete.

Crucial invariants:

* **`backoffLimit = 0`** - ORB owns retry semantics at the request
  level.  The Job controller must not silently restart failed pods.
* **`restartPolicy = Never`** on the pod template - required when
  `backoffLimit=0`.
* **Selective release is not supported.**  `release_hosts` deletes the
  Job (cascade-deletes pods) regardless of how many `machine_ids` the
  caller passes.  Requested IDs are logged at info level for audit.

Choose the Job handler whenever the workload has a well-defined exit
condition.  If you find yourself needing to keep some Job pods running
after others succeed, the workload is conceptually a Deployment, not a
Job - switch handlers.

## Machines of a controller request

For `Deployment`, `StatefulSet` and `Job` the controller is the request's resource and
the pods it runs are its machines. A request lists no machine until its pods exist.

Known limitation: older requests list the controller's name as a machine. ORB ignores
that id when machines are returned, so returning it scales and deletes nothing. Such a
request keeps listing the controller name until it is cancelled or its real pods are
returned.

## Machine tags as pod labels

The provider supports `TAG_INSTANCES`: when ORB tags a machine (for example with the
Slurm node name `orb:node-name` after `orb machines request ... --nodes`), it patches the
tag onto the pod's `metadata.labels`. A container can then read it through the
downward API; see [Reading the Node Name on Kubernetes](../../slurm/integration_guide.md#reading-the-node-name-on-kubernetes).

A machine id is the pod name for every handler, so this works for the pods of `Pod`,
`Deployment`, `StatefulSet` and `Job` requests alike. The pod is looked up in the
provider's `namespace`, or in each entry of `namespaces`; with `namespaces: ["*"]` ORB
also searches the cluster for an ORB-managed pod with that name.

Tags map to labels as follows (defined in
`orb.providers.k8s.utilities.instance_tag_labels`):

| Tag key | Label key |
|---|---|
| `orb:<name>` | `<label_prefix>/<name>`, e.g. `orb:node-name` -> `orb.io/node-name` |
| a valid label key under the label prefix (`orb.io/team`) | unchanged |
| anything else (`team`, `app`, `kubernetes.io/hostname`, `Cost Centre`) | skipped |

Only keys under the provider's `label_prefix` are written. Deployments, StatefulSets,
Jobs and Services find their pods through label selectors such as `app` or
`pod-template-hash`, and changing one of those labels could detach a pod from its
controller, so `TAG_INSTANCES` leaves every label outside ORB's prefix alone.

A tag is also skipped when it would overwrite one of ORB's identity labels
(`<label_prefix>/managed`, `request-id`, `machine-id`, `provider-api`, `template-id`,
`orb-instance`, and the legacy `symphony/open-resource-broker-reqid`) or when its value is not a valid label value (at most 63 characters,
alphanumeric at both ends, `-`, `_` and `.` inside). Values are never truncated or
rewritten. Skipped tags are logged and reported per machine in the operation result and
do not fail it. A pod that cannot be found or patched is reported per machine and fails
the operation with `TAG_OPERATION_FAILED`, as on AWS.

When ORB reads a pod, each `<label_prefix>/<name>` label is also reported as the tag
`orb:<name>`, so a pod that already carries its node name is not patched again on the
next status sync. Labels belong to the pod object: a pod that a controller recreates
starts without them. While its request is still in progress, the next status sync finds
the name missing and labels it again; once the request has finished, ORB no longer
reconciles its node names, so a `StatefulSet` pod recreated under the same name after
that loses its `node-name` label.

RBAC: `patch` on `pods`, already granted by [`rbac.yaml`](rbac.yaml) for the Pod
handler. `namespaces: ["*"]` also uses the cluster-wide `list` on `pods` that the
ClusterRole there grants.

## Cross-handler defaults

All handlers honour the provider-level defaults from
[`K8sProviderConfig`](configuration.md):

* `default_node_selector` is merged into every pod's `nodeSelector`.
* `default_tolerations` are appended to every pod's `tolerations`.
* `default_image_pull_secret` is added when none is set on the template.
* `label_prefix` controls the namespace of ORB-emitted labels.

Per-template values always win over provider-level defaults.  ORB's
own labels (`orb.io/managed`, `orb.io/request-id`, `orb.io/machine-id`,
`orb.io/provider-api`) cannot be overridden - the reconciler and the
HostFactory adapter depend on them.

## Choosing a `provider_api` at template-generate time

```bash
# Pod (default)
orb templates generate --provider-name kubernetes --provider-api Pod

# Deployment
orb templates generate --provider-name kubernetes --provider-api Deployment

# StatefulSet
orb templates generate --provider-name kubernetes --provider-api StatefulSet

# Job
orb templates generate --provider-name kubernetes --provider-api Job
```

Existing templates can be retargeted by editing the `provider_api` field
in-place.  The handler dispatch happens at request time, not at
template-create time.
