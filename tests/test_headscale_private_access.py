# @requirements REQ-ACCESS-001 REQ-ACCESS-002
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import subprocess

import jinja2
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text()


def test_headscale_defaults_are_short_lived_and_least_privilege():
    defaults = yaml.safe_load(read("defaults/main.yml"))

    assert defaults["headscale_version"] == "0.29.8"
    assert defaults["headscale_image_digests"]["0.29.8"].startswith("sha256:")
    assert defaults["tailscale_version"] == "1.106.4"
    assert defaults["caddy_image_tag"] == (
        "2.11.9-alpine@sha256:"
        "003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0"
    )
    assert defaults["headscale_subnet_router_tag"] == "tag:subnet-router"
    assert defaults["headscale_preauth_key_expiration"] == "1h"
    assert defaults["headscale_developer_https_enabled"] is False
    assert defaults["headscale_exit_node_enabled"] is False
    assert defaults["headscale_api_allowed_cidrs"] == ["127.0.0.1/32", "::1/128"]
    assert defaults["headscale_caddy_proxy_protocol_sources"] == [
        "172.16.0.0/12",
        "192.168.0.0/16",
    ]
    assert defaults["headscale_admin_private_tcp_ports"] == [
        22,
        80,
        443,
        6443,
    ]
    assert defaults["headscale_admin_private_icmp_enabled"] is True


def test_headscale_loads_deny_by_default_policy_and_private_dns_records():
    config = read(
        "roles/network-security/templates/headscale-config.yaml.j2"
    )
    policy = read(
        "roles/network-security/templates/headscale-policy.hujson.j2"
    )
    records = read(
        "roles/network-security/templates/headscale-extra-records.json.j2"
    )

    assert "mode: file" in config
    assert "path: /etc/headscale/policy.hujson" in config
    assert "override_local_dns: false" in config
    assert "global: []" in config
    assert "extra_records_path: /var/lib/headscale/extra-records.json" in config
    assert "write_ahead_log: true" in config
    assert "logtail:\n  enabled: false" in config
    assert "taildrop:\n  enabled: false" in config

    assert '"acls": [' in policy
    assert '"tagOwners"' in policy
    assert '"autoApprovers"' in policy
    assert "{{ private_network_cidr }}" in policy
    assert "headscale_admin_private_tcp_ports | map('string')" in policy
    assert '"proto": "icmp"' in policy
    assert "network.internal_dns.zones" in records


def test_headscale_runtime_does_not_persist_or_ignore_auth_key_failures():
    tasks = read("roles/network-security/tasks/main.yml")
    compose = read(
        "roles/network-security/templates/headscale-docker-compose.yml.j2"
    )

    assert '"127.0.0.1:9090:9090"' in compose
    assert '"9090:9090"' not in compose.replace(
        '"127.0.0.1:9090:9090"', ""
    )
    assert "no-new-privileges:true" in compose
    assert "read_only: true" in compose
    assert "cap_drop:\n      - ALL" in compose
    assert 'test: ["CMD", "headscale", "health"]' in compose
    assert "headscale\", \"healthcheck" not in compose

    validation = tasks.split(
        "- name: Validate Headscale configuration and Compose before replacing managed files",
        1,
    )[1].split("- name: Start Headscale container", 1)[0]
    assert "mktemp -d /tmp/headscale-configtest" in validation
    assert '"$validation_state/data:/var/lib/headscale"' in validation
    assert "-v /var/lib/headscale:/var/lib/headscale" not in validation

    registration = tasks.split(
        "- name: Connect and converge the bastion subnet router", 1
    )[1].split("- name: Require the bastion subnet router", 1)[0]
    assert "no_log: true" in registration
    assert "--reusable" not in tasks
    assert "720h" not in tasks
    assert "|| true" not in registration
    assert "--expiration '{{ headscale_preauth_key_expiration }}'" in registration
    assert "mktemp /run/headscale-bastion-key" in registration
    assert "trap 'rm -f \"$key_file\"' EXIT" in registration
    assert "--tags '{{ headscale_subnet_router_tag }}'" in registration
    assert "--advertise-routes '{{ private_network_cidr }}'" in registration
    assert "--snat-subnet-routes=true" in registration

    assert "headscale policy check" in tasks
    assert "docker kill --signal HUP headscale" in tasks
    assert "required_tailscale={{ tailscale_version | quote }}" in tasks
    assert "nodes list -o json" in tasks
    assert ".subnet_routes" in tasks


def test_headscale_compose_uses_digest_and_platform_recreation_labels():
    compose = read(
        "roles/network-security/templates/headscale-docker-compose.yml.j2"
    )
    assert "image: {{ headscale_image_ref }}" in compose
    assert "io.platform.headscale-config-sha256:" in compose
    assert "io.platform.caddyfile-sha256:" in compose


def test_caddy_enforces_proxy_v2_and_api_cidr_allowlist():
    caddyfile = read(
        "roles/network-security/templates/headscale-Caddyfile.j2"
    )
    rendered = jinja2.Template(caddyfile).render(
        vpn_domain="vpn.example.com",
        headscale_caddy_proxy_protocol_sources=[
            "172.16.0.0/12",
            "192.168.0.0/16",
        ],
        headscale_api_allowed_cidrs=["127.0.0.1/32", "::1/128"],
    )
    assert "proxy_protocol {" in rendered
    assert "allow 172.16.0.0/12 192.168.0.0/16" in rendered
    assert "not remote_ip 127.0.0.1/32 ::1/128" in rendered
    assert "respond @headscale_api_denied 403" in rendered


def test_minimal_edge_haproxy_converges_atomically_with_proxy_v2():
    tasks = read("roles/k8s-cluster-management/tasks/main.yml")
    assert "server caddy 127.0.0.1:8443 check send-proxy-v2" in tasks
    assert "haproxy -c -q -f \"$config\"" in tasks
    assert "changed_when: \"'changed' in minimal_edge_convergence.stdout\"" in tasks


def test_headscale_policy_template_and_jq_guard_are_valid():
    policy_tmpl = read(
        "roles/network-security/templates/headscale-policy.hujson.j2"
    )
    env = jinja2.Environment()
    env.filters["bool"] = bool
    env.filters["to_json"] = json.dumps
    rendered = env.from_string(policy_tmpl).render(
        headscale_subnet_router_tag="tag:subnet-router",
        headscale_admin_user="admin",
        headscale_developer_user="dev",
        headscale_admin_private_tcp_ports=[22, 80, 443, 6443],
        headscale_admin_private_icmp_enabled=True,
        headscale_developer_https_enabled=False,
        headscale_exit_node_enabled=False,
        headscale_exit_node_users=["admin", "dev"],
        headscale_admin_router_web_enabled=False,
        private_network_cidr="10.0.0.0/16",
        services_subnet="10.233.0.0/18",
        lb_enabled=False,
        k8s_create_external_tls=True,
    )
    parsed = json.loads(rendered)
    assert parsed["tagOwners"] == {"tag:subnet-router": []}
    assert parsed["autoApprovers"] == {
        "routes": {"10.0.0.0/16": ["tag:subnet-router"]}
    }
    guard = (ROOT / "roles/network-security/files/headscale-policy-guard.jq").read_text()
    assert 'error("Exit-node mode is disabled' in guard
    check_script = ROOT / "roles/network-security/files/headscale-policy-check.sh"
    assert stat.S_IMODE(check_script.stat().st_mode) & 0o111


def test_unused_sctp_guard_writes_generic_modprobe_file(tmp_path):
    module_path = ROOT / "roles/network-security/files/disable_unused_sctp.py"
    spec = importlib.util.spec_from_file_location("disable_unused_sctp", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    boot = tmp_path / "boot"
    boot.mkdir()
    (boot / "config-6.8.0-test").write_text("CONFIG_IP_SCTP=m\n")
    result = module.install_guard(root=tmp_path, kernel="6.8.0-test")
    assert result == {"changed": True, "kernelSupportAbsent": False}
    target = tmp_path / "etc/modprobe.d/platform-unused-sctp.conf"
    assert target.is_file()
    assert "install sctp /bin/false" in target.read_text()
    assert module.install_guard(root=tmp_path, kernel="6.8.0-test")["changed"] is False
