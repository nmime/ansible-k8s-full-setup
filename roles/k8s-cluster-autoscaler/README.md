# k8s-cluster-autoscaler

Deploys [cluster-autoscaler](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler)
with the **Hetzner Cloud** provider into `kube-system`.

The controller is intentionally disabled by default with
`ca_deployment_replicas: 0` while the fixed CX43 retirement plan is active.
The retired node-group contract is
`0:0:cx43:hel1:worker-cx43-autoscaled`; both the node-group bounds and replica
count require an explicit reviewed capacity change before autoscaling can be
restored. The distinct provider label prevents static workers from entering
that lifecycle.

## How it works

- The CA Deployment runs with `--cloud-provider=hetzner` and a node group spec.
- When pods are unschedulable, the CA creates a Hetzner server using:
  - `HCLOUD_IMAGE` / `HCLOUD_NETWORK` / `HCLOUD_FIREWALL` / `HCLOUD_SSH_KEY`
  - `HCLOUD_CLUSTER_CONFIG` (base64 JSON with image, cloud-init and labels)
- The cloud-init provisions containerd + kubelet + kubeadm join, including:
  - nginx-proxy static pod (localhost:6443 -> apiserver) for Cilium
  - required kernel sysctls (`vm.overcommit_memory`, `kernel.panic`, ...)
  - node labels `hcloud/node-group={{ ca_node_group_name }}` and
    `{{ ca_node_label_key }}=true` (set via kubelet `--node-labels`)
- The node registers with the bootstrap token; CSRs are auto-approved by
  `kubeadm:node-autoapprove-bootstrap`.

## Key variables

| Var | Example | Purpose |
|-----|---------|---------|
| `ca_deployment_replicas` | `0` | Controller replicas; zero disables all automatic node creation/deletion |
| `ca_hcloud_token` | (vault) | Hetzner API token |
| `ca_hcloud_network` | `<network-id>` | Private network ID or name |
| `ca_hcloud_firewall` | `<firewall-id>` | Firewall ID or name |
| `ca_hcloud_ssh_key` | `<ssh-key-name>` | SSH key ID/name for nodes |
| `ca_hcloud_image` | `ubuntu-24.04` | Node OS image |
| `ca_node_group_spec` | `0:0:cx43:hel1:worker-cx43-autoscaled` | retired min:max:type:region:label |
| `ca_bootstrap_token` | (runtime only) | dedicated kubeadm bootstrap token |
| `ca_ca_cert_hash` | `sha256:...` | kubeadm CA cert hash |
| `ca_ca_cert_pem` | `-----BEGIN CERTIFICATE-----...` | Cluster CA PEM derived from kubeconfig |
| `ca_apiserver_addr` | `10.0.2.4:6443` | API server endpoint |
| `ca_custom_registry_host` | `""` | Optional custom containerd registry host |
| `ca_ssh_pubkey` | `ssh-ed25519 ...` | Node SSH key (debugging) |

## Deployment

Use the private deployment playbook with an explicit kubeconfig and the
Hetzner token in the process environment. The playbook derives the Kubernetes
CA hash and the managed Hetzner SSH public key, and reuses a dedicated
`caauto` bootstrap token without writing credentials into Git:

```bash
K8S_AUTH_KUBECONFIG=/absolute/path/to/kubeconfig \
HCLOUD_TOKEN="$HCLOUD_TOKEN" \
ansible-playbook playbooks/deploy_cluster_autoscaler.yml \
  -e ca_hcloud_network=123456 \
  -e ca_hcloud_firewall=654321 \
  -e ca_hcloud_ssh_key=platform-key
```

The bootstrap token is deliberately non-expiring because new nodes can be
created long after a deployment. It is restricted to kubeadm bootstrap usage,
stored only as Kubernetes Secrets, protected by the cluster firewall, and is
rotated by deleting `kube-system/bootstrap-token-caauto` and rerunning the
playbook. The playbook removes its rendered cloud-init file after deployment.

## Notes

- `HCLOUD_PUBLIC_IPV4=true` is required: nodes need public egress to download
  binaries during cloud-init (the private network has no internet gateway).
- After a node joins, it must be labelled `node-role.kubernetes.io/worker=true`
  (NodeRestriction forbids kubelet from setting it). A future enhancement is a
  small controller (DaemonSet with cluster-admin) that auto-labels new nodes.
