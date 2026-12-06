# network-security

Hardens bastion and worker nodes: UFW firewall rules, fail2ban, NAT, auditd,
node-exporter, and the Headscale/Caddy VPN with the bastion subnet router.

## Where applied

Executed by `playbooks/deploy_platform.yml` (tag `network`) after
infrastructure provisioning and before or alongside cluster bootstrap.

## Headscale VPN

Pins live in `defaults/main.yml`: Headscale `0.29.8`, Caddy `2.11.9-alpine`,
bastion Tailscale `1.106.4`.

- **Image:** the role refuses a Headscale version without an entry in
  `headscale_image_digests` and runs the image by digest.
- **Staged change:** config, Compose file, Caddyfile and policy are rendered
  on the controller and validated before any managed file is replaced. The
  Compose labels `io.platform.headscale-config-sha256` and
  `io.platform.caddyfile-sha256` recreate a container when its file changes.
- **Router trust:** `tagOwners` for `tag:subnet-router` is `[]`. Only the
  server-issued tagged one-use key the role creates on the bastion carries the
  tag. `autoApprovers` trust only that tag for `10.0.0.0/16`, and for the exit
  node when `headscale_exit_node_enabled`.
- **Policy checks:** `files/headscale-policy-guard.jq` enforces the router
  rules and attaches the tests from `templates/headscale-policy-tests.json.j2`.
  `files/headscale-policy-check.sh` runs them with `headscale policy check`
  before the files are replaced and again after the routes converge. Tests for
  an identity with no enrolled device are skipped.
- **REST API:** Caddy returns 403 for `/api` and `/api/*` outside
  `headscale_api_allowed_cidrs`. HAProxy adds a PROXY v2 header
  (`send-proxy-v2`) and Caddy accepts it only from
  `headscale_caddy_proxy_protocol_sources`. HAProxy is validated with
  `haproxy -c` and reloads only when the candidate differs from the live file.
- **Router and DNS:** the Tailscale apt source uses the bastion's own
  `VERSION_CODENAME`; the key is passed as `--auth-key=file:…` and removed on
  every exit path. The run fails unless every IPv4 record in
  `network.vpn.internal_dns.zones` equals the router's `tailscale ip -4`.

Upgrade Headscale before any client moves to Tailscale 1.106 or later. After
an upgrade, verify the Headscale REST API and tailnet peer connectivity.
`playbooks/headscale_backup.yml` schedules the controller backup with the
`private-access-backup` role.
