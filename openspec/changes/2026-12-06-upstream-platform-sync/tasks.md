# Tasks: Upstream Platform Sync And OpenSpec Integration

## Repository changes

- [x] 1.1 Add `jinja2>=3.1.0` to `requirements.txt` and `ansible.posix` (`2.2.2`) to `requirements.yml`.
- [x] 1.2 Sync sanitized `defaults/main.yml` pins (`headscale_version` `0.29.8` + digest, `tailscale_version` `1.106.4`, `caddy_image_tag` `2.11.9-alpine@sha256:...`, `nginx_proxy_image_*`, `private_access_backup_*`, PostgreSQL/local-storage generics).
- [x] 1.3 Backport and sanitize `roles/network-security/`, `roles/k8s-cluster-management/tasks/main.yml` HAProxy PROXY v2 convergence, `roles/dragonfly/`, `roles/private-access-backup/`, `roles/k8s-cluster-autoscaler/`, `playbooks/headscale_backup.yml`, and `playbooks/deploy_cluster_autoscaler.yml`.
- [x] 1.4 Update `scripts/verify-version-matrix.py`, `tests/test_version_matrix.py`, `tests/test_headscale_private_access.py`, and add `tests/test_private_access_backup.py` and `tests/test_cluster_autoscaler_deploy.py`.
- [x] 1.5 Add `infra-verifiable` OpenSpec baseline (`openspec/`, `AGENTS.md`, `CLAUDE.md`, `CODEX.md`, `tests/test_openspec_integrity.py`) and verify cleanly via `scripts/validate-local.sh` and standalone playbook syntax checks.

## Cross-repository and live operator follow-ups

- [ ] 2.1 In a dedicated follow-up OpenSpec change, evaluate upgrading `roles/gitlab-selfhosted/` and `gitlab_chart_version` (`10.1.2` -> `10.5.1`) together with the four public GitLab upgrade test suites.
- [ ] 2.2 In separate scoped changes, assess sanitizing and up-streaming the optional `oneuptime` and `pangolin-host` observability/private-access roles.
- [ ] 2.3 Open and merge the GitHub PR (`nmime/ansible-k8s-full-setup`) and mirrored GitLab MR (`platform/ansible-k8s-full-setup`).
