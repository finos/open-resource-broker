"""Render-level checks for the Helm chart (skipped when helm, yq or jq is missing)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(
        any(shutil.which(tool) is None for tool in ("helm", "yq", "jq")),
        reason="helm, yq and jq are required",
    ),
]

CHART = Path(__file__).resolve().parents[3] / "deploy" / "helm" / "orb"
FIXTURES = sorted((CHART / "ci").glob("*-values.yaml"))
TAG = ["--set", "image.tag=0.0.0-ci"]


def render(*args: str) -> list[dict]:
    out = subprocess.run(
        ["helm", "template", "orb", str(CHART), "--namespace", "orb", *TAG, *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    ).stdout
    return [d for d in yaml.safe_load_all(out) if d]


def docker_json(docs: list[dict]) -> dict:
    cm = next(d for d in docs if d["kind"] == "ConfigMap" and "docker.json" in d.get("data", {}))
    return json.loads(cm["data"]["docker.json"])


def test_render_checks_script_passes():
    result = subprocess.run(
        ["bash", str(CHART / "ci" / "render-checks.sh")],
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda p: p.name)
def test_every_fixture_renders_a_config_without_a_wildcard_host(fixture):
    config = docker_json(render("-f", str(fixture)))
    hosts = [h.strip() for h in config["server"]["trusted_hosts"]]
    assert hosts and "*" not in hosts


def test_subdomain_wildcards_are_kept():
    config = docker_json(render("--set", "server.trustedHosts[0]=*.example.com"))
    assert "*.example.com" in config["server"]["trusted_hosts"]


def test_sql_storage_is_refused_without_driver_support():
    result = subprocess.run(
        ["helm", "template", "orb", str(CHART), *TAG, "--set", "storage.type=sql"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode != 0
    assert "requires an ORB image with PostgreSQL driver support" in result.stderr


def test_dynamodb_storage_has_no_pvc_and_names_its_tables():
    docs = render("-f", str(CHART / "ci" / "dynamodb-values.yaml"))
    assert not [d for d in docs if d["kind"] == "PersistentVolumeClaim"]
    config = docker_json(docs)
    assert config["storage"]["strategy"] == "dynamodb"
    assert config["provider"]["providers"][0]["config"]["storage"]["dynamodb"] == {
        "table_prefix": "orb-ci",
        "region": "eu-west-1",
    }
    volumes = {
        v["name"]: v
        for d in docs
        if d["kind"] == "Deployment"
        for v in d["spec"]["template"]["spec"]["volumes"]
    }
    assert "emptyDir" in volumes["orb-data"]


def test_the_api_service_selects_the_api_pod():
    docs = render()
    selector = next(d for d in docs if d["kind"] == "Service")["spec"]["selector"]
    labels = next(d for d in docs if d["kind"] == "Deployment")["spec"]["template"]["metadata"][
        "labels"
    ]
    assert all(labels.get(k) == v for k, v in selector.items())


def test_election_is_absent_from_the_default_render():
    for provider in ("aws", "k8s"):
        docs = render("--set", f"provider.type={provider}")
        assert "leader_election" not in docker_json(docs)["server"]
        assert docs == render(
            "--set", f"provider.type={provider}", "--set", "leaderElection.enabled=false"
        )
        assert not [
            d for d in docs if d["kind"] == "Role" and d["metadata"]["name"].endswith("-lease")
        ]
        deployment = next(d for d in docs if d["kind"] == "Deployment")
        assert deployment["spec"]["template"]["spec"]["automountServiceAccountToken"] is (
            provider == "k8s"
        )


def test_the_rendered_election_settings_load_into_the_server_config():
    from orb.config.schemas.server_schema import ServerConfig

    block = docker_json(render("-f", str(CHART / "ci" / "leader-election-values.yaml")))["server"]
    config = ServerConfig.model_validate(block)  # type: ignore[attr-defined]
    assert config.leader_election.enabled and config.leader_election.lease_name == "orb-reconciler"


def test_the_rendered_kubeswift_settings_load_into_the_provider_config():
    from orb.providers.kubeswift.configuration.config import create_kubeswift_config

    provider = docker_json(render("-f", str(CHART / "ci" / "kubeswift-values.yaml")))["provider"]
    entry = provider["providers"][0]
    assert entry["type"] == provider["default_provider_type"] == "kubeswift"
    config = create_kubeswift_config(entry["config"])
    assert config.in_cluster is True
    assert config.namespace == "orb"  # the release namespace is listed, so it is the default
    assert config.namespaces == ["sandboxes", "orb"]


def test_the_rendered_kubeswift_templates_load_as_kubeswift_templates():
    from orb.providers.kubeswift.domain.template.kubeswift_template import KubeSwiftTemplate

    docs = render("-f", str(CHART / "ci" / "kubeswift-values.yaml"))
    configmap = next(d for d in docs if d["kind"] == "ConfigMap")
    rendered = json.loads(configmap["data"]["kubeswift_templates.json"])
    assert rendered["scheduler_type"] == "default"
    templates = [KubeSwiftTemplate.model_validate(row) for row in rendered["templates"]]
    assert [t.template_id for t in templates] == ["sandbox-pooled", "sandbox-cold"]
    assert {(t.provider_type, t.provider_api) for t in templates} == {
        ("kubeswift", "KubeSwiftSandbox")
    }
    assert templates[0].pool == "workers"
    assert templates[1].pool is None and templates[1].memory == "512Mi"


def test_a_63_character_name_still_gives_a_valid_lease_name():
    from orb.config.schemas.server_schema import LeaderElectionConfig

    docs = render("--set", "leaderElection.enabled=true", "--set", f"fullnameOverride={'a' * 63}")
    name = docker_json(docs)["server"]["leader_election"]["lease_name"]
    role = next(d for d in docs if d["kind"] == "Role" and d["metadata"]["name"].endswith("-lease"))
    assert len(name) == 62 and role["rules"][0]["resourceNames"] == [name]
    assert LeaderElectionConfig(lease_name=name).lease_name == name


DYNAMODB = ["-f", str(CHART / "ci" / "dynamodb-values.yaml")]


def helm_template(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["helm", "template", "orb", str(CHART), "--namespace", "orb", *TAG, *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def test_three_replicas_render_with_dynamodb_and_election():
    docs = render(*DYNAMODB, "--set", "leaderElection.enabled=true", "--set", "replicaCount=3")
    deployment = next(d for d in docs if d["kind"] == "Deployment")
    assert deployment["spec"]["replicas"] == 3
    role = next(d for d in docs if d["kind"] == "Role" and d["metadata"]["name"].endswith("-lease"))
    binding = next(d for d in docs if d["kind"] == "RoleBinding")
    lease_name = docker_json(docs)["server"]["leader_election"]["lease_name"]
    assert role["rules"][0]["resourceNames"] == [lease_name]
    assert role["metadata"]["namespace"] == "orb" == binding["metadata"]["namespace"]
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
    assert (
        binding["subjects"][0]["name"]
        == deployment["spec"]["template"]["spec"]["serviceAccountName"]
    )


def test_update_strategy_is_rolling_for_dynamodb_and_recreate_for_local_storage():
    strategy = next(d for d in render(*DYNAMODB) if d["kind"] == "Deployment")["spec"]["strategy"]
    assert strategy == {"type": "RollingUpdate"}
    for storage in ("json", "sqlite"):
        docs = render("--set", f"storage.type={storage}")
        assert next(d for d in docs if d["kind"] == "Deployment")["spec"]["strategy"] == {
            "type": "Recreate"
        }


def test_one_replica_still_renders_with_dynamodb_and_election():
    docs = render(*DYNAMODB, "--set", "leaderElection.enabled=true", "--set", "replicaCount=1")
    assert next(d for d in docs if d["kind"] == "Deployment")["spec"]["replicas"] == 1


def test_two_replicas_are_refused_with_dynamodb_but_no_election():
    result = helm_template(*DYNAMODB, "--set", "replicaCount=2")
    assert result.returncode != 0
    assert "needs leaderElection.enabled=true and rbac.create=true" in result.stderr


def test_two_replicas_are_refused_with_dynamodb_and_election_but_no_rbac():
    result = helm_template(
        *DYNAMODB,
        "--set",
        "leaderElection.enabled=true",
        "--set",
        "rbac.create=false",
        "--set",
        "replicaCount=2",
    )
    assert result.returncode != 0
    assert "rbac.create=true" in result.stderr


@pytest.mark.parametrize("storage", ["json", "sqlite"])
def test_two_replicas_are_refused_with_local_storage(storage):
    result = helm_template(
        "--set", f"storage.type={storage}", "--set", "leaderElection.enabled=true",
        "--set", "replicaCount=2",
    )  # fmt: skip
    assert result.returncode != 0
    assert "allow a single writer" in result.stderr
