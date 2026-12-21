# Platform Governance Specification

## Purpose

Define the public repository boundary, OpenSpec governance structure, and canonical agent instruction layout for `nmime/ansible-k8s-full-setup`.

## Requirements

### Requirement: [REQ-PLATFORM-001] Public Repository Boundary And Parameterization

The public platform template SHALL parameterize all site-specific infrastructure identifiers, certificates, credentials, and host addresses while passing the repository boundary checks untouched.

**Evidence profile:** `static-contract`

**Invariants:**
- `tests/test_public_repository_boundary.py` keeps its guards, never stores deployment identifiers or their hashes, reads them from the private GitLab CI/CD variable `PUBLIC_BOUNDARY_DENYLIST_B64` (required when `GITLAB_CI` is set), and passes across all tracked files.
- `roles/k8s-cluster-autoscaler/defaults/main.yml` keeps `ca_deployment_replicas: 0` and empty provider defaults (`ca_hcloud_network`, `ca_hcloud_firewall`, `ca_hcloud_ssh_key`, `ca_custom_registry_host`).
- `roles/k8s-cluster-autoscaler/templates/cloud-init.yaml.j2` consumes runtime-derived `ca_ca_cert_pem` rather than an embedded cluster CA certificate.

**Failure behavior:**
- If a site-private identifier, secret, IP address, or embedded cluster certificate appears in the repository, boundary validation or unit tests MUST fail before merge.

#### Scenario: Autoscaler deployment resolves CA certificate at runtime
- **WHEN** `playbooks/deploy_cluster_autoscaler.yml` renders cloud-init for worker bootstrap
- **THEN** `ca_ca_cert_pem` is extracted from the active kubeconfig context in a `no_log: true` task and validated to contain `BEGIN CERTIFICATE`

#### Scenario: Repository boundary guards reject site leaks
- **WHEN** pytest executes `tests/test_public_repository_boundary.py`
- **THEN** zero private hostnames, IP addresses, server IDs, or credentials match across `git ls-files`

### Requirement: [REQ-PLATFORM-002] Verifiable OpenSpec Governance Baseline

Repository infrastructure specifications and active change records MUST follow the `infra-verifiable` schema with unique `REQ-<CAPABILITY>-<NNN>` identifiers and executable test traceability.

**Evidence profile:** `static-contract`

**Invariants:**
- `openspec/config.yaml` references the `infra-verifiable` schema under `openspec/schemas/infra-verifiable/schema.yaml`.
- Every requirement heading under `openspec/specs/*/spec.md` declares a globally unique `REQ-<CAPABILITY>-<NNN>` identifier with normative `SHALL`/`MUST` rules and four-hashtag scenarios.
- Every path and Markdown link inside OpenSpec documents resolves within the repository.

**Failure behavior:**
- Malformed requirement headings, duplicate IDs, missing change artifacts, or broken file references MUST fail `tests/test_openspec_integrity.py`.

#### Scenario: Schema and spec integrity validation runs in pytest
- **WHEN** `tests/test_openspec_integrity.py` runs under `pytest`
- **THEN** all schema artifacts, living specs, change documents, and repository paths validate cleanly

### Requirement: [REQ-PLATFORM-003] Canonical AGENTS Instructions With Thin Adapters

Repository AI contributor instructions MUST live in `AGENTS.md`, while assistant-specific entry points (`CLAUDE.md`, `CODEX.md`) MUST remain thin redirect adapters.

**Evidence profile:** `static-contract`

**Invariants:**
- `AGENTS.md` defines canonical contributor rules and references `openspec/config.yaml`.
- `CLAUDE.md` and `CODEX.md` each contain at most 15 lines and point solely to `AGENTS.md`.

**Failure behavior:**
- Policy divergence in tool-specific adapter files MUST fail automated adapter checks.

#### Scenario: Redirect adapters point solely to AGENTS.md
- **WHEN** `tests/test_openspec_integrity.py` inspects `CLAUDE.md` and `CODEX.md`
- **THEN** both files stay concise and redirect exclusively to `AGENTS.md`
