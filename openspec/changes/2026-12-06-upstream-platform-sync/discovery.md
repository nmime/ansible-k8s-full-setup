# Discovery: Upstream Template Boundary Vs Downstream Site Overlays

## Boundary Rules

1. The public upstream template must stay clean of any private domain, public IP, Hetzner network/firewall/SSH-key identifier, Age public key, live cluster CA PEM, or downstream application workload selector.
2. `tests/test_public_repository_boundary.py` is the canonical automated guard and must pass untouched.
3. Downstream site customizations that appeared during production hardening are converted into explicit empty or `example.com` defaults validated at runtime:
   - `headscale_api_allowed_cidrs` defaults strictly to loopback (`127.0.0.1/32`, `::1/128`).
   - `pgbouncer_native_metrics_enabled` defaults to `false`.
   - `private_access_backup_source_script` and `private_access_backup_heartbeat_prefix` default to `""` and are asserted before execution in `roles/private-access-backup/tasks/main.yml`.
   - `ca_hcloud_network`, `ca_hcloud_firewall`, `ca_hcloud_ssh_key`, and `ca_custom_registry_host` default to `""`, while `ca_ca_cert_pem` is extracted dynamically from the active kubeconfig in `playbooks/deploy_cluster_autoscaler.yml`.
   - `roles/dragonfly/tasks/main.yml` retains the generic `dragonfly_agents_app_names` selector and `platform-platform-critical` priority class.

## Deferred Conflicts Recorded

- `gitlab_chart_version` remains pinned at `"10.1.2"` because `roles/gitlab-selfhosted/`, `scripts/upgrade-platform.sh`, and four public GitLab upgrade test suites assert `"10.1.2"` verbatim until a coordinated self-hosted GitLab upgrade change is proposed.
