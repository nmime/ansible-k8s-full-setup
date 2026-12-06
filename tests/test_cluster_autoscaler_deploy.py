# @requirements REQ-PLATFORM-001
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_autoscaler_has_a_reproducible_secret_safe_playbook():
    path = ROOT / "playbooks" / "deploy_cluster_autoscaler.yml"
    playbook = yaml.safe_load(path.read_text(encoding="utf-8"))
    play = playbook[0]

    assert play["hosts"] == "localhost"
    assert play["environment"]["KUBECONFIG"] == "{{ _cluster_autoscaler_kubeconfig }}"
    assert play["roles"] == [{"role": "k8s-cluster-autoscaler"}]
    text = path.read_text(encoding="utf-8")
    assert "lookup('env', 'HCLOUD_TOKEN')" in text
    assert "bootstrap-token-{{ ca_bootstrap_token_id }}" in text
    assert "ca_ca_cert_pem" in text
    assert "expiration:" not in text
    assert text.count("no_log: true") >= 8


def test_autoscaler_defaults_are_parameterized_and_have_no_credentials():
    defaults_path = (
        ROOT / "roles" / "k8s-cluster-autoscaler" / "defaults" / "main.yml"
    )
    defaults = yaml.safe_load(defaults_path.read_text(encoding="utf-8"))

    assert defaults["ca_node_group_name"] == "worker-cx43-autoscaled"
    assert defaults["ca_node_label_key"] == "platform.example.com/autoscaled"
    assert defaults["ca_deployment_replicas"] == 0
    assert defaults["ca_node_group_spec"] == (
        "0:0:cx43:hel1:worker-cx43-autoscaled"
    )
    assert defaults["ca_bootstrap_token_id"] == "caauto"
    assert defaults["ca_hcloud_network"] == ""
    assert defaults["ca_hcloud_firewall"] == ""
    assert defaults["ca_hcloud_ssh_key"] == ""
    assert defaults["ca_custom_registry_host"] == ""
    assert "ca_hcloud_token" not in defaults
    assert "ca_bootstrap_token" not in defaults
    assert "ca_ssh_pubkey" not in defaults
    assert "ca_ca_cert_pem" not in defaults


def test_autoscaler_deployment_uses_the_explicit_disabled_replica_count():
    template = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cluster-autoscaler.yaml.j2"
    ).read_text(encoding="utf-8")

    assert "replicas: {{ ca_deployment_replicas }}" in template


def test_autoscaler_role_removes_rendered_cloud_init():
    tasks = (
        ROOT / "roles" / "k8s-cluster-autoscaler" / "tasks" / "main.yml"
    ).read_text(encoding="utf-8")

    assert "Remove rendered cluster-autoscaler cloud-init" in tasks
    assert "state: absent" in tasks


def test_autoscaler_rbac_matches_kubernetes_135_informers():
    template_path = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cluster-autoscaler.yaml.j2"
    )
    rbac_text = template_path.read_text(encoding="utf-8").split(
        "---\napiVersion: apps/v1", 1,
    )[0]
    resources_by_group = {}
    for document in yaml.safe_load_all(rbac_text):
        if document and document.get("kind") == "ClusterRole":
            for rule in document["rules"]:
                for group in rule["apiGroups"]:
                    resources_by_group.setdefault(group, set()).update(
                        rule["resources"]
                    )

    assert {"storageclasses", "volumeattachments"} <= resources_by_group[
        "storage.k8s.io"
    ]
    assert {"jobs", "cronjobs"} <= resources_by_group["batch"]
    assert {"resourceslices", "deviceclasses", "resourceclaims"} <= (
        resources_by_group["resource.k8s.io"]
    )


def test_autoscaler_uses_cluster_config_and_runtime_ca_pem():
    tasks = (
        ROOT / "roles" / "k8s-cluster-autoscaler" / "tasks" / "main.yml"
    ).read_text(encoding="utf-8")
    manifest = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cluster-autoscaler.yaml.j2"
    ).read_text(encoding="utf-8")
    cloud_init = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cloud-init.yaml.j2"
    ).read_text(encoding="utf-8")

    assert "HCLOUD_CLUSTER_CONFIG" in manifest
    assert "HCLOUD_CLOUD_INIT" not in manifest
    assert "ca_node_label_key" in tasks
    assert 'cloudInit: "{{ _ca_cloud_init.content | b64decode }}"' in tasks
    assert "{{ ca_node_group_name }}:" not in tasks
    assert "{ca_node_group_name: _ca_node_config}" in tasks
    assert "ca_ca_cert_pem | indent(6)" in cloud_init
    assert "BEGIN CERTIFICATE" not in cloud_init


def test_autoscaler_kubelet_uses_a_bounded_resolver_file():
    cloud_init = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cloud-init.yaml.j2"
    ).read_text(encoding="utf-8")

    assert "path: /etc/kubernetes/resolv.conf" in cloud_init
    assert 'resolvConf: "/etc/kubernetes/resolv.conf"' in cloud_init
    assert 'resolvConf: "/run/systemd/resolve/resolv.conf"' not in cloud_init
    assert cloud_init.count("nameserver 185.12.64.") == 2


def test_autoscaler_kubelet_uses_bounded_image_gc():
    defaults = yaml.safe_load(
        (
            ROOT
            / "roles"
            / "k8s-cluster-autoscaler"
            / "defaults"
            / "main.yml"
        ).read_text(encoding="utf-8")
    )
    cloud_init = (
        ROOT
        / "roles"
        / "k8s-cluster-autoscaler"
        / "templates"
        / "cloud-init.yaml.j2"
    ).read_text(encoding="utf-8")

    profile = yaml.safe_load(
        (
            ROOT / "platform-orchestrator" / "profiles" / "medium-optimized.yaml"
        ).read_text(encoding="utf-8")
    )["kubernetes"]["kubelet"]
    assert defaults["ca_kubelet_image_gc_high_threshold"] == profile["image_gc_high_threshold"] == 65
    assert defaults["ca_kubelet_image_gc_low_threshold"] == profile["image_gc_low_threshold"] == 55
    assert defaults["ca_kubelet_image_maximum_gc_age"] == "24h"
    assert (
        "imageGCHighThresholdPercent: "
        "{{ ca_kubelet_image_gc_high_threshold }}"
    ) in cloud_init
    assert (
        "imageGCLowThresholdPercent: "
        "{{ ca_kubelet_image_gc_low_threshold }}"
    ) in cloud_init
    assert "imageMaximumGCAge: {{ ca_kubelet_image_maximum_gc_age }}" in cloud_init
