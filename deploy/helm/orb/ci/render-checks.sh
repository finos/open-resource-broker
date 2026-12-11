#!/usr/bin/env bash
# Render-time checks for the ORB chart: values the chart must reject and the
# namespace, RBAC and image settings it must produce. Needs helm, yq and jq.
# Usage: deploy/helm/orb/ci/render-checks.sh
set -euo pipefail

chart="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
failures=0

fail() {
    echo "FAIL: $*" >&2
    failures=$((failures + 1))
}

render() {
    helm template orb "$chart" --namespace team-x "$@"
}

# Render must fail and print a message matching $1.
expect_reject() {
    local pattern="$1"
    shift
    local out
    if out=$(render "$@" 2>&1); then
        fail "expected rejection ($pattern) for: $*"
    elif ! grep -q -- "$pattern" <<<"$out"; then
        fail "rejection for '$*' does not mention '$pattern': $out"
    fi
}

provider_config() {
    yq 'select(.kind == "ConfigMap") | .data["docker.json"]' | jq -c '.provider.providers[0].config'
}

rbac_objects() {
    yq -N 'select(.kind == "Role" or .kind == "RoleBinding" or .kind == "ClusterRole" or .kind == "ClusterRoleBinding") | .kind + "/" + (.metadata.namespace // "")' | sort | tr '\n' ' '
}

expect_eq() {
    local what="$1" got="$2" want="$3"
    if [ "$got" != "$want" ]; then
        fail "$what: got '$got', want '$want'"
    fi
}

tag=(--set image.tag=0.0.0-ci)

# Storage is single-writer.
expect_reject "replicaCount=2" "${tag[@]}" --set replicaCount=2
expect_reject "replicaCount=2" "${tag[@]}" --set storage.type=sqlite --set replicaCount=2

# The chart does not fall back to appVersion for the image.
expect_reject "image.tag is required"
out=$(render "${tag[@]}" | yq -N 'select(.kind == "Deployment") | .spec.template.spec.containers[0].image')
expect_eq "image" "$out" "ghcr.io/finos/open-resource-broker:0.0.0-ci"

# Default: the provider manages the release namespace, and RBAC covers it.
out=$(render "${tag[@]}")
expect_eq "default provider config" "$(provider_config <<<"$out")" \
    '{"in_cluster":true,"namespace":"team-x","namespaces":["team-x"],"node_watch_enabled":false}'
expect_eq "default rbac" "$(rbac_objects <<<"$out")" "Role/team-x RoleBinding/team-x "

# Explicit namespaces: a Role and RoleBinding in each, bound to the release ServiceAccount.
out=$(render "${tag[@]}" --set 'provider.k8s.namespaces={jobs-a,jobs-b}')
expect_eq "explicit provider config" "$(provider_config <<<"$out")" \
    '{"in_cluster":true,"namespace":"jobs-a","namespaces":["jobs-a","jobs-b"],"node_watch_enabled":false}'
expect_eq "explicit rbac" "$(rbac_objects <<<"$out")" \
    "Role/jobs-a Role/jobs-b RoleBinding/jobs-a RoleBinding/jobs-b "
out=$(yq -N 'select(.kind == "RoleBinding") | .subjects[0].namespace' <<<"$out" | sort -u)
expect_eq "rolebinding subject namespace" "$out" "team-x"

# The release namespace stays the default when it is in the list.
out=$(render "${tag[@]}" --set 'provider.k8s.namespaces={jobs-a,team-x}' | provider_config)
expect_eq "release namespace default" "$(jq -r .namespace <<<"$out")" "team-x"

# Cluster-scoped watch and node watch need the ClusterRole.
expect_reject "rbac.clusterScoped" "${tag[@]}" --set 'provider.k8s.namespaces={*}'
expect_reject "rbac.clusterScoped" "${tag[@]}" --set provider.k8s.nodeWatchEnabled=true
expect_reject "cannot be combined" "${tag[@]}" --set rbac.clusterScoped=true --set 'provider.k8s.namespaces={*,jobs-a}'
out=$(render "${tag[@]}" --set rbac.clusterScoped=true --set 'provider.k8s.namespaces={*}' --set provider.k8s.nodeWatchEnabled=true)
expect_eq "cluster-scoped rbac" "$(rbac_objects <<<"$out")" "ClusterRole/ ClusterRoleBinding/ "
expect_eq "cluster-scoped namespace" "$(provider_config <<<"$out" | jq -r .namespace)" "team-x"
# Users who manage RBAC themselves are not blocked.
render "${tag[@]}" --set rbac.create=false --set 'provider.k8s.namespaces={*}' >/dev/null \
    || fail "rbac.create=false with namespaces [*] must render"

# ClusterRole contents follow the configuration, never more than it needs.
cluster_rules() {
    yq -N -o=json 'select(.kind == "ClusterRole") | .rules' | jq -c '[.[] | {r: .resources, v: .verbs}]'
}
# Explicit namespaces: per-namespace Roles only, even with rbac.clusterScoped set.
out=$(render "${tag[@]}" --set rbac.clusterScoped=true --set 'provider.k8s.namespaces={jobs-a,jobs-b}')
expect_eq "explicit namespaces with clusterScoped" "$(rbac_objects <<<"$out")" \
    "Role/jobs-a Role/jobs-b RoleBinding/jobs-a RoleBinding/jobs-b "
# Node watch alone: a ClusterRole that can only read nodes.
out=$(render "${tag[@]}" --set rbac.clusterScoped=true --set provider.k8s.nodeWatchEnabled=true)
expect_eq "node watch rbac" "$(rbac_objects <<<"$out")" "ClusterRole/ ClusterRoleBinding/ Role/team-x RoleBinding/team-x "
expect_eq "node watch rules" "$(cluster_rules <<<"$out")" '[{"r":["nodes"],"v":["get","list","watch"]}]'
# Wildcard: the full workload rules cluster-wide, with nodes only when the node watch is on.
out=$(render "${tag[@]}" --set rbac.clusterScoped=true --set 'provider.k8s.namespaces={*}')
expect_eq "wildcard rbac" "$(rbac_objects <<<"$out")" "ClusterRole/ ClusterRoleBinding/ "
case "$(cluster_rules <<<"$out")" in
    *'"r":["pods"],"v":["get","list","watch","create","patch","delete"]'*'"r":["jobs"]'*) ;;
    *) fail "wildcard ClusterRole must carry the workload rules: $(cluster_rules <<<"$out")" ;;
esac
case "$(cluster_rules <<<"$out")" in *nodes*) fail "wildcard without node watch must not read nodes" ;; esac

# The AWS provider gets no Kubernetes RBAC.
out=$(render "${tag[@]}" --set provider.type=aws --set rbac.clusterScoped=true)
expect_eq "aws rbac" "$(rbac_objects <<<"$out")" ""

# The KubeSwift provider: its own Role in each namespace (SwiftSandbox objects, never pods),
# a ServiceAccount token, no ClusterRole and no wildcard.
ks=(--set provider.type=kubeswift)
out=$(render "${tag[@]}" "${ks[@]}")
expect_eq "kubeswift provider config" "$(provider_config <<<"$out")" \
    '{"in_cluster":true,"namespace":"team-x","namespaces":["team-x"]}'
expect_eq "kubeswift rbac" "$(rbac_objects <<<"$out")" "Role/team-x RoleBinding/team-x "
expect_eq "kubeswift rules" "$(yq -N -o=json 'select(.kind == "Role") | .rules' <<<"$out" | jq -c .)" \
    '[{"apiGroups":["sandbox.kubeswift.io"],"resources":["swiftsandboxes"],"verbs":["get","list","create","delete"]},{"apiGroups":["sandbox.kubeswift.io"],"resources":["swiftsandboxpools"],"verbs":["get"]}]'
expect_eq "kubeswift automount" \
    "$(yq -N 'select(.kind == "Deployment") | .spec.template.spec.automountServiceAccountToken' <<<"$out")" "true"
out=$(render "${tag[@]}" "${ks[@]}" --set 'provider.kubeswift.namespaces={sb-a,sb-b}')
expect_eq "kubeswift explicit config" "$(provider_config <<<"$out")" \
    '{"in_cluster":true,"namespace":"sb-a","namespaces":["sb-a","sb-b"]}'
expect_eq "kubeswift explicit rbac" "$(rbac_objects <<<"$out")" \
    "Role/sb-a Role/sb-b RoleBinding/sb-a RoleBinding/sb-b "
# provider.k8s settings do not leak into the kubeswift provider.
out=$(render "${tag[@]}" "${ks[@]}" --set 'provider.k8s.namespaces={jobs-a}')
expect_eq "kubeswift ignores k8s namespaces" "$(provider_config <<<"$out" | jq -c .namespaces)" '["team-x"]'
expect_reject "provider/kubeswift/namespaces/0" "${tag[@]}" "${ks[@]}" --set 'provider.kubeswift.namespaces={*}'
expect_reject "does not support" "${tag[@]}" "${ks[@]}" --skip-schema-validation --set 'provider.kubeswift.namespaces={*}'
expect_reject "applies to provider.type k8s only" "${tag[@]}" "${ks[@]}" --set rbac.clusterScoped=true
expect_eq "kubeswift without rbac.create" "$(render "${tag[@]}" "${ks[@]}" --set rbac.create=false | rbac_objects)" ""
# Templates: rendered into the ConfigMap and mounted beside docker.json, provider_type and
# provider_api filled in. No templates (or another provider type) renders no file and no mount.
ks_templates() {
    yq -N 'select(.kind == "ConfigMap") | .data["kubeswift_templates.json"] // ""'
}
ks_mounts() {
    yq -N 'select(.kind == "Deployment") | .spec.template.spec.containers[0].volumeMounts[] | select(.subPath) | .subPath' | tr '\n' ' '
}
tpl=(--set 'provider.kubeswift.templates[0].template_id=t1' --set 'provider.kubeswift.templates[0].pool=workers')
out=$(render "${tag[@]}" "${ks[@]}" "${tpl[@]}")
expect_eq "kubeswift templates" "$(ks_templates <<<"$out" | jq -c '[.scheduler_type, .templates]')" \
    '["default",[{"pool":"workers","provider_api":"KubeSwiftSandbox","provider_type":"kubeswift","template_id":"t1"}]]'
expect_eq "kubeswift templates mount" "$(ks_mounts <<<"$out")" "docker.json kubeswift_templates.json "
out=$(render "${tag[@]}" "${ks[@]}")
expect_eq "kubeswift no templates" "$(ks_templates <<<"$out")$(ks_mounts <<<"$out")" "docker.json "
out=$(render "${tag[@]}" "${tpl[@]}")
expect_eq "k8s ignores kubeswift templates" "$(ks_templates <<<"$out")$(ks_mounts <<<"$out")" "docker.json "
expect_reject "provider/kubeswift/templates/0': missing property 'template_id'" "${tag[@]}" "${ks[@]}" --set 'provider.kubeswift.templates[0].pool=workers'
expect_reject "provider/kubeswift/templates/0/provider_type" "${tag[@]}" "${ks[@]}" "${tpl[@]}" --set 'provider.kubeswift.templates[0].provider_type=k8s'

# With leader election the Lease Role sits beside the provider Role.
out=$(render "${tag[@]}" "${ks[@]}" --set leaderElection.enabled=true)
expect_eq "kubeswift with election" \
    "$(yq -N 'select(.kind == "Role") | .metadata.name' <<<"$out" | sort | tr '\n' ' ')" "orb orb-lease "

# Storage backends. SQL is refused until the image has a PostgreSQL driver.
expect_reject "requires an ORB image with PostgreSQL driver support" "${tag[@]}" --set storage.type=sql
expect_reject "requires an ORB image with PostgreSQL driver support" "${tag[@]}" --skip-schema-validation --set storage.type=sql
expect_reject "requires provider.type=aws" "${tag[@]}" --set storage.type=dynamodb
dynamo=(--set provider.type=aws --set storage.type=dynamodb)
expect_reject "needs leaderElection.enabled=true and rbac.create=true" "${tag[@]}" "${dynamo[@]}" --set replicaCount=2
out=$(render "${tag[@]}" "${dynamo[@]}")
expect_eq "no PVC for dynamodb" "$(yq -N 'select(.kind == "PersistentVolumeClaim") | .kind' <<<"$out")" ""
expect_eq "dynamodb strategy" "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -r .storage.strategy)" "dynamodb"
expect_eq "dynamodb table prefix" \
    "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -r '.provider.providers[0].config.storage.dynamodb.table_prefix')" "orb"
expect_eq "json keeps its PVC" \
    "$(render "${tag[@]}" | yq -N 'select(.kind == "PersistentVolumeClaim") | .kind')" "PersistentVolumeClaim"

# ReadWriteMany is refused for file storage, also when schema validation is skipped.
expect_reject "storage/persistence/accessMode" "${tag[@]}" --set storage.persistence.accessMode=ReadWriteMany
expect_reject "ReadWriteMany" "${tag[@]}" --skip-schema-validation --set storage.persistence.accessMode=ReadWriteMany
expect_reject "ReadWriteMany" "${tag[@]}" --skip-schema-validation --set storage.type=sqlite --set storage.persistence.accessMode=ReadWriteMany

# The wildcard host is refused on the final rendered list, from every source.
expect_reject "server/trustedHosts/0" "${tag[@]}" --set 'server.trustedHosts[0]=*'
expect_reject "trusted host list contains" "${tag[@]}" --skip-schema-validation --set 'server.trustedHosts[0]=*'
expect_reject "trusted host list contains" "${tag[@]}" --skip-schema-validation --set 'server.trustedHosts[0]= * '
expect_reject "trusted host list contains" "${tag[@]}" --set ingress.enabled=true --set 'ingress.hosts[0].host=*'
expect_reject "trusted host list contains" "${tag[@]}" --skip-schema-validation --set ingress.enabled=true --set 'ingress.hosts[0].host=*'
expect_reject "must not set" "${tag[@]}" --set 'extraEnv[0].name=HF_SERVER_TRUSTED_HOSTS' --set 'extraEnv[0].value=*'
expect_reject "must not set" "${tag[@]}" --set 'extraEnv[0].name=ORB_SERVER_TRUSTED_HOSTS' \
    --set 'extraEnv[0].valueFrom.secretKeyRef.name=s' --set 'extraEnv[0].valueFrom.secretKeyRef.key=k'
out=$(render "${tag[@]}" --set 'server.trustedHosts[0]=*.example.com' \
    | yq 'select(.kind == "ConfigMap") | .data["docker.json"]' | jq -c '.server.trusted_hosts')
case "$out" in *'"*.example.com"'*) ;; *) fail "subdomain wildcard host must be kept: $out" ;; esac

# Leader election is off by default and adds nothing until enabled.
aws=(--set provider.type=aws)
out=$(render "${tag[@]}" "${aws[@]}")
expect_eq "default render has no Lease role" "$(rbac_objects <<<"$out")" ""
expect_eq "aws automount off by default" \
    "$(yq -N 'select(.kind == "Deployment") | .spec.template.spec.automountServiceAccountToken' <<<"$out")" "false"
case "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out")" in
    *leader_election*) fail "leader_election must be absent while it is disabled" ;;
esac
expect_eq "k8s automount" \
    "$(render "${tag[@]}" | yq -N 'select(.kind == "Deployment") | .spec.template.spec.automountServiceAccountToken')" "true"

# Enabled: a token, a Lease Role limited to one name, and the setting in the config.
out=$(render "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true)
expect_eq "lease rbac" "$(rbac_objects <<<"$out")" "Role/team-x RoleBinding/team-x "
expect_eq "aws automount with election" \
    "$(yq -N 'select(.kind == "Deployment") | .spec.template.spec.automountServiceAccountToken' <<<"$out")" "true"
expect_eq "lease rules" "$(yq -N -o=json 'select(.kind == "Role") | .rules' <<<"$out" | jq -c .)" \
    '[{"apiGroups":["coordination.k8s.io"],"resources":["leases"],"resourceNames":["orb-reconciler"],"verbs":["get","update"]},{"apiGroups":["coordination.k8s.io"],"resources":["leases"],"verbs":["create"]}]'
expect_eq "lease binding" "$(yq -N 'select(.kind == "RoleBinding") | .subjects[0].name' <<<"$out")" "orb"
expect_eq "lease config" "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -c .server.leader_election)" \
    '{"enabled":true,"lease_name":"orb-reconciler"}'
# rbac.create=false: the operator grants the rule; the election is still configured.
out=$(render "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true --set rbac.create=false)
expect_eq "no lease rbac when rbac.create=false" "$(rbac_objects <<<"$out")" ""
expect_eq "election configured without rbac" \
    "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -r .server.leader_election.enabled)" "true"
# The Role must not go to the namespace default ServiceAccount.
expect_reject "serviceAccount.name" "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true --set serviceAccount.create=false
out=$(render "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true --set serviceAccount.create=false --set serviceAccount.name=shared)
expect_eq "binding to an existing ServiceAccount" "$(yq -N 'select(.kind == "RoleBinding") | .subjects[0].name' <<<"$out")" "shared"
# More than one replica needs dynamodb, election and the Lease Role; local storage stays single-writer.
expect_reject "needs leaderElection.enabled=true and rbac.create=true" "${tag[@]}" "${dynamo[@]}" --set leaderElection.enabled=true --set rbac.create=false --set replicaCount=2
expect_reject "json and sqlite storage allow a single writer" "${tag[@]}" --set leaderElection.enabled=true --set replicaCount=2
expect_reject "json and sqlite storage allow a single writer" "${tag[@]}" --set storage.type=sqlite --set leaderElection.enabled=true --set replicaCount=2
out=$(render "${tag[@]}" "${dynamo[@]}" --set leaderElection.enabled=true --set replicaCount=3)
expect_eq "replicas with dynamodb and election" "$(yq -N 'select(.kind == "Deployment") | .spec.replicas' <<<"$out")" "3"
expect_eq "dynamodb update strategy" "$(yq -N 'select(.kind == "Deployment") | .spec.strategy.type' <<<"$out")" "RollingUpdate"
expect_eq "local storage update strategy" "$(render "${tag[@]}" | yq -N 'select(.kind == "Deployment") | .spec.strategy.type')" "Recreate"
expect_eq "lease role with replicas" "$(rbac_objects <<<"$out")" "Role/team-x RoleBinding/team-x "
expect_eq "role lease matches config" "$(yq -N 'select(.kind == "Role") | .rules[0].resourceNames[0]' <<<"$out")" \
    "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -r .server.leader_election.lease_name)"
# A long release name keeps the Lease name a valid DNS label, identically in the Role and the config.
long=$(printf 'a%.0s' $(seq 1 63))
out=$(render "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true --set "fullnameOverride=$long")
want="$(printf 'a%.0s' $(seq 1 51))-reconciler"
expect_eq "long lease role name" "$(yq -N 'select(.kind == "Role") | .rules[0].resourceNames[0]' <<<"$out")" "$want"
expect_eq "long lease config name" \
    "$(yq 'select(.kind == "ConfigMap") | .data["docker.json"]' <<<"$out" | jq -r .server.leader_election.lease_name)" "$want"
expect_eq "lease name length" "${#want}" "62"
expect_reject "leaseName" "${tag[@]}" "${aws[@]}" --set leaderElection.enabled=true --set "leaderElection.leaseName=$long-reconciler"

# Telemetry is off by default: no collector objects and no observability block.
collector_kinds() {
    yq -N 'select(.metadata.name | test("otel-collector$")) | .kind' | sort | tr '\n' ' '
}
docker_json() {
    yq -N 'select(.kind == "ConfigMap" and .metadata.name == "orb-config") | .data["docker.json"]'
}
out=$(render "${tag[@]}")
expect_eq "default has no collector" "$(collector_kinds <<<"$out")" ""
expect_eq "default has no observability block" "$(docker_json <<<"$out" | jq 'has("observability")')" "false"

# observability.enabled needs somewhere to export to; unknown keys are refused.
expect_reject "observability.enabled needs a collector" "${tag[@]}" --set observability.enabled=true
expect_reject "observability" "${tag[@]}" --set observability.bogus=1
expect_reject "observability/collector" "${tag[@]}" --set observability.collector.bogus=1

# Enabled with the in-chart collector.
obs=(--set observability.enabled=true --set observability.collector.enabled=true)
out=$(render "${tag[@]}" "${obs[@]}")
expect_eq "collector objects" "$(collector_kinds <<<"$out")" "ConfigMap Deployment Service "
expect_eq "orb observability block" "$(docker_json <<<"$out" | jq -c '.observability')" \
    '{"enabled":true,"metrics_exporters":["prometheus","otlp"],"traces_exporter":"otlp","logs_exporter":"otlp","otlp_endpoint":"http://orb-otel-collector.team-x.svc:4317"}'
collector_config() {
    yq -N 'select(.kind == "ConfigMap" and .metadata.name == "orb-otel-collector") | .data["otel-collector.yaml"]'
}
expect_eq "collector pipelines" \
    "$(collector_config <<<"$out" | yq -o=json '.service.pipelines | keys' | jq -c .)" '["logs","metrics","traces"]'
expect_eq "collector receivers" \
    "$(collector_config <<<"$out" | yq -o=json '.receivers.otlp.protocols | keys' | jq -c .)" '["grpc","http"]'
# The ORB Service never selects collector pods.
orb_selector=$(yq -N 'select(.kind == "Service" and .metadata.name == "orb") | .spec.selector."app.kubernetes.io/name"' <<<"$out")
collector_labels=$(yq -N 'select(.kind == "Deployment" and .metadata.name == "orb-otel-collector") | .spec.template.metadata.labels."app.kubernetes.io/name"' <<<"$out")
if [ "$orb_selector" = "$collector_labels" ]; then
    fail "collector pods carry the ORB selector label $orb_selector"
fi
# extraExporters reach every pipeline.
out=$(render "${tag[@]}" "${obs[@]}" --set 'observability.collector.extraExporters.otlphttp/backend.endpoint=https://otlp.example.com')
expect_eq "extra exporter pipelines" \
    "$(collector_config <<<"$out" | yq -o=json '[.service.pipelines[].exporters] | unique' | jq -c .)" '[["debug","otlphttp/backend"]]'
expect_eq "extra exporter definition" \
    "$(collector_config <<<"$out" | yq -o=json '.exporters."otlphttp/backend".endpoint' | jq -r .)" "https://otlp.example.com"
# An external endpoint without the collector.
out=$(render "${tag[@]}" --set observability.enabled=true --set observability.otlpEndpoint=http://collector.monitoring:4317)
expect_eq "external endpoint" "$(docker_json <<<"$out" | jq -r '.observability.otlp_endpoint')" "http://collector.monitoring:4317"
expect_eq "no collector with an external endpoint" "$(collector_kinds <<<"$out")" ""

# The PrometheusRule is off by default and carries the packaged rules when enabled.
expect_eq "no PrometheusRule by default" "$(yq -N 'select(.kind == "PrometheusRule") | .kind' <<<"$out")" ""
out=$(render "${tag[@]}" --set observability.prometheusRule.enabled=true --set observability.prometheusRule.labels.release=prom)
expect_eq "PrometheusRule kind" "$(yq -N 'select(.kind == "PrometheusRule") | .kind' <<<"$out")" "PrometheusRule"
expect_eq "PrometheusRule groups" \
    "$(yq -N 'select(.kind == "PrometheusRule") | .spec.groups[].name' <<<"$out" | tr '\n' ' ')" \
    "orb-slo-recording orb-slo-alerts orb-telemetry-pipeline "
expect_eq "PrometheusRule labels" "$(yq -N 'select(.kind == "PrometheusRule") | .metadata.labels.release' <<<"$out")" "prom"
expect_reject "observability/prometheusRule" "${tag[@]}" --set observability.prometheusRule.bogus=1

# The packaged chart carries the collector configuration the template reads.
pkg=$(mktemp -d)
helm package "$chart" --destination "$pkg" --version 0.0.0-ci --app-version 0.0.0 >/dev/null
listing=$(tar tzf "$pkg"/orb-0.0.0-ci.tgz)
if ! grep -q '^orb/files/otel-collector.yaml$' <<<"$listing"; then
    fail "files/otel-collector.yaml is missing from the packaged chart"
fi
if ! grep -q '^orb/files/prometheus-rules.yaml$' <<<"$listing"; then
    fail "files/prometheus-rules.yaml is missing from the packaged chart"
fi
rm -r "${pkg:?}"

if [ "$failures" -ne 0 ]; then
    echo "$failures render check(s) failed" >&2
    exit 1
fi
echo "all render checks passed"
