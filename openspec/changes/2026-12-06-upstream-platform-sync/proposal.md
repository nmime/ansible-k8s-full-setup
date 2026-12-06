# Proposal: Sanitized Upstream Platform Sync And OpenSpec Integration

## Why

Production cluster hardening in the downstream deployment introduced critical security, reliability, and operational improvements that belong in the public upstream template (`nmime/ansible-k8s-full-setup`): digest-pinned Headscale `0.29.8` with Tailscale `1.106.4` and Caddy `2.11.9-alpine`, jq-guarded Headscale router policies, PROXY v2 edge routing with Caddy API CIDR filtering, bounded Dragonfly snapshot retention and verified password rollouts, generic private-access encrypted off-host backups, Hetzner cluster autoscaler parameterization, and repository-wide `infra-verifiable` OpenSpec governance.

## What Changes

- Integrate repository-wide OpenSpec governance (`openspec/config.yaml`, `openspec/schemas/infra-verifiable/schema.yaml`, living specs, active change records, `AGENTS.md`, `CLAUDE.md`, `CODEX.md`, and `tests/test_openspec_integrity.py`).
- Sync and sanitize `defaults/main.yml`, `requirements.txt`, `requirements.yml`, `roles/network-security/`, `roles/k8s-cluster-management/tasks/main.yml`, `roles/dragonfly/`, `roles/private-access-backup/`, `roles/k8s-cluster-autoscaler/`, `playbooks/headscale_backup.yml`, and `playbooks/deploy_cluster_autoscaler.yml`.
- Update `scripts/verify-version-matrix.py`, `tests/test_version_matrix.py`, `tests/test_headscale_private_access.py`, and add `tests/test_private_access_backup.py` and `tests/test_cluster_autoscaler_deploy.py`.
- Keep `gitlab_chart_version` at `"10.1.2"` in `defaults/main.yml` and defer GitLab, OneUptime, and Pangolin role additions to dedicated follow-up changes so all existing public GitLab upgrade tests remain untouched and green.

## Goals And Non-Goals

- **Goals:** Bring security-critical bastion networking, backup, autoscaling, and Dragonfly hardening upstream with full OpenSpec traceability and zero site-specific leakage.
- **Non-Goals:** Backporting site-coupled OneUptime/Pangolin host playbooks or breaking existing public GitLab `10.1.2` upgrade contracts in this PR.

## Capabilities

- `platform-governance`: `REQ-PLATFORM-001`..`003` (public boundary parameterization, `infra-verifiable` schema compliance, canonical `AGENTS.md` + thin adapters)
- `private-access`: `REQ-ACCESS-001`..`003` (digest-pinned Headscale/Caddy + policy guard, HAProxy PROXY v2 + API allowlist, encrypted off-host backup)

## Impact

- Public GitHub repository `nmime/ansible-k8s-full-setup` and GitLab mirror `platform/ansible-k8s-full-setup`.
- Mandatory CI validation via `scripts/validate-local.sh` plus syntax checks for `playbooks/headscale_backup.yml` and `playbooks/deploy_cluster_autoscaler.yml`.

## Risk, Rollout, And Rollback

- **Risk:** Accidentally leaking private domains, IPs, cloud resource IDs, or embedded certificates into the public template. Mitigated via `tests/test_public_repository_boundary.py` and explicit parameterization assertions.
- **Rollback:** Revert the merge commit on `main`; all changes are strictly declarative Ansible roles, playbooks, tests, and documentation.
