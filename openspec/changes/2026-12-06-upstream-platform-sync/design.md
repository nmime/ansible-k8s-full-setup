# Design: Sanitized Upstream Backport Architecture

## Key Design Choices

1. **Dynamic Cluster CA Derivation:** Instead of embedding a static X.509 CA certificate in `roles/k8s-cluster-autoscaler/templates/cloud-init.yaml.j2`, `playbooks/deploy_cluster_autoscaler.yml` reads `certificate-authority-data` from `KUBECONFIG` via `kubectl config view --raw --minify`, decodes `ca_ca_cert_pem` with `no_log: true`, validates the PEM header, and indents it into cloud-init at runtime.
2. **Optional Containerd Registry Mirror:** Custom private registry mirror configuration in `roles/k8s-cluster-autoscaler/templates/cloud-init.yaml.j2` is guarded behind `ca_custom_registry_host` (default `""`), avoiding hardcoded registry hostnames in the public baseline.
3. **Generic Private-Access Backup Units:** Service/timer unit templates use `platform-private-access-backup@.service` and `platform-private-access-backup@.timer`, paired with explicit operator assertions for `private_access_backup_source_script` and `private_access_backup_heartbeat_prefix`.
4. **Atomic Bastion HAProxy Convergence:** `roles/k8s-cluster-management/tasks/main.yml` renders a candidate file, runs `haproxy -c -q`, adds `send-proxy-v2` to `backend headscale-https`, and reloads only on content drift.
5. **Dragonfly Hardening Parity:** `roles/dragonfly/` adopts operator informer memory headroom, optional operator upgrade policy preservation (`roles/dragonfly/templates/operator-network-policy.yaml.j2`), persisted password verification, and snapshot retention CronJobs while keeping public `platform-platform-critical` and generic agent selectors.

## Blast Radius And Rollback

- Changes only affect Ansible task/template definitions and test contracts in git; no live infrastructure is modified.
- Reverting the PR restores the prior baseline cleanly.
