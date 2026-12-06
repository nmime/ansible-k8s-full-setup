# Verification Plan And Traceability Matrix

| Requirement | Risk Class | Evidence Profile | Verification Owners |
| --- | --- | --- | --- |
| `REQ-PLATFORM-001` | High (security boundary) | `static-contract` | `tests/test_public_repository_boundary.py`, `tests/test_cluster_autoscaler_deploy.py` (`# @requirements REQ-PLATFORM-001`) |
| `REQ-PLATFORM-002` | Medium (governance) | `static-contract` | `tests/test_openspec_integrity.py` (`# @requirements REQ-PLATFORM-002`) |
| `REQ-PLATFORM-003` | Low (documentation policy) | `static-contract` | `tests/test_openspec_integrity.py` (`# @requirements REQ-PLATFORM-003`) |
| `REQ-ACCESS-001` | High (VPN/bastion hardening) | `static-contract`, `version-matrix` | `tests/test_headscale_private_access.py`, `tests/test_version_matrix.py`, `scripts/verify-version-matrix.py` |
| `REQ-ACCESS-002` | High (API exposure edge) | `static-contract` | `tests/test_headscale_private_access.py` (`# @requirements REQ-ACCESS-002`) |
| `REQ-ACCESS-003` | High (off-host DR & credentials) | `static-contract` | `tests/test_private_access_backup.py` (`# @requirements REQ-ACCESS-003`) |

## Execution Gate

Run in the repository root:

```bash
bash scripts/validate-local.sh
ansible-playbook playbooks/headscale_backup.yml --syntax-check
ansible-playbook playbooks/deploy_cluster_autoscaler.yml --syntax-check
git diff --check
```
