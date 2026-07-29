from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/tenant-c-edge-proxy"


def load_yaml(path):
    return yaml.safe_load(path.read_text())


def test_cutover_is_fail_closed_and_reversible():
    defaults = load_yaml(ROLE / "defaults/main.yml")
    tasks = (ROLE / "tasks/main.yml").read_text()

    assert defaults["tenant_c_edge_mode"] == "audit"
    assert defaults["tenant_c_edge_confirm_cutover"] is False
    assert defaults["tenant_c_edge_required_hosts"] == [
        "uno.tenant-games.example",
        "api.uno.tenant-games.example",
        "backend.uno.tenant-games.example",
        "bot.uno.tenant-games.example",
        "admin.uno.tenant-games.example",
        "uno.pp.tenant-games.example",
        "api.uno.pp.tenant-games.example",
        "backend.uno.pp.tenant-games.example",
        "bot.uno.pp.tenant-games.example",
        "admin.uno.pp.tenant-games.example",
        "tenantb.tenant-games.example",
        "api.tenantb.tenant-games.example",
        "backend.tenantb.tenant-games.example",
        "bot.tenantb.tenant-games.example",
        "admin.tenantb.tenant-games.example",
        "tenantb.pp.tenant-games.example",
        "api.tenantb.pp.tenant-games.example",
        "backend.tenantb.pp.tenant-games.example",
        "bot.tenantb.pp.tenant-games.example",
        "admin.tenantb.pp.tenant-games.example",
        "s3.tenant-games.example",
    ]
    assert "tenant_c_edge_confirm_cutover | bool" in tasks
    assert "difference(tenant_c_edge_hosts | map(attribute='hostname') | list)" in tasks
    assert "Back up SafeLine configuration and certificates" in tasks
    assert "Encrypt the SafeLine archive with age" in tasks
    assert "Download encrypted SafeLine backup for round-trip verification" in tasks
    assert "Require exact DR backup round-trip" in tasks
    assert "Restore SafeLine immediately" in tasks
    assert 'tenant_c_edge_mode == "rollback"' in tasks


def test_s3_proxy_preserves_sigv4_and_uses_canonical_tls_sni():
    template = (ROLE / "templates/nginx.conf.j2").read_text()

    assert "proxy_set_header Host $host;" in template
    assert "proxy_ssl_server_name on;" in template
    assert "proxy_ssl_name" in template
    assert "proxy_request_buffering off;" in template
    assert "proxy_buffering off;" in template
    assert "client_max_body_size 0;" in template
    assert "resolver {{ tenant_c_edge_resolvers | join(' ') }}" in template
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in template
    assert "$proxy_add_x_forwarded_for" not in template
    assert "ssl_reject_handshake on;" in template
    assert "location ^~ /.well-known/acme-challenge/" in template


def test_canary_is_loopback_only_and_runtime_is_hardened():
    template = (ROLE / "templates/compose.yaml.j2").read_text()

    assert "127.0.0.1:{{ tenant_c_edge_canary_https_port }}:8443" in template
    assert "read_only: true" in template
    assert "no-new-privileges:true" in template
    assert "cap_drop:" in template
    assert "cpus:" in template
    assert "mem_limit:" in template
    assert "pids_limit:" in template
    assert "max-size: 20m" in template


def test_canary_and_cutover_verify_real_upstream_responses():
    tasks = (ROLE / "tasks/main.yml").read_text()

    assert "Verify every canary upstream response" in tasks
    assert "Verify every production upstream response" in tasks
    assert "item.health_path | default('/')" in tasks
    assert "item.health_statuses" in tasks
