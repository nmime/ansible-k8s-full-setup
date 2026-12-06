# AI Agent Instructions

**This file is the canonical instruction source.** Every tool-specific
instruction file in this repository is a redirect adapter to it and must not
restate, summarize, or extend policy.

This repository (`nmime/ansible-k8s-full-setup`, mirrored on GitLab as
`platform/ansible-k8s-full-setup`) is the public upstream platform template for
deploying and operating the Kubernetes platform stack via Ansible, Kubespray,
Helm, and GitOps.

## Instruction Adapters

| Adapter | Tool |
| --- | --- |
| [CLAUDE.md](CLAUDE.md) | Claude Code |
| [CODEX.md](CODEX.md) | OpenAI Codex |

Rules for adapters:

- An adapter only points at `AGENTS.md` and carries no duplicated facts or
  policy rules.
- Adding support for another assistant means adding one redirect adapter, not
  forking policy.

## Public Repository Boundary

- Never commit site-private domains, hostnames, IPv4/IPv6 addresses, cloud
  server/network/firewall/volume IDs, Age recipients, credentials, or live TLS
  certificates.
- Keep `tests/test_public_repository_boundary.py` passing without relaxing its
  guards.

## OpenSpec Workflow

- Repository-wide OpenSpec configuration lives in
  [openspec/config.yaml](openspec/config.yaml) using the
  [`infra-verifiable`](openspec/schemas/infra-verifiable/schema.yaml) schema.
- Living specs live in `openspec/specs/<capability>/spec.md`, and active
  proposals/designs/tasks live in `openspec/changes/<change-id>/`.
- Every requirement heading must use `[REQ-<CAPABILITY>-<NNN>]` with normative
  `SHALL`/`MUST` statements and `#### Scenario:` checks (`**WHEN**` / `**THEN**`).
- Separate repository tasks from cross-repository or live operator steps in
  `tasks.md`.

## Commits And Validation

- Set commit author and committer explicitly to
  `nmime <66474195+nmime@users.noreply.github.com>` when acting for the
  maintainer, and omit `Co-authored-by`, `Signed-off-by`, bot, or assistant
  trailers.
- Run the mandatory validation suite before opening a PR or MR:

```bash
bash scripts/validate-local.sh
```

- Also run targeted syntax checks on standalone playbooks when modified
  (such as `playbooks/headscale_backup.yml` and
  `playbooks/deploy_cluster_autoscaler.yml`) and `git diff --check`.
