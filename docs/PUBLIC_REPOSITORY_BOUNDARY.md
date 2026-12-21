# Public repository boundary

This repository contains reusable platform contracts only: Ansible roles,
playbooks, generic defaults, example configuration, static validation, and
provider-neutral operational guidance.

Deployment repositories must remain private and own all live-cluster state,
including:

- real domains, public addresses, node names, topology, and service inventory;
- Argo CD applications and environment overlays;
- access maps, repository inventories, incident reports, and current health;
- credentials, encrypted recovery material, secret references tied to a live
  deployment, and provider resource identifiers.

Public examples use reserved domains and address ranges. The boundary test in
`tests/test_public_repository_boundary.py` rejects known deployment identifiers,
real service domains, live public addresses, and private-key material. The
identifiers themselves are never stored here, not even as hashes, because short
names and IPv4 addresses can be recovered from an unkeyed digest. The private
GitLab project supplies them to its pipeline as the masked, hidden CI/CD
variable `PUBLIC_BOUNDARY_DENYLIST_B64` (base64 of newline-separated values).
The GitLab pipeline fails if the variable is missing; public runs skip only the
identifier check.

Changes flow from this base into a private cluster-truth repository. Live
overrides never flow back unless they are first reduced to a generic contract.
