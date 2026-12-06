# Private Access Specification

## Purpose

Specify the hardened bastion Headscale/Caddy VPN gateway, atomic HAProxy PROXY v2 edge routing, unused SCTP kernel guard, and encrypted off-host private-access backup contract.

## Requirements

### Requirement: [REQ-ACCESS-001] Digest-Pinned Headscale And Guarded Router Policy

`roles/network-security` SHALL deploy Headscale by verified multi-arch image digest alongside pinned Caddy and Tailscale versions and validate router policy invariants before container replacement.

**Evidence profile:** `static-contract`

**Invariants:**
- `defaults/main.yml` defines `headscale_image_digests[headscale_version]` as a 64-hex `sha256:` digest, and `roles/network-security/tasks/main.yml` asserts its presence before rendering Compose.
- `roles/network-security/templates/headscale-docker-compose.yml.j2` uses `io.platform.*` content-hash recreation labels.
- `roles/network-security/files/headscale-policy-guard.jq` requires empty `tagOwners` for the router tag and strict `autoApprovers` scoping before `roles/network-security/files/headscale-policy-check.sh` runs `headscale policy check`.
- When enabled via `network_disable_unused_sctp`, `roles/network-security/files/disable_unused_sctp.py` manages `/etc/modprobe.d/platform-unused-sctp.conf` safely.

**Failure behavior:**
- Missing Headscale image digests, invalid exit-node usernames, or policy guard violations MUST abort convergence before modifying running containers.

#### Scenario: TagOwners violation blocks policy rollout
- **WHEN** a candidate `policy.hujson` assigns non-empty `tagOwners` to `tag:subnet-router`
- **THEN** `roles/network-security/files/headscale-policy-guard.jq` exits non-zero before `headscale policy check`

### Requirement: [REQ-ACCESS-002] PROXY Protocol v2 Edge And API Allowlist

Public bastion HTTPS traffic to Caddy SHALL preserve the real client source IP with HAProxy PROXY v2 so Caddy restricts `/api` and `/api/*` exclusively to `headscale_api_allowed_cidrs`.

**Evidence profile:** `static-contract`

**Invariants:**
- `roles/k8s-cluster-management/tasks/main.yml` validates the staged HAProxy configuration with `haproxy -c -q` using `send-proxy-v2` on `backend headscale-https` and reloads only when changed.
- `roles/network-security/templates/headscale-Caddyfile.j2` enables `proxy_protocol` allowlisting `headscale_caddy_proxy_protocol_sources` and returns `403` for `/api` and `/api/*` requests outside `headscale_api_allowed_cidrs`.

**Failure behavior:**
- Invalid HAProxy syntax aborts before replacing `/etc/haproxy/haproxy.cfg`, and unallowlisted API clients receive HTTP 403 from Caddy.

#### Scenario: Unauthorized client calls Headscale REST API
- **WHEN** a client outside `headscale_api_allowed_cidrs` connects via HAProxy `send-proxy-v2` to `/api/*`
- **THEN** Caddy evaluates the client IP from PROXY v2 and responds with HTTP 403

### Requirement: [REQ-ACCESS-003] Encrypted Off-Host Private-Access Backup

`roles/private-access-backup` and `playbooks/headscale_backup.yml` SHALL upload only age-encrypted archives to an external HTTPS S3 target while enforcing bounded local spools, owner-only secrets, and non-secret heartbeat reporting.

**Evidence profile:** `static-contract`

**Invariants:**
- `roles/private-access-backup/files/private_access_backup.py` rejects plaintext archives without an `age-encryption.org/v1` header, `.svc.cluster.local` endpoints, `forbidden_hosts`, and non-HTTPS URLs.
- Systemd units use generic `platform-private-access-backup@.service` and `platform-private-access-backup@.timer` naming.
- `roles/private-access-backup/tasks/main.yml` requires non-empty `private_access_backup_source_script` and HTTPS `private_access_backup_heartbeat_prefix` and sets `no_log: true` on all secret-bearing tasks.

**Failure behavior:**
- Missing credentials, non-0600 secret files, plaintext output, or mismatched heartbeat destinations MUST fail without uploading or logging secret values.

#### Scenario: Plaintext backup script output is rejected before upload
- **WHEN** `backup_script` emits bytes lacking the `age-encryption.org/v1` header
- **THEN** `roles/private-access-backup/files/private_access_backup.py` raises `ValueError` and skips S3 upload
