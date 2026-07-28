# Tenant C Russian-reachable edge

This playbook replaces the legacy SafeLine installation only after a
side-by-side canary and a complete hostname gate. The canonical services remain
on `contoso.example`; compatibility entrypoints retain their public
`tenant-games.example` authorities.

The S3 contract is intentionally non-redirecting:

- public compatibility endpoint: `https://s3.tenant-games.example`
- canonical upstream and TLS SNI: `s3.contoso.example`
- incoming `Host: s3.tenant-games.example` is preserved for AWS SigV4
- request/response buffering is disabled for multipart and streaming traffic
- the direct cluster route remains available for DNS-only rollback

## Inventory

Store credentials in Ansible Vault, not in Git:

```yaml
tenant_c_edge:
  hosts:
    ru-edge-1:
      ansible_host: 192.0.2.14
      ansible_user: root
```

Define each hostname and its certificate paths on the edge host:

```yaml
tenant_c_edge_hosts:
  - hostname: s3.tenant-games.example
    upstream_host: s3.contoso.example
    upstream_sni: s3.contoso.example
    certificate_path: /data/safeline/resources/nginx/certs/cert_4.crt
    certificate_key_path: /data/safeline/resources/nginx/certs/cert_4.key
```

Before a production cutover, the inventory must cover every hostname in
`tenant_c_edge_required_hosts`. This prevents stopping SafeLine while an
existing game/API entrypoint still depends on it.

## Gates

Audit makes no changes:

```bash
ansible-playbook -i inventory.yml playbooks/tenant-c-edge.yml \
  -e tenant_c_edge_mode=audit
```

Canary binds only loopback ports `18080/18443`, leaves SafeLine running, and
performs TLS health checks:

```bash
ansible-playbook -i inventory.yml playbooks/tenant-c-edge.yml \
  -e tenant_c_edge_mode=canary
```

Run authenticated list, multipart upload/download, Range, and delete tests
against the canary before cutover. Then configure every required hostname and
invoke the explicit gate:

```bash
ansible-playbook -i inventory.yml playbooks/tenant-c-edge.yml \
  -e tenant_c_edge_mode=cutover \
  -e tenant_c_edge_confirm_cutover=true
```

The cutover archives SafeLine configuration and certificates, starts the
pinned and hardened Nginx proxy, verifies every hostname, and restores SafeLine
automatically if any verification fails. Change GCore DNS only after this
playbook succeeds. Explicit rollback is:

```bash
ansible-playbook -i inventory.yml playbooks/tenant-c-edge.yml \
  -e tenant_c_edge_mode=rollback
```
