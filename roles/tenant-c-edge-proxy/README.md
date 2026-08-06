# tenant-c-edge-proxy

Manages the Tenant-C edge proxy: Nginx/OCSP configuration, certificate
staging, and cutover control for the tenant-c edge nodes.

## Key variables

- `tenant_c_edge_mode` — `audit` or `enforce`
- `tenant_c_edge_confirm_cutover` — must be `true` to apply traffic changes
- `tenant_c_edge_install_root` — on-node install directory
- `tenant_c_edge_backup_root` — on-node backup directory

## Where applied

Invoked by `playbooks/tenant-c-edge.yml` and related tenant-c edge playbooks.
